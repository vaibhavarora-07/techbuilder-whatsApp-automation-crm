"""Runs one agent turn: builds history, loops over tool calls, and delivers human-paced replies."""

from __future__ import annotations

import json
import logging
import re
from collections.abc import Callable
from dataclasses import dataclass, field
from zoneinfo import ZoneInfo

from sqlalchemy.orm import Session

from app.config import get_settings
from app.models import Contact, Message, MessageDirection, MessageSender
from app.services import booking
from app.services.activity import log_activity
from app.services.agent.llm import LLM, get_llm
from app.services.agent.prompt import build_system_prompt
from app.services.agent.tools import TOOL_DEFINITIONS, ToolContext, run_tool
from app.services.app_settings import get_all_settings
from app.services.messaging import send_outbound

log = logging.getLogger(__name__)

MAX_TOOL_ROUNDS = 6
MAX_BUBBLES = 3
FALLBACK_TEXT = "Thanks for your message! Someone from our team will get back to you here shortly."


@dataclass
class AgentReply:
    bubbles: list[str]
    slot_picker: list[booking.Slot] = field(default_factory=list)
    events: list[str] = field(default_factory=list)
    usage: dict[str, int] = field(default_factory=dict)
    failed: bool = False


# --- history ---------------------------------------------------------------------


def _render(msg: Message) -> tuple[str, str] | None:
    """Return (role, text) for the model, or None to skip."""
    p = msg.payload or {}
    if msg.direction == MessageDirection.inbound:
        if msg.msg_type == "reply":
            rid, title = p.get("id", ""), p.get("title", msg.body)
            return "user", f"[Tapped option: {title}] (slot_id={rid})" if rid.startswith("slot:") else f"[Tapped: {title}]"
        if msg.msg_type == "media":
            caption = f' with caption "{msg.body}"' if msg.body else ""
            return "user", f"[Client sent a {p.get('kind', 'file')}{caption}. You can't open attachments.]"
        if msg.msg_type == "unsupported":
            return "user", "[Client sent a message type you can't read.]"
        return "user", msg.body
    if msg.sender == MessageSender.system:
        return None
    if msg.msg_type == "interactive":
        options = ", ".join(f"{o['title']} (slot_id={o['id']})" for o in p.get("options", []))
        return "assistant", f"{msg.body}\n[Slot options were sent as buttons: {options}]"
    if msg.msg_type == "template":
        return "assistant", f"[Template message sent: {p.get('template_name')}] {msg.body}"
    if msg.sender == MessageSender.user:
        name = msg.sender_user.name if msg.sender_user else "a team member"
        return "assistant", f"[Reply sent by {name} from the team:] {msg.body}"
    return "assistant", msg.body


def build_history(db: Session, contact: Contact) -> list[dict]:
    limit = get_settings().agent_history_messages
    rows = (
        db.query(Message)
        .filter(Message.conversation_id == contact.conversation.id)
        .order_by(Message.created_at.desc())
        .limit(limit)
        .all()
    )
    merged: list[dict] = []
    for msg in reversed(rows):
        rendered = _render(msg)
        if not rendered or not rendered[1].strip():
            continue
        role, text = rendered
        if merged and merged[-1]["role"] == role:
            merged[-1]["content"] += "\n\n" + text
        else:
            merged.append({"role": role, "content": text})
    while merged and merged[0]["role"] != "user":
        merged.pop(0)
    return merged


# --- output shaping --------------------------------------------------------------


def split_bubbles(text: str) -> list[str]:
    text = re.sub(r"^#+\s*", "", text, flags=re.MULTILINE)  # no markdown headings on WhatsApp
    text = re.sub(r"\*\*(.+?)\*\*", r"*\1*", text)  # WhatsApp bold is single asterisks
    parts = [p.strip() for p in re.split(r"\n\s*\n", text) if p.strip()]
    if len(parts) > MAX_BUBBLES:
        parts = parts[: MAX_BUBBLES - 1] + ["\n\n".join(parts[MAX_BUBBLES - 1:])]
    return parts


def typing_delay(text: str) -> float:
    """Roughly how long a fast human takes to type this (seconds)."""
    return min(1.2 + len(text) / 35.0, 7.0)


# --- main entry points --------------------------------------------------------------


def generate_reply(db: Session, contact: Contact, llm: LLM | None = None) -> AgentReply | None:
    history = build_history(db, contact)
    if not history or history[-1]["role"] != "user":
        return None  # nothing new from the client

    ctx = ToolContext(db=db, contact=contact)
    messages = list(history)
    texts: list[str] = []
    usage: dict[str, int] = {}

    try:
        llm = llm or get_llm()  # inside try: a missing API key must fall back, not crash
        system = build_system_prompt(db, contact)
        for _ in range(MAX_TOOL_ROUNDS):
            turn = llm.complete(system=system, messages=messages, tools=TOOL_DEFINITIONS)
            for k, v in turn.usage.items():
                usage[k] = usage.get(k, 0) + v
            if turn.text:
                texts.append(turn.text)
            if not turn.tool_calls:
                break
            messages.append({"role": "assistant", "content": turn.content})
            results = []
            for call in turn.tool_calls:
                result = run_tool(ctx, call.name, call.input)
                results.append({"type": "tool_result", "tool_use_id": call.id, "content": json.dumps(result, default=str)})
            messages.append({"role": "user", "content": results})
            db.refresh(contact)
    except Exception:  # noqa: BLE001
        log.exception("Agent LLM call failed for contact %s", contact.id)
        return AgentReply(bubbles=[], events=ctx.events, failed=True)

    bubbles = split_bubbles("\n\n".join(texts))
    if not bubbles and not ctx.pending_slot_picker:
        return AgentReply(bubbles=[], events=ctx.events, failed=True)
    return AgentReply(bubbles=bubbles, slot_picker=ctx.pending_slot_picker, events=ctx.events, usage=usage)


def deliver_reply(
    db: Session,
    contact: Contact,
    reply: AgentReply,
    pacer: Callable[[str, int], None] | None = None,
    commit_each: bool = False,
) -> list[Message]:
    """Send the reply bubbles (and slot picker) through WhatsApp, pacing them like a human.

    commit_each=True commits after every bubble so the CRM inbox shows them live.
    """
    sent: list[Message] = []
    conv = contact.conversation

    if reply.failed:
        conv.needs_attention = True
        conv.handoff_reason = conv.handoff_reason or "The AI agent couldn't reply — please respond manually"
        log_activity(db, contact.id, "agent_error", "AI agent failed to reply; flagged for the team", actor="system")
        last_bot = (
            db.query(Message)
            .filter(Message.conversation_id == conv.id, Message.sender == MessageSender.bot)
            .order_by(Message.created_at.desc())
            .first()
        )
        if not last_bot or last_bot.body != FALLBACK_TEXT:
            sent.append(send_outbound(db, contact, sender=MessageSender.bot, body=FALLBACK_TEXT))
        return sent

    for i, bubble in enumerate(reply.bubbles):
        if pacer:
            pacer(bubble, i)
        sent.append(send_outbound(db, contact, sender=MessageSender.bot, body=bubble))
        if commit_each:
            db.commit()

    if reply.slot_picker:
        tz = ZoneInfo(get_all_settings(db)["timezone"])
        options = [{"id": s.id, "title": s.label(tz), "description": f"{int((s.end - s.start).total_seconds() // 60)} min video call"} for s in reply.slot_picker]
        body = "Tap a time that works for you 👇" if len(options) <= 3 else "Pick a time that works for you 👇"
        if pacer:
            pacer(body, len(reply.bubbles))
        sent.append(send_outbound(
            db, contact, sender=MessageSender.bot, body=body, msg_type="interactive",
            payload={"kind": "slots", "options": options, "button_label": "See times"},
        ))
    return sent
