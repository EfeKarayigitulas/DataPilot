"""Provider-agnostic LLM wrapper.

Supported providers (selected with DATAPILOT_PROVIDER or ``make_llm(provider=...)``):
- ``anthropic``: Claude models through the Anthropic API (needs ANTHROPIC_API_KEY).
- ``openai``: any OpenAI-compatible endpoint (OpenAI, Google Gemini, Groq, Ollama, ...);
  needs OPENAI_API_KEY and optionally OPENAI_BASE_URL.
- ``ScriptedLLM``: deterministic stand-in used only in unit tests.
"""
from __future__ import annotations

import os
from typing import Callable


class LLM:
    name = "llm"

    def __init__(self) -> None:
        self.usage = {"calls": 0, "input_tokens": 0, "output_tokens": 0}

    def complete(self, system: str, messages: list[dict], max_tokens: int = 2048) -> str:
        raise NotImplementedError

    def _track(self, inp: int | None, out: int | None) -> None:
        self.usage["calls"] += 1
        self.usage["input_tokens"] += inp or 0
        self.usage["output_tokens"] += out or 0


def _temperature() -> float | None:
    v = os.getenv("DATAPILOT_TEMPERATURE")
    return float(v) if v not in (None, "") else None


class AnthropicLLM(LLM):
    def __init__(self, model: str | None = None, api_key: str | None = None) -> None:
        super().__init__()
        import anthropic
        self.model = model or os.getenv("DATAPILOT_MODEL", "claude-sonnet-5-5")
        self.name = f"anthropic:{self.model}"
        self.client = anthropic.Anthropic(api_key=api_key or os.getenv("ANTHROPIC_API_KEY"))

    def complete(self, system: str, messages: list[dict], max_tokens: int = 2048) -> str:
        kwargs = {"model": self.model, "max_tokens": max_tokens, "system": system, "messages": messages}
        t = _temperature()
        if t is not None:
            kwargs["temperature"] = t
        resp = self.client.messages.create(**kwargs)
        u = getattr(resp, "usage", None)
        self._track(getattr(u, "input_tokens", 0), getattr(u, "output_tokens", 0))
        return "".join(b.text for b in resp.content if getattr(b, "type", "") == "text")


class OpenAICompatLLM(LLM):
    def __init__(self, model: str | None = None, api_key: str | None = None, base_url: str | None = None) -> None:
        super().__init__()
        import openai
        self.model = model or os.getenv("DATAPILOT_MODEL", "gpt-4o-mini")
        self.name = f"openai-compatible:{self.model}"
        self.client = openai.OpenAI(api_key=api_key or os.getenv("OPENAI_API_KEY"),
                                    base_url=base_url or os.getenv("OPENAI_BASE_URL") or None)

    def complete(self, system: str, messages: list[dict], max_tokens: int = 2048) -> str:
        kwargs = {"model": self.model,
                  "messages": [{"role": "system", "content": system}, *messages]}
        t = _temperature()
        if t is not None:
            kwargs["temperature"] = t
        import time
        import openai
        # Free tiers rate-limit hard and hosted endpoints return transient 5xx / timeouts:
        # wait and retry those. Other errors (bad key, unknown model) are raised at once.
        transient = (openai.RateLimitError, openai.APIConnectionError, openai.APITimeoutError,
                     openai.InternalServerError)
        for attempt in range(8):
            try:
                resp = self.client.chat.completions.create(**kwargs)
                break
            except transient:
                if attempt == 7:
                    raise
                time.sleep(15 * (attempt + 1))
        u = getattr(resp, "usage", None)
        self._track(getattr(u, "prompt_tokens", 0), getattr(u, "completion_tokens", 0))
        return resp.choices[0].message.content or ""


class ScriptedLLM(LLM):
    """Returns pre-written responses. For unit tests only, never for evaluation."""
    name = "scripted"

    def __init__(self, responses: list[str] | Callable[[str, list[dict]], str]) -> None:
        super().__init__()
        self.responses = responses
        self.calls: list[tuple[str, list[dict]]] = []

    def complete(self, system: str, messages: list[dict], max_tokens: int = 2048) -> str:
        self.calls.append((system, messages))
        self._track(0, 0)
        if callable(self.responses):
            return self.responses(system, messages)
        if not self.responses:
            raise RuntimeError("ScriptedLLM ran out of responses")
        return self.responses.pop(0)


def make_llm(provider: str | None = None, model: str | None = None,
             api_key: str | None = None, base_url: str | None = None) -> LLM:
    provider = (provider or os.getenv("DATAPILOT_PROVIDER") or "").lower()
    if not provider:
        if os.getenv("ANTHROPIC_API_KEY"):
            provider = "anthropic"
        elif os.getenv("OPENAI_API_KEY"):
            provider = "openai"
        else:
            raise RuntimeError(
                "No LLM configured. Set ANTHROPIC_API_KEY, or OPENAI_API_KEY (+ OPENAI_BASE_URL for "
                "Gemini/Groq/Ollama), or pass provider/key in the app sidebar.")
    if provider == "anthropic":
        key = api_key or os.getenv("ANTHROPIC_API_KEY")
        if not key:
            raise RuntimeError("ANTHROPIC_API_KEY is not set")
        return AnthropicLLM(model, key)
    if provider in ("openai", "openai-compatible"):
        key = api_key or os.getenv("OPENAI_API_KEY")
        if not key:
            raise RuntimeError("OPENAI_API_KEY is not set")
        return OpenAICompatLLM(model, key, base_url)
    raise RuntimeError(f"Unknown provider '{provider}'")
