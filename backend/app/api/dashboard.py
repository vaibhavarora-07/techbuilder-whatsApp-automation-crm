"""Dashboard metrics."""

from __future__ import annotations

from datetime import timedelta

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func
from sqlalchemy.orm import Session, joinedload

from app.api.serializers import appointment_out, conversation_item
from app.db import get_db
from app.deps import get_current_user
from app.models import (
    ACTIVE_APPOINTMENT_STATUSES,
    Appointment,
    AppointmentStatus,
    Contact,
    Conversation,
    Lead,
    LeadStage,
    Message,
    MessageDirection,
    MessageSender,
    User,
)
from app.utils import now_utc

router = APIRouter(prefix="/api/dashboard", tags=["dashboard"])

FUNNEL = [
    ("Conversations", None),
    ("Engaged", [LeadStage.engaged, LeadStage.qualified, LeadStage.meeting_booked, LeadStage.meeting_done, LeadStage.proposal_sent, LeadStage.won]),
    ("Qualified", [LeadStage.qualified, LeadStage.meeting_booked, LeadStage.meeting_done, LeadStage.proposal_sent, LeadStage.won]),
    ("Meeting booked", [LeadStage.meeting_booked, LeadStage.meeting_done, LeadStage.proposal_sent, LeadStage.won]),
    ("Won", [LeadStage.won]),
]


@router.get("")
def dashboard(days: int = Query(30, ge=1, le=365), _: User = Depends(get_current_user), db: Session = Depends(get_db)):
    now = now_utc()
    since = now - timedelta(days=days)
    real = Contact.is_test.is_(False)

    new_contacts = db.query(func.count(Contact.id)).filter(real, Contact.created_at >= since).scalar() or 0
    leads_q = db.query(Lead).join(Contact).filter(real, Contact.created_at >= since)
    funnel = []
    for label, stages in FUNNEL:
        count = new_contacts if stages is None else leads_q.filter(Lead.stage.in_(stages)).count()
        funnel.append({"label": label, "count": count})

    booked = (
        db.query(func.count(Appointment.id)).join(Contact)
        .filter(real, Appointment.created_at >= since, Appointment.status != AppointmentStatus.cancelled).scalar() or 0
    )
    completed = db.query(func.count(Appointment.id)).join(Contact).filter(real, Appointment.start_at >= since, Appointment.status == AppointmentStatus.completed).scalar() or 0
    no_shows = db.query(func.count(Appointment.id)).join(Contact).filter(real, Appointment.start_at >= since, Appointment.status == AppointmentStatus.no_show).scalar() or 0

    inbound = db.query(func.count(Message.id)).join(Conversation).join(Contact).filter(real, Message.created_at >= since, Message.direction == MessageDirection.inbound).scalar() or 0
    bot_msgs = db.query(func.count(Message.id)).join(Conversation).join(Contact).filter(real, Message.created_at >= since, Message.sender == MessageSender.bot).scalar() or 0
    team_msgs = db.query(func.count(Message.id)).join(Conversation).join(Contact).filter(real, Message.created_at >= since, Message.sender == MessageSender.user).scalar() or 0

    attention = (
        db.query(Conversation).join(Contact).options(joinedload(Conversation.contact).joinedload(Contact.lead))
        .filter(real, Conversation.needs_attention.is_(True)).order_by(Conversation.last_message_at.desc()).limit(10).all()
    )
    upcoming = (
        db.query(Appointment).join(Contact).options(joinedload(Appointment.contact))
        .filter(real, Appointment.status.in_(ACTIVE_APPOINTMENT_STATUSES), Appointment.end_at >= now)
        .order_by(Appointment.start_at).limit(8).all()
    )
    services: dict[str, int] = {}
    for (svc_list,) in db.query(Lead.services).join(Contact).filter(real, Contact.created_at >= since).all():
        for s in svc_list or []:
            services[s] = services.get(s, 0) + 1
    top_services = sorted(services.items(), key=lambda kv: kv[1], reverse=True)[:8]

    daily = []
    for i in range(min(days, 30) - 1, -1, -1):
        day_start = (now - timedelta(days=i)).replace(hour=0, minute=0, second=0, microsecond=0)
        day_end = day_start + timedelta(days=1)
        daily.append({
            "date": day_start.date().isoformat(),
            "contacts": db.query(func.count(Contact.id)).filter(real, Contact.created_at >= day_start, Contact.created_at < day_end).scalar() or 0,
            "meetings": db.query(func.count(Appointment.id)).join(Contact).filter(real, Appointment.created_at >= day_start, Appointment.created_at < day_end).scalar() or 0,
        })

    return {
        "period_days": days,
        "kpis": {
            "new_contacts": new_contacts,
            "meetings_booked": booked,
            "booking_rate": round(booked / new_contacts * 100, 1) if new_contacts else 0.0,
            "meetings_completed": completed,
            "no_shows": no_shows,
            "needs_attention": db.query(func.count(Conversation.id)).join(Contact).filter(real, Conversation.needs_attention.is_(True)).scalar() or 0,
            "inbound_messages": inbound,
            "bot_messages": bot_msgs,
            "team_messages": team_msgs,
        },
        "funnel": funnel,
        "daily": daily,
        "top_services": [{"service": s, "count": c} for s, c in top_services],
        "attention": [conversation_item(c).model_dump(mode="json") for c in attention],
        "upcoming": [appointment_out(a).model_dump(mode="json") for a in upcoming],
    }
