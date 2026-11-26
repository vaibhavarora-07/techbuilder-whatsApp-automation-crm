"""Inbound pipeline: webhook payload → CRM records → (debounced) AI agent reply."""

from __future__ import annotations

import logging
import threading
import time
from collections import defaultdict

from sqlalchemy.orm import Session

from app.config import get_settings
from app.db import session_scope
from app.models import Contact, Conversation, ConversationMode, Message, MessageDirection
from app.services.agent.runner import deliver_reply, generate_reply, typing_delay
from app.services.app_settings import get_setting
from app.services.messaging import apply_status_update, get_or_create_contact, record_inbound
from app.services.whatsapp import WhatsAppClient
from app.utils import normalize_phone

log = logging.getLogger(__name__)

MEDIA_TYPES = {"image", "audio", "video", "document", "sticker", "location", "contacts"}

_conversation_locks: dict[str, threading.Lock] = defaultdict(threading.Lock)
_locks_guard = threading.Lock()


def _lock_for(conversation_id: str) -> threading.Lock:
    with _locks_guard:
        return _conversation_locks[conversation_id]


def _parse_message(m: dict) -> tuple[str, str, dict | None]:
    """Return (msg_type, body, payload) for a WhatsApp inbound message object."""
    mtype = m.get("type")
    if mtype == "text":
        return "text", m.get("text", {}).get("body", ""), None
    if mtype == "interactive":
        inter = m.get("interactive", {})
        reply = inter.get("button_reply") or inter.get("list_reply") or {}
        return "reply", reply.get("title", ""), {"id": reply.get("id", ""), "title": reply.get("title", "")}
    if mtype == "button":  # quick-reply button on a template
        btn = m.get("button", {})
        return "reply", btn.get("text", ""), {"id": btn.get("payload", ""), "title": btn.get("text", "")}
    if mtype in MEDIA_TYPES:
        media = m.get(mtype, {}) if isinstance(m.get(mtype), dict) else {}
        return "media", media.get("caption", "") or "", {"kind": "voice note" if mtype == "audio" else mtype, "media_id": media.get("id")}
    return "unsupported", "", {"type": mtype}


def process_webhook_payload(db: Session, payload: dict) -> list[tuple[str, str]]:
    """Store everything from one webhook call. Returns [(conversation_id, inbound_message_id)] that may need a bot reply."""
    to_reply: dict[str, str] = {}
    for entry in payload.get("entry", []):
        for change in entry.get("changes", []):
            value = change.get("value", {})
            profiles = {c.get("wa_id"): (c.get("profile") or {}).get("name") for c in value.get("contacts", [])}

            for status in value.get("statuses", []):
                errors = status.get("errors") or []
                error = f"{errors[0].get('code')}: {errors[0].get('title')}" if errors else None
                apply_status_update(db, status.get("id", ""), status.get("status", ""), error)

            for m in value.get("messages", []):
                if m.get("type") in ("reaction", "system", "ephemeral"):
                    continue
                phone = normalize_phone(m.get("from", ""))
                if not phone:
                    continue
                contact = get_or_create_contact(db, phone, profiles.get(m.get("from")), source=_referral_source(m))
                msg_type, body, extra = _parse_message(m)
                msg = record_inbound(db, contact.conversation, body=body, msg_type=msg_type, payload=extra, wa_message_id=m.get("id"))
                if msg is not None:
                    to_reply[contact.conversation.id] = msg.id
    db.commit()
    return list(to_reply.items())


def _referral_source(m: dict) -> str | None:
    """Click-to-WhatsApp ads include a referral object."""
    ref = m.get("referral")
    if not ref:
        return None
    return f"Ad: {ref.get('headline') or ref.get('source_type') or 'click-to-WhatsApp'}"[:120]


def should_bot_reply(db: Session, conv: Conversation) -> bool:
    return bool(get_setting(db, "bot_enabled")) and conv.mode == ConversationMode.bot


def reply_to_conversation(conversation_id: str, trigger_message_id: str) -> None:
    """Background task: wait for the client to finish typing, then answer everything at once."""
    settings = get_settings()
    time.sleep(settings.agent_debounce_seconds)

    with _lock_for(conversation_id):
        with session_scope() as db:
            conv = db.get(Conversation, conversation_id)
            if conv is None or not should_bot_reply(db, conv):
                return
            latest_inbound = (
                db.query(Message)
                .filter(Message.conversation_id == conv.id, Message.direction == MessageDirection.inbound)
                .order_by(Message.created_at.desc())
                .first()
            )
            if latest_inbound is None or latest_inbound.id != trigger_message_id:
                return  # a newer message arrived; its own task will reply to all of them
            contact: Contact = conv.contact

            client = WhatsAppClient() if settings.whatsapp_configured and not contact.is_test else None
            if client and latest_inbound.wa_message_id:
                client.mark_read(latest_inbound.wa_message_id, typing=settings.whatsapp_typing_indicator)

            reply = generate_reply(db, contact)
            if reply is None:
                return

            def pacer(text: str, index: int) -> None:
                if not settings.humanize_delays:
                    return
                if index > 0 and client and latest_inbound.wa_message_id:
                    client.mark_read(latest_inbound.wa_message_id, typing=settings.whatsapp_typing_indicator)
                time.sleep(typing_delay(text))

            db.commit()  # persist tool results (lead updates, bookings) before the slow, paced sending
            deliver_reply(db, contact, reply, pacer=pacer, commit_each=True)
            conv.unread_count = 0
            if reply.events:
                log.info("Agent turn for %s: %s", contact.wa_phone, "; ".join(reply.events))
