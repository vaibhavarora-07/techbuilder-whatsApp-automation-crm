"""OpenAI-compatible provider (Gemini / Groq): request format, tool calls and round-tripping."""

import json

import httpx
import pytest

from app.config import get_settings
from app.models import Contact
from app.services.agent import llm as llm_module
from app.services.agent.llm import OpenAICompatibleLLM, to_openai_messages, to_openai_tools
from app.services.agent.tools import TOOL_DEFINITIONS


def test_tools_convert_and_skip_empty_parameters():
    tools = to_openai_tools(TOOL_DEFINITIONS)
    by_name = {t["function"]["name"]: t["function"] for t in tools}
    assert by_name["book_meeting"]["parameters"]["required"] == ["slot_id"]
    assert "parameters" not in by_name["get_my_meeting"]


def test_messages_convert_tool_round_trip():
    raw = {"id": "c1", "type": "function", "function": {"name": "x", "arguments": "{}"}, "extra_content": {"google": {"thought_signature": "sig"}}}
    msgs = to_openai_messages(
        [{"type": "text", "text": "SYS"}],
        [
            {"role": "user", "content": "hi"},
            {"role": "assistant", "content": [{"type": "tool_use", "id": "c1", "name": "x", "input": {}, "_openai_tool_call": raw}]},
            {"role": "user", "content": [{"type": "tool_result", "tool_use_id": "c1", "content": '{"ok": true}'}]},
        ],
    )
    assert msgs[0] == {"role": "system", "content": "SYS"}
    assert msgs[2]["tool_calls"] == [raw]  # provider-specific fields (Gemini thought signature) preserved
    assert msgs[3] == {"role": "tool", "tool_call_id": "c1", "content": '{"ok": true}'}


@pytest.fixture
def gemini(monkeypatch):
    s = get_settings()
    monkeypatch.setattr(s, "llm_provider", "gemini")
    monkeypatch.setattr(s, "llm_api_key", "test-key")
    monkeypatch.setattr(s, "agent_model", "")
    original = llm_module._llm_factory
    llm_module.set_llm_factory(llm_module._default_factory)

    replies: list[dict] = []
    requests: list[dict] = []

    def fake_post(url, json=None, headers=None, timeout=None):  # noqa: A002
        requests.append({"url": url, "json": json, "headers": headers})
        return httpx.Response(200, json=replies.pop(0))

    monkeypatch.setattr(httpx, "post", fake_post)
    yield replies, requests
    llm_module.set_llm_factory(original)


def _msg(content=None, tool_calls=None):
    return {"choices": [{"message": {"role": "assistant", "content": content, "tool_calls": tool_calls}, "finish_reason": "stop"}],
            "usage": {"prompt_tokens": 10, "completion_tokens": 5}}


def test_gemini_agent_turn_end_to_end(admin_client, db, gemini):
    replies, requests = gemini
    replies += [
        _msg(tool_calls=[{"id": "call_a", "type": "function", "extra_content": {"google": {"thought_signature": "abc"}},
                          "function": {"name": "update_lead_profile", "arguments": json.dumps({"name": "Rahul", "business_type": "Gym"})}}]),
        _msg(content="Nice to meet you Rahul!\n\nWhat would you like the website to do for the gym?"),
    ]
    r = admin_client.post("/api/playground", json={"text": "hi I'm Rahul, I run a gym"})
    assert r.status_code == 200, r.text
    bot = [m["body"] for m in r.json()["messages"] if m["sender"] == "bot"]
    assert bot == ["Nice to meet you Rahul!", "What would you like the website to do for the gym?"]

    first, second = requests
    assert first["url"] == "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions"
    assert first["headers"]["Authorization"] == "Bearer test-key"
    assert first["json"]["model"] == "gemini-3.8-flash" and first["json"]["reasoning_effort"] == "low"
    assert first["json"]["messages"][0]["role"] == "system" and "knowledge_base" in first["json"]["messages"][0]["content"]
    # The second request carries the tool call (with its thought signature) and the tool result.
    assert second["json"]["messages"][-2]["tool_calls"][0]["extra_content"]["google"]["thought_signature"] == "abc"
    assert second["json"]["messages"][-1]["role"] == "tool"

    contact = db.query(Contact).filter(Contact.is_test.is_(True)).one()
    assert contact.name == "Rahul" and contact.business_type == "Gym"


def test_provider_error_falls_back_politely(admin_client, db, gemini, monkeypatch):
    monkeypatch.setattr(httpx, "post", lambda *a, **k: httpx.Response(400, text="bad model"))
    r = admin_client.post("/api/playground", json={"text": "hello"})
    bot = [m for m in r.json()["messages"] if m["sender"] == "bot"]
    assert len(bot) == 1 and "team will get back" in bot[0]["body"]


def test_unconfigured_provider_raises(monkeypatch):
    s = get_settings()
    monkeypatch.setattr(s, "llm_provider", "gemini")
    monkeypatch.setattr(s, "llm_api_key", "")
    with pytest.raises(RuntimeError):
        OpenAICompatibleLLM("gemini")


def test_claude_model_name_ignored_for_gemini(monkeypatch):
    s = get_settings()
    monkeypatch.setattr(s, "llm_api_key", "k")
    monkeypatch.setattr(s, "agent_model", "claude-sonnet-5-5")
    assert OpenAICompatibleLLM("gemini")._model == "gemini-3.8-flash"
    monkeypatch.setattr(s, "agent_model", "gemini-3.6-flash")
    assert OpenAICompatibleLLM("gemini")._model == "gemini-3.6-flash"
