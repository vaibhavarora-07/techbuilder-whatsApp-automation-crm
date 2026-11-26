"""Thin LLM wrapper so the agent logic is independent of the SDK (and testable with a fake)."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Protocol

from app.config import get_settings


@dataclass
class ToolCall:
    id: str
    name: str
    input: dict[str, Any]


@dataclass
class LLMTurn:
    text: str
    tool_calls: list[ToolCall]
    content: list[dict[str, Any]]  # raw assistant content blocks, appended to history as-is
    stop_reason: str | None
    usage: dict[str, int] = field(default_factory=dict)


class LLM(Protocol):
    def complete(self, *, system: list[dict], messages: list[dict], tools: list[dict]) -> LLMTurn: ...


class AnthropicLLM:
    def __init__(self) -> None:
        import anthropic

        s = get_settings()
        if not s.anthropic_api_key:
            raise RuntimeError("ANTHROPIC_API_KEY is not set")
        self._client = anthropic.Anthropic(api_key=s.anthropic_api_key, max_retries=3, timeout=60)
        self._model = s.agent_model
        self._max_tokens = s.agent_max_tokens

    def complete(self, *, system: list[dict], messages: list[dict], tools: list[dict]) -> LLMTurn:
        resp = self._client.messages.create(
            model=self._model, max_tokens=self._max_tokens, system=system, messages=messages, tools=tools,
        )
        text_parts: list[str] = []
        calls: list[ToolCall] = []
        content: list[dict[str, Any]] = []
        for block in resp.content:
            if block.type == "text":
                text_parts.append(block.text)
                content.append({"type": "text", "text": block.text})
            elif block.type == "tool_use":
                calls.append(ToolCall(id=block.id, name=block.name, input=dict(block.input or {})))
                content.append({"type": "tool_use", "id": block.id, "name": block.name, "input": block.input})
        usage = {}
        if getattr(resp, "usage", None):
            usage = {
                "input_tokens": resp.usage.input_tokens or 0,
                "output_tokens": resp.usage.output_tokens or 0,
                "cache_read_input_tokens": getattr(resp.usage, "cache_read_input_tokens", 0) or 0,
            }
        return LLMTurn(text="\n".join(text_parts).strip(), tool_calls=calls, content=content, stop_reason=resp.stop_reason, usage=usage)


_llm_factory = AnthropicLLM


def set_llm_factory(factory) -> None:
    """Used by tests to plug in a scripted LLM."""
    global _llm_factory
    _llm_factory = factory


def get_llm() -> LLM:
    return _llm_factory()
