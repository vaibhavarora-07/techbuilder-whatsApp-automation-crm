"""Contacts, conversations and message delivery — the shared core used by the webhook,
the AI agent, team replies from the CRM and the playground."""

from __future__ import annotations

import logging
from datetime import timedelta

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.config import get_settings
from app.models import (
    Contact,
    Conversation,
    Lead,
    Message,
    MessageDirection,
    MessageSender,
    MessageStatus,
)
from app.services.activity import log_activity
from app.services.whatsapp import SendResult, WhatsAppClient
from app.utils import as_utc, now_utc, truncate

log = logging.getLogger(__name__)

SERVICE_WINDOW = timedelta(hours=24)


class MessagingError(Exception):
    pass


def get_or_create_contact(db: Session, wa_phone: str, profile_name: str | None = None, *, is_test: bool = False, source: str | None = None) -> Contact:
    contact = db.query(Contact).filter(Contact.wa_phone == wa_phone).one_or_none()
    if contact is None:
        contact = Contact(wa_phone=wa_phone, profile_name=profile_name, is_test=is_test, source=source)
        db.add(contact)
        try:
            db.flush()
        except IntegrityError:  # created concurrently by another webhook delivery
            db.rollback()
            contact = db.query(Contact).filter(Contact.wa_phone == wa_phone).one()
        else:
            db.add(Conversation(contact_id=contact.id))
            db.add(Lead(contact_id=contact.id))
            log_activity(db, contact.id, "contact_created", "New contact started a WhatsApp conversation", actor="contact")
            db.flush()
    elif profile_name and contact.profile_name != profile_name:
        contact.profile_name = profile_name
    if contact.conversation is None:
        db.add(Conversation(contact_id=contact.id))
    if contact.lead is None:
        db.add(Lead(contact_id=contact.id))
    db.flush()
    db.refresh(contact)
    return contact


def window_expires_at(conv: Conversation):
    last = as_utc(conv.last_inbound_at)
    return last + SERVICE_WINDOW if last else None


def window_open(conv: Conversation) -> bool:
    expires = window_expires_at(conv)
    return bool(expires and expires > now_utc())


def _touch(conv: Conversation, preview: str) -> None:
    conv.last_message_at = now_utc()
    conv.last_message_preview = truncate(preview.replace("\n", " "), 280)


def record_inbound(
    db: Session,
    conv: Conversation,
    *,
    body: str,
    msg_type: str = "text",
    payload: dict | None = None,
    wa_message_id: str | None = None,
) -> Message | None:
    """Store an inbound message. Returns None when it is a duplicate webhook delivery."""
    if wa_message_id and db.query(Message.id).filter(Message.wa_message_id == wa_message_id).first():
        return None
    msg = Message(
        conversation_id=conv.id, direction=MessageDirection.inbound, sender=MessageSender.contact,
        msg_type=msg_type, body=body, payload=payload, wa_message_id=wa_message_id, status=MessageStatus.received,
    )
    db.add(msg)
    conv.last_inbound_at = now_utc()
    conv.unread_count = (conv.unread_count or 0) + 1
    _touch(conv, body)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        return None
    return msg


def _deliver(contact: Contact, msg: Message) -> SendResult | None:
    """Send via WhatsApp. Returns None when the message is simulated (test contact / no credentials)."""
    if contact.is_test or not get_settings().whatsapp_configured:
        return None
    client = WhatsAppClient()
    p = msg.payload or {}
    if msg.msg_type == "template":
        return client.send_template(contact.wa_phone, p["template_name"], p.get("language", "en"), p.get("body_params", []))
    if msg.msg_type == "interactive":
        options = p.get("options", [])
        if len(options) <= 3:
            return client.send_buttons(contact.wa_phone, msg.body, [(o["id"], o["title"]) for o in options])
        return client.send_list(contact.wa_phone, msg.body, p.get("button_label", "See times"), [(o["id"], o["title"], o.get("description", "")) for o in options])
    return client.send_text(contact.wa_phone, msg.body)


def send_outbound(
    db: Session,
    contact: Contact,
    *,
    sender: MessageSender,
    body: str,
    msg_type: str = "text",
    payload: dict | None = None,
    user_id: str | None = None,
    enforce_window: bool = True,
) -> Message:
    conv = contact.conversation
    if enforce_window and msg_type != "template" and not contact.is_test and not window_open(conv):
        raise MessagingError("The 24-hour WhatsApp window is closed. Send an approved template instead.")

    msg = Message(
        conversation_id=conv.id, direction=MessageDirection.outbound, sender=sender, sender_user_id=user_id,
        msg_type=msg_type, body=body, payload=payload, status=MessageStatus.queued,
    )
    db.add(msg)
    db.flush()

    result = _deliver(contact, msg)
    if result is None:
        msg.status = MessageStatus.simulated
    elif result.ok:
        msg.status = MessageStatus.sent
        msg.wa_message_id = result.wa_message_id
    else:
        msg.status = MessageStatus.failed
        msg.error = result.error
    _touch(conv, body)
    db.flush()
    return msg


def apply_status_update(db: Session, wa_message_id: str, status: str, error: str | None = None) -> None:
    msg = db.query(Message).filter(Message.wa_message_id == wa_message_id).one_or_none()
    if msg is None:
        return
    order = {MessageStatus.sent: 1, MessageStatus.delivered: 2, MessageStatus.read: 3}
    try:
        new_status = MessageStatus(status)
    except ValueError:
        return
    if new_status == MessageStatus.failed:
        msg.status, msg.error = new_status, error
    elif order.get(new_status, 0) > order.get(msg.status, 0):
        msg.status = new_status
