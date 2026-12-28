import json

import httpx
import pytest

from app import llm as llm_module
from app.config import Settings
from app.llm import GeminiClient, LLMError, OpenAICompatClient, build_llm


class FakeResponse:
    def __init__(self, payload, status=200):
        self.payload, self.status_code = payload, status

    def raise_for_status(self):
        if self.status_code >= 400:
            raise httpx.HTTPStatusError("bad", request=httpx.Request("POST", "http://x"), response=None)

    def json(self):
        return self.payload


def test_gemini_request_and_parsing(monkeypatch):
    seen = {}

    def fake_post(url, json=None, headers=None, timeout=None):  # noqa: A002
        seen.update(url=url, body=json, headers=headers)
        text = '{"answer_mr": "ठीक", "scheme_ids": ["pmfby"]}'
        return FakeResponse({"candidates": [{"content": {"parts": [{"text": text}]}}]})

    monkeypatch.setattr(llm_module.httpx, "post", fake_post)
    out = GeminiClient("KEY", "gemini-2.5-flash", 5).complete_json("system", "user")
    assert out == {"answer_mr": "ठीक", "scheme_ids": ["pmfby"]}
    assert seen["url"].endswith("/models/gemini-2.5-flash:generateContent")
    assert seen["headers"] == {"x-goog-api-key": "KEY"}  # key in a header, never in the URL
    assert seen["body"]["generationConfig"]["responseMimeType"] == "application/json"


def test_openai_compatible_parsing(monkeypatch):
    payload = {"choices": [{"message": {"content": json.dumps({"answer_mr": "हो", "scheme_ids": []})}}]}
    monkeypatch.setattr(llm_module.httpx, "post", lambda *a, **k: FakeResponse(payload))
    assert OpenAICompatClient("http://api/v1", "K", "m", 5).complete_json("s", "u")["answer_mr"] == "हो"


def test_http_error_becomes_llm_error(monkeypatch):
    monkeypatch.setattr(llm_module.httpx, "post", lambda *a, **k: FakeResponse({}, status=429))
    with pytest.raises(LLMError):
        GeminiClient("KEY", "m", 5).complete_json("s", "u")


def test_no_key_means_no_llm():
    assert build_llm(Settings()) is None
