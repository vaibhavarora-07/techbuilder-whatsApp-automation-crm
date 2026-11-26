"""Agent playground: chat with the real agent from the CRM without WhatsApp.

Each team member gets a private test contact. Bookings made here are real appointments on the
test contact (they block slots), so cancel them or use Reset when you're done.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.api.serializers import message_out
from app.db import get_db
from app.deps import get_current_user
from app.models import Contact, Message, User
from app.schemas import PlaygroundIn
from app.services.agent.runner import deliver_reply, generate_reply
from app.services.messaging import get_or_create_contact, record_inbound

router = APIRouter(prefix="/api/playground", tags=["playground"])


def _test_phone(user: User) -> str:
    return f"test{user.id[:12]}"


def _contact(db: Session, user: User) -> Contact:
    return get_or_create_contact(db, _test_phone(user), f"{user.name} (test)", is_test=True, source="Playground")


@router.get("")
def history(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    contact = _contact(db, user)
    db.commit()
    msgs = db.query(Message).filter(Message.conversation_id == contact.conversation.id).order_by(Message.created_at).all()
    return {"contact_id": contact.id, "conversation_id": contact.conversation.id, "messages": [message_out(m) for m in msgs]}


@router.post("")
def send(body: PlaygroundIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if not (body.text and body.text.strip()) and not body.reply_id:
        raise HTTPException(400, "Type a message")
    contact = _contact(db, user)
    if body.reply_id:
        record_inbound(db, contact.conversation, body=body.reply_title or body.reply_id, msg_type="reply",
                       payload={"id": body.reply_id, "title": body.reply_title or body.reply_id})
    else:
        record_inbound(db, contact.conversation, body=body.text.strip())
    db.commit()

    reply = generate_reply(db, contact)
    events: list[str] = []
    if reply:
        events = reply.events
        db.commit()
        deliver_reply(db, contact, reply)
    contact.conversation.unread_count = 0
    db.commit()
    msgs = db.query(Message).filter(Message.conversation_id == contact.conversation.id).order_by(Message.created_at).all()
    return {
        "contact_id": contact.id,
        "messages": [message_out(m) for m in msgs],
        "events": events,
        "usage": reply.usage if reply else {},
    }


@router.post("/reset", status_code=204)
def reset(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    contact = db.query(Contact).filter(Contact.wa_phone == _test_phone(user)).one_or_none()
    if contact:
        db.delete(contact)
        db.commit()
