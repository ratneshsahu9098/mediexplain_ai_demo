"""Tests for the local Ollama client: thinking models, cleanup and failures."""

from __future__ import annotations

import httpx
import pytest

from services.ai import ollama_provider
from services.ai.llm_provider import LLMError
from services.ai.ollama_provider import OllamaProvider


class _FakeResponse:
    def __init__(self, status_code: int = 200, payload: dict | None = None) -> None:
        self.status_code = status_code
        self._payload = payload

    def json(self) -> dict:
        if self._payload is None:
            raise ValueError("no JSON body")
        return self._payload


class _FakeClient:
    response = _FakeResponse(payload={"response": "ok"})
    last_url = ""
    last_body: dict = {}

    def __init__(self, timeout) -> None:
        self.timeout = timeout

    def __enter__(self) -> "_FakeClient":
        return self

    def __exit__(self, *args) -> bool:
        return False

    def post(self, url: str, json: dict) -> _FakeResponse:
        type(self).last_url = url
        type(self).last_body = json
        return type(self).response


def install(monkeypatch, response: _FakeResponse) -> type[_FakeClient]:
    _FakeClient.response = response
    _FakeClient.last_url = ""
    _FakeClient.last_body = {}
    monkeypatch.setattr(ollama_provider.httpx, "Client", _FakeClient)
    return _FakeClient


def test_qwen3_disables_thinking_and_uses_full_token_budget(monkeypatch):
    client = install(monkeypatch, _FakeResponse(payload={"response": "Answer."}))

    provider = OllamaProvider(base_url="http://localhost:11434/", model="qwen3:8b")
    assert provider.generate("system", "prompt") == "Answer."

    body = client.last_body
    assert client.last_url == "http://localhost:11434/api/generate"
    assert body["model"] == "qwen3:8b"
    assert body["stream"] is False
    assert body["think"] is False
    assert body["options"]["num_predict"] >= 900


def test_non_thinking_model_never_sends_the_think_flag(monkeypatch):
    client = install(monkeypatch, _FakeResponse(payload={"response": "Answer."}))

    OllamaProvider(base_url="http://localhost:11434", model="qwen2.5:3b").generate(
        "system", "prompt"
    )

    assert "think" not in client.last_body


def test_think_blocks_are_stripped_from_the_answer(monkeypatch):
    install(
        monkeypatch,
        _FakeResponse(
            payload={
                "response": "<think>hidden reasoning\nwith lines</think>Visible answer."
            }
        ),
    )

    text = OllamaProvider(base_url="http://localhost:11434", model="qwen3:8b").generate(
        "system", "prompt"
    )

    assert text == "Visible answer."
    assert "hidden reasoning" not in text


def test_stray_think_tags_are_removed(monkeypatch):
    install(
        monkeypatch,
        _FakeResponse(payload={"response": "Before </thinking>after"}),
    )

    text = OllamaProvider(base_url="http://localhost:11434", model="qwen3:8b").generate(
        "system", "prompt"
    )

    assert text == "Before after"


def test_empty_response_raises(monkeypatch):
    install(monkeypatch, _FakeResponse(payload={"response": "   "}))

    with pytest.raises(LLMError):
        OllamaProvider(base_url="http://localhost:11434", model="qwen3:8b").generate(
            "system", "prompt"
        )


def test_response_that_is_only_thinking_raises(monkeypatch):
    install(
        monkeypatch,
        _FakeResponse(payload={"response": "<think>only reasoning</think>"}),
    )

    with pytest.raises(LLMError):
        OllamaProvider(base_url="http://localhost:11434", model="qwen3:8b").generate(
            "system", "prompt"
        )


def test_http_error_raises(monkeypatch):
    install(monkeypatch, _FakeResponse(status_code=503, payload={"error": "busy"}))

    with pytest.raises(LLMError):
        OllamaProvider(base_url="http://localhost:11434", model="qwen3:8b").generate(
            "system", "prompt"
        )


def test_invalid_json_raises(monkeypatch):
    install(monkeypatch, _FakeResponse(payload=None))

    with pytest.raises(LLMError):
        OllamaProvider(base_url="http://localhost:11434", model="qwen3:8b").generate(
            "system", "prompt"
        )


def test_unreachable_ollama_raises(monkeypatch):
    class BrokenClient(_FakeClient):
        def post(self, url: str, json: dict):
            raise httpx.ConnectError("connection refused")

    monkeypatch.setattr(ollama_provider.httpx, "Client", BrokenClient)

    with pytest.raises(LLMError) as excinfo:
        OllamaProvider(base_url="http://localhost:11434", model="qwen3:8b").generate(
            "system", "prompt"
        )
    assert "http://localhost:11434" in str(excinfo.value)


def test_label_includes_model():
    provider = OllamaProvider(base_url="http://localhost:11434", model="qwen3:8b")
    assert provider.label() == "ollama:qwen3:8b"
