"""Thin clients for the language model that writes the final Marathi answer.

The model is behind one small interface (`complete_json`) so the provider can
change without touching the pipeline: Gemini (default, free tier, strong
Marathi) or any OpenAI-compatible API such as Groq. With no key configured
the client is `None` and the pipeline answers from a template instead, so the
service still works end to end.

Plain HTTP calls (httpx) instead of each vendor's SDK keep dependencies small
and make the request easy to mock in tests.
"""
from __future__ import annotations

import json
import logging
from typing import Protocol

import httpx

from .config import Settings

log = logging.getLogger(__name__)


class LLMError(RuntimeError):
    pass


class LLMClient(Protocol):
    name: str

    def complete_json(self, system: str, user: str) -> dict: ...


class GeminiClient:
    name = "gemini"

    def __init__(self, api_key: str, model: str, timeout_s: float):
        self.api_key = api_key
        self.model = model
        self.timeout_s = timeout_s

    def complete_json(self, system: str, user: str) -> dict:
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{self.model}:generateContent"
        body = {
            "systemInstruction": {"parts": [{"text": system}]},
            "contents": [{"role": "user", "parts": [{"text": user}]}],
            # Low temperature: we want faithful restatement, not creativity.
            "generationConfig": {"temperature": 0.2, "responseMimeType": "application/json"},
        }
        try:
            response = httpx.post(url, json=body, headers={"x-goog-api-key": self.api_key}, timeout=self.timeout_s)
            response.raise_for_status()
            text = response.json()["candidates"][0]["content"]["parts"][0]["text"]
            return json.loads(text)
        except (httpx.HTTPError, KeyError, IndexError, json.JSONDecodeError) as exc:
            raise LLMError(f"Gemini call failed: {exc}") from exc


class OpenAICompatClient:
    name = "openai_compat"

    def __init__(self, base_url: str, api_key: str, model: str, timeout_s: float):
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self.model = model
        self.timeout_s = timeout_s

    def complete_json(self, system: str, user: str) -> dict:
        body = {
            "model": self.model,
            "temperature": 0.2,
            "response_format": {"type": "json_object"},
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
        }
        try:
            response = httpx.post(f"{self.base_url}/chat/completions", json=body,
                                  headers={"Authorization": f"Bearer {self.api_key}"}, timeout=self.timeout_s)
            response.raise_for_status()
            return json.loads(response.json()["choices"][0]["message"]["content"])
        except (httpx.HTTPError, KeyError, IndexError, json.JSONDecodeError) as exc:
            raise LLMError(f"LLM call failed: {exc}") from exc


def build_llm(settings: Settings) -> LLMClient | None:
    if settings.llm_provider == "gemini" and settings.gemini_api_key:
        return GeminiClient(settings.gemini_api_key, settings.gemini_model, settings.llm_timeout_s)
    if settings.llm_provider == "openai_compat" and settings.openai_compat_api_key:
        return OpenAICompatClient(settings.openai_compat_base_url, settings.openai_compat_api_key,
                                  settings.openai_compat_model, settings.llm_timeout_s)
    log.warning("No LLM API key configured: answers will use the template fallback")
    return None
