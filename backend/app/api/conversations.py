"""Inbox: conversations, team replies, takeover / return to bot."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import or_
from sqlalchemy.orm import Session, joinedload

from app.api.serializers import conversation_item, message_out
from app.db import get_db
from app.deps import get_current_user
from app.models import Contact, Conversation, ConversationMode, Lead, Message, MessageSender, User
from app.schemas import ConversationDetail, ConversationListItem, ModeIn, SendMessageIn, SendTemplateIn
from app.services.activity import log_activity
from app.services.messaging import MessagingError, send_outbound, window_expires_at

router = APIRouter(prefix="/api/conversations", tags=["inbox"])


def _get(db: Session, conversation_id: str) -> Conversation:
    conv = db.get(Conversation, conversation_id)
    if not conv:
        raise HTTPException(404, "Conversation not found")
    return conv


@router.get("", response_model=list[ConversationListItem])
def list_conversations(
    filter: str = Query("all", pattern="^(all|attention|human|bot|test)$"),
    q: str | None = Query(None, max_length=100),
    _: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    query = (
        db.query(Conversation)
        .join(Contact)
        .outerjoin(Lead, Lead.contact_id == Contact.id)
        .options(joinedload(Conversation.contact).joinedload(Contact.lead))
        .filter(Conversation.last_message_at.isnot(None))
    )
    if filter == "test":
        query = query.filter(Contact.is_test.is_(True))
    else:
        query = query.filter(Contact.is_test.is_(False))
    if filter == "attention":
        query = query.filter(Conversation.needs_attention.is_(True))
    elif filter == "human":
        query = query.filter(Conversation.mode == ConversationMode.human)
    elif filter == "bot":
        query = query.filter(Conversation.mode == ConversationMode.bot)
    if q:
        like = f"%{q.strip()}%"
        query = query.filter(or_(Contact.name.ilike(like), Contact.profile_name.ilike(like), Contact.wa_phone.ilike(like), Contact.company.ilike(like)))
    convs = query.order_by(Conversation.needs_attention.desc(), Conversation.last_message_at.desc()).limit(200).all()
    return [conversation_item(c) for c in convs]


@router.get("/{conversation_id}", response_model=ConversationDetail)
def get_conversation(conversation_id: str, _: User = Depends(get_current_user), db: Session = Depends(get_db)):
    conv = _get(db, conversation_id)
    messages = (
        db.query(Message).options(joinedload(Message.sender_user))
        .filter(Message.conversation_id == conv.id).order_by(Message.created_at).limit(500).all()
    )
    return ConversationDetail(
        **conversation_item(conv).model_dump(),
        window_expires_at=window_expires_at(conv),
        messages=[message_out(m) for m in messages],
    )


@router.post("/{conversation_id}/read", status_code=204)
def mark_read(conversation_id: str, _: User = Depends(get_current_user), db: Session = Depends(get_db)):
    _get(db, conversation_id).unread_count = 0
    db.commit()


@router.post("/{conversation_id}/messages")
def send_message(conversation_id: str, body: SendMessageIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    conv = _get(db, conversation_id)
    try:
        msg = send_outbound(db, conv.contact, sender=MessageSender.user, body=body.body.strip(), user_id=user.id)
    except MessagingError as exc:
        raise HTTPException(409, str(exc)) from exc
    # A team member replying means a human is handling this chat now.
    if conv.mode == ConversationMode.bot:
        conv.mode = ConversationMode.human
        log_activity(db, conv.contact_id, "takeover", f"{user.name} took over the chat", actor="user", actor_user_id=user.id)
    conv.needs_attention = False
    conv.assigned_user_id = conv.assigned_user_id or user.id
    conv.unread_count = 0
    db.commit()
    return message_out(msg)


@router.post("/{conversation_id}/template")
def send_template(conversation_id: str, body: SendTemplateIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    conv = _get(db, conversation_id)
    msg = send_outbound(
        db, conv.contact, sender=MessageSender.user, user_id=user.id, msg_type="template",
        body=f"Template: {body.template_name}" + (f" ({', '.join(body.body_params)})" if body.body_params else ""),
        payload={"template_name": body.template_name, "language": body.language, "body_params": body.body_params},
    )
    log_activity(db, conv.contact_id, "template_sent", f"{user.name} sent template '{body.template_name}'", actor="user", actor_user_id=user.id)
    db.commit()
    return message_out(msg)


@router.post("/{conversation_id}/mode", response_model=ConversationListItem)
def set_mode(conversation_id: str, body: ModeIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    conv = _get(db, conversation_id)
    if conv.mode != body.mode:
        conv.mode = body.mode
        if body.mode == ConversationMode.human:
            conv.assigned_user_id = user.id
            log_activity(db, conv.contact_id, "takeover", f"{user.name} took over the chat (AI paused)", actor="user", actor_user_id=user.id)
        else:
            conv.needs_attention = False
            conv.handoff_reason = None
            log_activity(db, conv.contact_id, "returned_to_bot", f"{user.name} handed the chat back to the AI agent", actor="user", actor_user_id=user.id)
    db.commit()
    return conversation_item(conv)


@router.post("/{conversation_id}/resolve", response_model=ConversationListItem)
def resolve_attention(conversation_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    conv = _get(db, conversation_id)
    if conv.needs_attention:
        conv.needs_attention = False
        log_activity(db, conv.contact_id, "attention_resolved", f"{user.name} marked the alert as handled", actor="user", actor_user_id=user.id)
        conv.handoff_reason = None
    db.commit()
    return conversation_item(conv)
