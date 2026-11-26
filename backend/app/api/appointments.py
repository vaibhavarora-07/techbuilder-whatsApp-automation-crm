"""Meetings: list, book manually, reschedule, update status, available slots."""

from __future__ import annotations

from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session, joinedload

from app.api.serializers import appointment_out
from app.db import get_db
from app.deps import get_current_user
from app.models import ACTIVE_APPOINTMENT_STATUSES, Appointment, AppointmentStatus, Contact, LeadStage, MessageSender, User
from app.schemas import AppointmentCreate, AppointmentOut, AppointmentUpdate, SlotOut
from app.services import booking
from app.services.activity import log_activity
from app.services.app_settings import get_all_settings
from app.services.messaging import MessagingError, send_outbound, window_open
from app.utils import as_utc, fmt_ist, now_utc

router = APIRouter(prefix="/api/appointments", tags=["appointments"])


def _notify(db: Session, contact: Contact, text: str) -> str | None:
    """Tell the client on WhatsApp if the 24h window is open. Returns a warning otherwise."""
    if not (window_open(contact.conversation) or contact.is_test):
        return "Client not notified: the 24-hour WhatsApp window is closed. Send a template from the inbox."
    try:
        send_outbound(db, contact, sender=MessageSender.system, body=text)
    except MessagingError as exc:
        return str(exc)
    return None


@router.get("", response_model=list[AppointmentOut])
def list_appointments(
    scope: str = Query("upcoming", pattern="^(upcoming|past|all)$"),
    _: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    query = db.query(Appointment).options(joinedload(Appointment.contact)).join(Contact).filter(Contact.is_test.is_(False))
    now = now_utc()
    if scope == "upcoming":
        query = query.filter(Appointment.end_at >= now).order_by(Appointment.start_at)
    elif scope == "past":
        query = query.filter(Appointment.end_at < now).order_by(Appointment.start_at.desc())
    else:
        query = query.order_by(Appointment.start_at.desc())
    return [appointment_out(a) for a in query.limit(500).all()]


@router.get("/slots", response_model=list[SlotOut])
def open_slots(
    day: date | None = None,
    exclude_appointment_id: str | None = None,
    _: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    tz = ZoneInfo(get_all_settings(db)["timezone"])
    slots = booking.all_open_slots(db, exclude_appointment_id=exclude_appointment_id)
    if day:
        slots = [s for s in slots if s.start.astimezone(tz).date() == day]
    return [SlotOut(start_at=s.start, end_at=s.end, label=s.label(tz)) for s in slots[:200]]


@router.post("", status_code=201)
def create_appointment(body: AppointmentCreate, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    contact = db.get(Contact, body.contact_id)
    if not contact:
        raise HTTPException(404, "Contact not found")
    try:
        appt = booking.book_meeting(
            db, contact, body.start_at, booked_by="user", actor_user_id=user.id,
            meet_link=body.meet_link, notes=body.notes, skip_availability_check=True,
        )
    except booking.BookingError as exc:
        raise HTTPException(409, str(exc)) from exc
    warning = None
    if body.notify_client:
        link = f"\n{appt.meet_link}" if appt.meet_link else ""
        warning = _notify(db, contact, f"Your meeting with TechBuilder is booked for {fmt_ist(appt.start_at)} (IST).{link}")
    db.commit()
    return {"appointment": appointment_out(appt), "warning": warning}


@router.patch("/{appointment_id}")
def update_appointment(appointment_id: str, body: AppointmentUpdate, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    appt = db.get(Appointment, appointment_id)
    if not appt:
        raise HTTPException(404, "Appointment not found")
    contact = appt.contact
    warning = None
    try:
        if body.start_at and as_utc(body.start_at) != as_utc(appt.start_at):
            booking.reschedule_meeting(db, appt, body.start_at, actor="user", actor_user_id=user.id, skip_availability_check=True)
            if body.notify_client:
                warning = _notify(db, contact, f"Your TechBuilder meeting has been moved to {fmt_ist(appt.start_at)} (IST).")
        if body.status and body.status != appt.status:
            if body.status == AppointmentStatus.cancelled:
                booking.cancel_meeting(db, appt, None, actor="user", actor_user_id=user.id)
                if body.notify_client:
                    warning = _notify(db, contact, f"Your TechBuilder meeting on {fmt_ist(appt.start_at)} has been cancelled. Reply here anytime to pick a new time.")
            else:
                old = appt.status
                appt.status = body.status
                if body.status == AppointmentStatus.completed and contact.lead and contact.lead.stage == LeadStage.meeting_booked:
                    contact.lead.stage = LeadStage.meeting_done
                log_activity(db, contact.id, "meeting_status", f"{user.name} marked meeting {old.value} → {body.status.value}", actor="user", actor_user_id=user.id)
    except booking.BookingError as exc:
        raise HTTPException(409, str(exc)) from exc
    if body.meet_link is not None:
        appt.meet_link = body.meet_link.strip() or None
    if body.notes is not None:
        appt.notes = body.notes
    db.commit()
    return {"appointment": appointment_out(appt), "warning": warning}


@router.get("/calendar", response_model=list[AppointmentOut])
def calendar_range(start: datetime, days: int = Query(7, ge=1, le=42), _: User = Depends(get_current_user), db: Session = Depends(get_db)):
    start = as_utc(start)
    appts = (
        db.query(Appointment).options(joinedload(Appointment.contact)).join(Contact)
        .filter(Contact.is_test.is_(False), Appointment.start_at >= start, Appointment.start_at < start + timedelta(days=days))
        .filter(Appointment.status.in_([*ACTIVE_APPOINTMENT_STATUSES, AppointmentStatus.completed, AppointmentStatus.no_show]))
        .order_by(Appointment.start_at).all()
    )
    return [appointment_out(a) for a in appts]
