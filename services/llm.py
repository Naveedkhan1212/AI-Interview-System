"""The one place where Django settings are turned into an Ollama client."""
from django.conf import settings

from .ollama_client import OllamaClient


def get_llm():
    return OllamaClient(
        base_url=settings.OLLAMA_BASE_URL,
        model=settings.OLLAMA_MODEL,
        timeout=settings.LLM_TIMEOUT,
        num_ctx=settings.LLM_NUM_CTX,
        keep_alive=settings.LLM_KEEP_ALIVE,
    )
