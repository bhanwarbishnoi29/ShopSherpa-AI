"""LLM provider interface. Any hosted service with an OpenAI-compatible chat API works."""
import logging
from functools import lru_cache
from typing import Protocol

import httpx

from app.core.config import get_settings

log = logging.getLogger("shopsherpa.llm")


class LLMError(Exception):
    """The provider could not give an answer. The caller must fall back."""


class LLMProvider(Protocol):
    def complete_json(self, system: str, user: str) -> str:
        """Return the model's raw text, which should be one JSON object."""


class OpenAICompatibleProvider:
    def __init__(self, base_url: str, api_key: str, model: str, timeout: float):
        self.url = base_url.rstrip("/") + "/chat/completions"
        self.api_key, self.model, self.timeout = api_key, model, timeout

    def complete_json(self, system: str, user: str) -> str:
        body = {"model": self.model, "response_format": {"type": "json_object"},
                "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}]}
        try:
            response = httpx.post(self.url, json=body, timeout=self.timeout,
                                  headers={"Authorization": f"Bearer {self.api_key}"})
            response.raise_for_status()
            return response.json()["choices"][0]["message"]["content"]
        except (httpx.HTTPError, KeyError, IndexError, TypeError, ValueError) as exc:
            log.warning("LLM call failed: %s", type(exc).__name__)
            raise LLMError("LLM unavailable") from exc


@lru_cache
def get_llm_provider() -> LLMProvider | None:
    """None when no key or model is configured. The application then uses the rule parser."""
    s = get_settings()
    if not (s.llm_api_key and s.llm_model):
        return None
    return OpenAICompatibleProvider(s.llm_base_url, s.llm_api_key, s.llm_model, s.llm_timeout_seconds)
