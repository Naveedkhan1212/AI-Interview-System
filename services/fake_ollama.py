"""
A tiny pretend Ollama server for tests, so tests are fast and need no real AI model.
It speaks the same HTTP API on a random local port.
"""
import json
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


class FakeOllama:
    def __init__(self, models=("qwen2.5:3b",), version="0.5.0"):
        self.models = list(models)
        self.version = version
        self.replies = []          # canned answers, used one by one (a string, or a function(body) -> string)
        self.default_reply = "OK"
        self.requests = []         # (method, path, body) of everything received
        self.force_status = None   # e.g. 500 to simulate a server error
        self.force_error = "boom"
        self.raw_body = None       # send this text instead of JSON (to simulate garbage)
        self.delay = 0             # seconds to wait before answering (to simulate a slow model)

    def queue(self, *replies):
        self.replies.extend(replies)

    @property
    def chat_requests(self):
        return [body for _method, path, body in self.requests if path == "/api/chat"]

    @property
    def url(self):
        return f"http://127.0.0.1:{self.server.server_address[1]}"

    def start(self):
        fake = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def _send(self, status, payload):
                body = (fake.raw_body if fake.raw_body is not None else json.dumps(payload)).encode()
                self.send_response(status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                try:
                    self.wfile.write(body)
                except (BrokenPipeError, ConnectionResetError):
                    pass  # the client gave up waiting (used by the timeout test)

            def do_GET(self):
                fake.requests.append(("GET", self.path, None))
                if self.path == "/api/tags":
                    self._send(200, {"models": [{"name": m, "size": 1_900_000_000} for m in fake.models]})
                elif self.path == "/api/version":
                    self._send(200, {"version": fake.version})
                else:
                    self._send(404, {"error": "unknown path"})

            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or b"{}")
                fake.requests.append(("POST", self.path, body))
                if fake.delay:
                    time.sleep(fake.delay)
                if fake.force_status:
                    return self._send(fake.force_status, {"error": fake.force_error})
                if body.get("model") not in fake.models:
                    return self._send(404, {"error": f'model "{body.get("model")}" not found, try pulling it first'})
                reply = fake.replies.pop(0) if fake.replies else fake.default_reply
                text = reply(body) if callable(reply) else reply
                self._send(200, {
                    "model": body["model"], "message": {"role": "assistant", "content": text}, "done": True,
                    "total_duration": 2_000_000_000, "prompt_eval_count": 20, "eval_count": 10, "eval_duration": 1_000_000_000,
                })

        class Server(ThreadingHTTPServer):
            daemon_threads = True
            block_on_close = False

        self.server = Server(("127.0.0.1", 0), Handler)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        return self

    def stop(self):
        self.server.shutdown()
        self.server.server_close()
