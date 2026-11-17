"""Local Ollama provider."""

from __future__ import annotations

import re

import httpx

from services.ai.llm_provider import LLMError, LLMProvider

# Reasoning models (Qwen3 and friends) emit a scratchpad. Explanations do not
# need it, and on CPU it triples the latency, so thinking is switched off at the
# API level and any leaked block is stripped from the answer.
_THINKING_MODEL_PREFIXES = ("qwen3", "deepseek-r1", "magistral")

_THINK_BLOCK_RE = re.compile(
    r"<think(?:ing)?>.*?</think(?:ing)?>", re.DOTALL | re.IGNORECASE
)
_THINK_TAG_RE = re.compile(r"</?think(?:ing)?>", re.IGNORECASE)


def _is_thinking_model(model: str) -> bool:
    family = model.split(":")[0].strip().lower()
    return family.startswith(_THINKING_MODEL_PREFIXES)


class OllamaProvider(LLMProvider):
    name = "ollama"

    def __init__(self, base_url: str, model: str, timeout: int = 120) -> None:
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.timeout = timeout

    def generate(self, system: str, prompt: str) -> str:
        url = f"{self.base_url}/api/generate"
        body = {
            "model": self.model,
            "system": system,
            "prompt": prompt,
            "stream": False,
            "options": {"temperature": 0.2, "num_predict": 900},
        }
        if _is_thinking_model(self.model):
            body["think"] = False

        try:
            with httpx.Client(timeout=self.timeout) as client:
                response = client.post(url, json=body)
        except httpx.HTTPError as exc:
            raise LLMError(f"Ollama is not reachable at {self.base_url}.") from exc

        if response.status_code != 200:
            raise LLMError(f"Ollama returned HTTP {response.status_code}.")
        try:
            text = (response.json().get("response") or "").strip()
        except ValueError as exc:
            raise LLMError("Ollama returned an invalid response.") from exc

        text = _THINK_TAG_RE.sub("", _THINK_BLOCK_RE.sub("", text)).strip()
        if not text:
            raise LLMError("Ollama returned an empty response.")
        return text

