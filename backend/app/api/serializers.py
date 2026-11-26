"""Model → response helpers shared by the API routers."""

from __future__ import annotations

from app.models import Appointment, Conversation, Message
from app.schemas import AppointmentOut, ConversationListItem, MessageOut
from app.services.messaging import window_open


def conversation_item(conv: Conversation) -> ConversationListItem:
    c = conv.contact
    return ConversationListItem(
        id=conv.id, contact_id=c.id, contact_name=c.display_name, wa_phone=c.wa_phone, mode=conv.mode,
        needs_attention=conv.needs_attention, handoff_reason=conv.handoff_reason,
        last_message_at=conv.last_message_at, last_message_preview=conv.last_message_preview,
        unread_count=conv.unread_count or 0, stage=c.lead.stage if c.lead else None, is_test=c.is_test,
        window_open=window_open(conv) or c.is_test,
    )


def message_out(msg: Message) -> MessageOut:
    out = MessageOut.model_validate(msg)
    out.direction = msg.direction.value
    out.sender = msg.sender.value
    out.status = msg.status.value
    out.sender_name = msg.sender_user.name if msg.sender_user else None
    return out


def appointment_out(appt: Appointment) -> AppointmentOut:
    out = AppointmentOut.model_validate(appt)
    out.contact_name = appt.contact.display_name if appt.contact else None
    out.wa_phone = appt.contact.wa_phone if appt.contact else None
    return out
