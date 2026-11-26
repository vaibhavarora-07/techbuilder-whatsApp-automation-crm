"""LLM providers behind one small interface, so the agent works with Claude, Gemini, Groq, etc.

The agent keeps its conversation in Anthropic's message format (text / tool_use / tool_result
blocks). Each provider converts to and from its own API format.
"""

from __future__ import annotations

import json
import logging
import time
import uuid
from dataclasses import dataclass, field
from typing import Any, Protocol

import httpx

from app.config import get_settings

log = logging.getLogger(__name__)


@dataclass
class ToolCall:
    id: str
    name: str
    input: dict[str, Any]


@dataclass
class LLMTurn:
    text: str
    tool_calls: list[ToolCall]
    content: list[dict[str, Any]]  # assistant content blocks, appended to history as-is
    stop_reason: str | None
    usage: dict[str, int] = field(default_factory=dict)


class LLM(Protocol):
    def complete(self, *, system: list[dict], messages: list[dict], tools: list[dict]) -> LLMTurn: ...


# --- Anthropic (Claude) -----------------------------------------------------------


class AnthropicLLM:
    def __init__(self) -> None:
        import anthropic

        s = get_settings()
        if not s.anthropic_api_key:
            raise RuntimeError("ANTHROPIC_API_KEY is not set")
        self._client = anthropic.Anthropic(api_key=s.anthropic_api_key, max_retries=3, timeout=60)
        self._model = s.agent_model or "claude-sonnet-5-5"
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


# --- OpenAI-compatible (Gemini, Groq, OpenRouter, OpenAI, ...) ------------------------

PRESETS: dict[str, dict[str, str]] = {
    # Free tier: https://aistudio.google.com/apikey
    "gemini": {"base_url": "https://generativelanguage.googleapis.com/v1beta/openai/", "model": "gemini-3.8-flash", "reasoning_effort": "low"},
    # Free tier: https://console.groq.com/keys
    "groq": {"base_url": "https://api.groq.com/openai/v1/", "model": "openai/gpt-oss-120b", "reasoning_effort": "low"},
    "openai": {"base_url": "https://api.openai.com/v1/", "model": "", "reasoning_effort": ""},
}

RAW_KEY = "_openai_tool_call"  # original tool_call kept so provider-specific fields round-trip


def to_openai_tools(tools: list[dict]) -> list[dict]:
    out = []
    for t in tools:
        fn: dict[str, Any] = {"name": t["name"], "description": t.get("description", "")}
        schema = t.get("input_schema") or {}
        if schema.get("properties"):  # some providers reject objects with no properties
            fn["parameters"] = schema
        out.append({"type": "function", "function": fn})
    return out


def to_openai_messages(system: list[dict], messages: list[dict]) -> list[dict]:
    out: list[dict] = [{"role": "system", "content": "\n\n".join(b["text"] for b in system if b.get("type") == "text")}]
    for m in messages:
        content = m["content"]
        if isinstance(content, str):
            out.append({"role": m["role"], "content": content})
            continue
        if m["role"] == "assistant":
            text = "\n".join(b["text"] for b in content if b.get("type") == "text")
            calls = []
            for b in content:
                if b.get("type") != "tool_use":
                    continue
                calls.append(b.get(RAW_KEY) or {
                    "id": b["id"], "type": "function",
                    "function": {"name": b["name"], "arguments": json.dumps(b.get("input") or {})},
                })
            msg: dict[str, Any] = {"role": "assistant", "content": text or None}
            if calls:
                msg["tool_calls"] = calls
            out.append(msg)
        else:
            texts = []
            for b in content:
                if b.get("type") == "tool_result":
                    out.append({"role": "tool", "tool_call_id": b["tool_use_id"], "content": str(b.get("content", ""))})
                elif b.get("type") == "text":
                    texts.append(b["text"])
            if texts:
                out.append({"role": "user", "content": "\n".join(texts)})
    return out


class OpenAICompatibleLLM:
    def __init__(self, provider: str) -> None:
        s = get_settings()
        preset = PRESETS.get(provider, PRESETS["openai"])
        if not s.llm_api_key:
            raise RuntimeError("LLM_API_KEY is not set")
        self._url = (s.llm_base_url or preset["base_url"]).rstrip("/") + "/chat/completions"
        # A Claude model name (e.g. left over from an Anthropic setup) means nothing to other providers.
        configured = s.agent_model.strip()
        self._model = configured if configured and not configured.lower().startswith("claude") else preset["model"]
        if not self._model:
            raise RuntimeError("Set AGENT_MODEL for this provider")
        self._reasoning = s.llm_reasoning_effort or preset["reasoning_effort"]
        self._headers = {"Authorization": f"Bearer {s.llm_api_key}", "Content-Type": "application/json"}
        self._max_tokens = s.agent_max_tokens

    def _post(self, payload: dict) -> dict:
        last_error = ""
        for attempt in range(3):
            try:
                resp = httpx.post(self._url, json=payload, headers=self._headers, timeout=60)
            except httpx.HTTPError as exc:
                last_error = f"network error: {exc}"
            else:
                if resp.status_code < 400:
                    return resp.json()
                last_error = f"HTTP {resp.status_code}: {resp.text[:300]}"
                if resp.status_code not in (429, 500, 502, 503, 504):
                    break
            time.sleep(1.5 * (attempt + 1))
        raise RuntimeError(f"LLM request failed ({last_error})")

    def complete(self, *, system: list[dict], messages: list[dict], tools: list[dict]) -> LLMTurn:
        payload: dict[str, Any] = {
            "model": self._model,
            "messages": to_openai_messages(system, messages),
            "tools": to_openai_tools(tools),
            "max_tokens": self._max_tokens,
        }
        if self._reasoning:
            payload["reasoning_effort"] = self._reasoning
        data = self._post(payload)
        choice = (data.get("choices") or [{}])[0]
        message = choice.get("message") or {}
        text = (message.get("content") or "").strip()

        calls: list[ToolCall] = []
        content: list[dict[str, Any]] = [{"type": "text", "text": text}] if text else []
        for raw in message.get("tool_calls") or []:
            fn = raw.get("function") or {}
            try:
                args = json.loads(fn.get("arguments") or "{}")
            except json.JSONDecodeError:
                args = {}
            call_id = raw.get("id") or f"call_{uuid.uuid4().hex[:12]}"
            raw = {**raw, "id": call_id}
            calls.append(ToolCall(id=call_id, name=fn.get("name", ""), input=args if isinstance(args, dict) else {}))
            content.append({"type": "tool_use", "id": call_id, "name": fn.get("name", ""), "input": args, RAW_KEY: raw})

        u = data.get("usage") or {}
        usage = {"input_tokens": u.get("prompt_tokens", 0) or 0, "output_tokens": u.get("completion_tokens", 0) or 0}
        return LLMTurn(text=text, tool_calls=calls, content=content, stop_reason=choice.get("finish_reason"), usage=usage)


# --- factory ------------------------------------------------------------------------


def _default_factory() -> LLM:
    provider = get_settings().resolved_llm_provider
    if provider == "anthropic":
        return AnthropicLLM()
    if provider in PRESETS:
        return OpenAICompatibleLLM(provider)
    raise RuntimeError("No AI provider configured: set LLM_PROVIDER + LLM_API_KEY (or ANTHROPIC_API_KEY)")


_llm_factory = _default_factory


def set_llm_factory(factory) -> None:
    """Used by tests to plug in a scripted LLM."""
    global _llm_factory
    _llm_factory = factory


def get_llm() -> LLM:
    return _llm_factory()
