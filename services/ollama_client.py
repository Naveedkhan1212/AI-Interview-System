"""
Talks to Ollama, the program that runs the AI model ON THIS COMPUTER.

Safety rules built into the code (project Rule 8: no external AI APIs):
  * the address must be localhost / 127.0.0.1 / ::1, anything else is refused;
  * system proxy settings are ignored, so requests can never be routed elsewhere.

This file knows nothing about Django, so it is easy to test on its own.
"""
import json
import re
import time
from dataclasses import dataclass
from urllib.parse import urlparse

import requests

LOCAL_HOSTS = {"localhost", "127.0.0.1", "::1"}


# ------------------------------------------------------------------ errors
class OllamaError(Exception):
    """Base class. The message is written so it can be shown to a user."""


class OllamaConfigError(OllamaError):
    """The configured address is not on this computer."""


class OllamaUnavailable(OllamaError):
    """Ollama is not running (or not reachable)."""


class OllamaTimeout(OllamaError):
    """The model took too long to answer."""


class OllamaModelMissing(OllamaError):
    """The model has not been downloaded with `ollama pull`."""


class OllamaBadResponse(OllamaError):
    """Ollama (or the model) answered with something we cannot use."""


# ----------------------------------------------------------------- helpers
def check_local_url(url):
    parsed = urlparse(url or "")
    if parsed.scheme not in ("http", "https") or parsed.hostname not in LOCAL_HOSTS:
        raise OllamaConfigError(
            f"OLLAMA_BASE_URL must point to this computer (localhost or 127.0.0.1), but it is '{url}'. "
            "This project never sends interview data to an external AI service."
        )
    return url.rstrip("/")


def model_installed(configured, installed_names):
    """'qwen2.5:3b' must match exactly. A name without a tag ('qwen2.5') means ':latest'."""
    configured = configured.strip().lower()
    names = {n.lower() for n in installed_names}
    if configured in names:
        return True
    return ":" not in configured and f"{configured}:latest" in names


_FENCE = re.compile(r"```(?:json)?\s*(.*?)```", re.DOTALL | re.IGNORECASE)


def extract_json(text):
    """
    Small models often add text around their JSON or wrap it in ```json fences.
    Returns the first JSON object or list found, or raises ValueError.
    """
    candidates = [text.strip(), *[block.strip() for block in _FENCE.findall(text)]]
    for candidate in candidates:
        try:
            value = json.loads(candidate)
        except ValueError:
            continue
        if isinstance(value, (dict, list)):
            return value
    decoder = json.JSONDecoder()
    for candidate in candidates:
        for index, char in enumerate(candidate):
            if char in "{[":
                try:
                    value, _end = decoder.raw_decode(candidate[index:])
                except ValueError:
                    continue
                if isinstance(value, (dict, list)):
                    return value
    raise ValueError("No JSON found in the model's reply.")


@dataclass
class LLMResponse:
    text: str
    model: str
    seconds: float
    prompt_tokens: int = 0
    completion_tokens: int = 0
    eval_seconds: float = 0.0

    @property
    def tokens_per_second(self):
        if self.completion_tokens and self.eval_seconds > 0:
            return round(self.completion_tokens / self.eval_seconds, 1)
        return None


@dataclass
class JSONResult:
    data: object
    response: LLMResponse


# ------------------------------------------------------------------ client
class OllamaClient:
    def __init__(self, base_url="http://127.0.0.1:11434", model="qwen2.5:3b", timeout=120,
                 connect_timeout=3, num_ctx=4096, keep_alive="30m"):
        self.base_url = check_local_url(base_url)
        self.model = model
        self.timeout = timeout
        self.connect_timeout = connect_timeout
        self.num_ctx = num_ctx
        self.keep_alive = keep_alive
        self._session = requests.Session()
        self._session.trust_env = False  # ignore HTTP_PROXY and similar settings

    # -------------------------------------------------------- low level
    def _request(self, method, path, timeout, model=None, **kwargs):
        try:
            response = self._session.request(
                method, self.base_url + path, timeout=(self.connect_timeout, timeout), **kwargs
            )
        except (requests.ConnectionError, requests.ConnectTimeout):
            raise OllamaUnavailable(
                "Ollama is not running. Open the Ollama app, or run 'ollama serve' in a terminal, then try again."
            )
        except requests.Timeout:
            raise OllamaTimeout(
                f"The AI model did not answer within {timeout} seconds. "
                "The computer may be busy; try again, or use a smaller model."
            )
        except requests.RequestException as error:
            raise OllamaError(f"Could not talk to Ollama: {error}")

        if response.status_code >= 400:
            try:
                message = response.json().get("error", "")
            except ValueError:
                message = response.text[:200]
            if response.status_code == 404 and "not found" in message.lower():
                name = model or self.model
                raise OllamaModelMissing(
                    f"The model '{name}' is not installed. Run this in a terminal: ollama pull {name}"
                )
            raise OllamaError(f"Ollama returned an error ({response.status_code}): {message or 'no details'}")
        try:
            return response.json()
        except ValueError:
            raise OllamaBadResponse("Ollama sent a reply that is not valid JSON.")

    # ---------------------------------------------------------- status
    def status(self):
        """Never raises. Describes whether Ollama is running and the model is ready."""
        info = {"running": False, "version": "", "models": [], "model": self.model, "model_ready": False, "error": ""}
        try:
            tags = self._request("GET", "/api/tags", timeout=5)
        except OllamaError as error:
            info["error"] = str(error)
            return info
        info["running"] = True
        info["models"] = [{"name": m.get("name", ""), "size": m.get("size", 0)} for m in tags.get("models", [])]
        info["model_ready"] = model_installed(self.model, [m["name"] for m in info["models"]])
        try:
            info["version"] = str(self._request("GET", "/api/version", timeout=5).get("version", ""))
        except OllamaError:
            pass
        return info

    # ------------------------------------------------------------ chat
    def chat(self, messages, *, temperature=0.2, max_tokens=None, json_mode=False, model=None, seed=None):
        """messages = [{'role': 'system'|'user'|'assistant', 'content': '...'}]"""
        options = {"temperature": temperature, "num_ctx": self.num_ctx}
        if max_tokens:
            options["num_predict"] = max_tokens
        if seed is not None:
            options["seed"] = seed  # same seed + temperature 0 = the same answer every time
        payload = {
            "model": model or self.model, "messages": messages, "stream": False,
            "keep_alive": self.keep_alive, "options": options,
        }
        if json_mode:
            payload["format"] = "json"

        started = time.monotonic()
        data = self._request("POST", "/api/chat", timeout=self.timeout, model=payload["model"], json=payload)
        content = (data.get("message") or {}).get("content")
        if not isinstance(content, str):
            raise OllamaBadResponse("Ollama's reply did not contain any text.")
        return LLMResponse(
            text=content,
            model=data.get("model", payload["model"]),
            seconds=time.monotonic() - started,
            prompt_tokens=data.get("prompt_eval_count") or 0,
            completion_tokens=data.get("eval_count") or 0,
            eval_seconds=(data.get("eval_duration") or 0) / 1e9,
        )

    def ask(self, prompt, system=None, **options):
        messages = ([{"role": "system", "content": system}] if system else []) + [{"role": "user", "content": prompt}]
        return self.chat(messages, **options)

    def chat_json(self, messages, *, required_keys=(), retries=2, temperature=0.2, max_tokens=None, seed=None):
        """
        Asks for a JSON answer and checks it. If the model answers badly, it is told what was wrong
        and asked again (up to `retries` times). Raises OllamaBadResponse if it never succeeds.
        """
        conversation = list(messages)
        last_text = ""
        for _attempt in range(retries + 1):
            response = self.chat(conversation, temperature=temperature, max_tokens=max_tokens, json_mode=True, seed=seed)
            last_text = response.text
            try:
                data = extract_json(response.text)
                if required_keys and (not isinstance(data, dict) or any(k not in data for k in required_keys)):
                    raise ValueError("missing keys")
                return JSONResult(data=data, response=response)
            except ValueError:
                keys = f" containing the keys: {', '.join(required_keys)}" if required_keys else ""
                conversation += [
                    {"role": "assistant", "content": response.text},
                    {"role": "user", "content": f"That reply was not valid. Reply again with ONLY a JSON object{keys}. No other text."},
                ]
        raise OllamaBadResponse(f"The model did not return valid JSON after {retries + 1} tries. Last reply: {last_text[:150]!r}")

    # ------------------------------------------------------- self test
    def self_test(self):
        """Two quick checks used by the admin page and `manage.py check_llm`."""
        results = {}
        checks = {
            "text": lambda: self._test_text(),
            "json": lambda: self._test_json(),
        }
        for name, run in checks.items():
            try:
                results[name] = {"error": "", **run()}
            except OllamaError as error:
                results[name] = {"ok": False, "reply": "", "seconds": None, "tokens_per_second": None, "error": str(error)}
        return results

    def _test_text(self):
        r = self.chat([{"role": "user", "content": "Reply with the single word: READY"}], temperature=0, max_tokens=12)
        return {"ok": "ready" in r.text.lower(), "reply": r.text.strip()[:200], "seconds": round(r.seconds, 1), "tokens_per_second": r.tokens_per_second}

    def _test_json(self):
        result = self.chat_json(
            [{"role": "user", "content": 'Return a JSON object with the keys "skill" and "level" describing one programming skill.'}],
            required_keys=("skill", "level"), max_tokens=60,
        )
        r = result.response
        return {"ok": True, "reply": json.dumps(result.data)[:200], "seconds": round(r.seconds, 1), "tokens_per_second": r.tokens_per_second}
