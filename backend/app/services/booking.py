"""Meeting availability and booking.

Slots come from the working hours in Settings, minus existing appointments (with a buffer),
minus busy time on Google Calendar (when connected).
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy.orm import Session

from app.models import ACTIVE_APPOINTMENT_STATUSES, Appointment, AppointmentStatus, Contact, Lead, LeadStage
from app.services import google_calendar
from app.services.activity import log_activity
from app.services.app_settings import WEEKDAYS, get_all_settings
from app.utils import as_utc, fmt_ist, now_utc

SLOT_STEP_MINUTES = 30
PARTS_OF_DAY = {"morning": (0, 12), "afternoon": (12, 16), "evening": (16, 24)}


class BookingError(Exception):
    """Raised with a message that is safe to show to the agent / CRM user."""


@dataclass
class Slot:
    start: datetime  # UTC
    end: datetime

    @property
    def id(self) -> str:
        return "slot:" + self.start.strftime("%Y-%m-%dT%H:%MZ")

    def label(self, tz: ZoneInfo) -> str:
        return fmt_ist(self.start, tz)


def parse_slot_id(value: str) -> datetime:
    raw = value.removeprefix("slot:").strip()
    try:
        dt = datetime.fromisoformat(raw.replace("Z", "+00:00"))
    except ValueError as exc:
        raise BookingError(f"'{value}' is not a valid slot time") from exc
    return as_utc(dt)


def _busy_intervals(db: Session, start: datetime, end: datetime, buffer: timedelta, exclude_id: str | None) -> list[tuple[datetime, datetime]]:
    query = db.query(Appointment).filter(
        Appointment.status.in_(ACTIVE_APPOINTMENT_STATUSES),
        Appointment.end_at > start - buffer,
        Appointment.start_at < end + buffer,
    )
    if exclude_id:
        query = query.filter(Appointment.id != exclude_id)
    intervals = [(as_utc(a.start_at) - buffer, as_utc(a.end_at) + buffer) for a in query.all()]
    intervals += google_calendar.busy_intervals(start, end)
    return intervals


def _count_per_day(db: Session, tz: ZoneInfo, start: datetime, end: datetime, exclude_id: str | None) -> dict[date, int]:
    counts: dict[date, int] = {}
    query = db.query(Appointment).filter(
        Appointment.status.in_(ACTIVE_APPOINTMENT_STATUSES), Appointment.start_at >= start, Appointment.start_at < end
    )
    for appt in query.all():
        if appt.id == exclude_id:
            continue
        day = as_utc(appt.start_at).astimezone(tz).date()
        counts[day] = counts.get(day, 0) + 1
    return counts


def all_open_slots(db: Session, *, exclude_appointment_id: str | None = None, now: datetime | None = None) -> list[Slot]:
    cfg = get_all_settings(db)
    tz = ZoneInfo(cfg["timezone"])
    now = as_utc(now) or now_utc()
    duration = timedelta(minutes=int(cfg["meeting_duration_minutes"]))
    buffer = timedelta(minutes=int(cfg["meeting_buffer_minutes"]))
    earliest = now + timedelta(hours=float(cfg["min_notice_hours"]))
    horizon = now + timedelta(days=int(cfg["booking_window_days"]))

    busy = _busy_intervals(db, now, horizon, buffer, exclude_appointment_id)
    per_day = _count_per_day(db, tz, now, horizon, exclude_appointment_id)
    max_per_day = int(cfg["max_meetings_per_day"])

    slots: list[Slot] = []
    day = now.astimezone(tz).date()
    last_day = horizon.astimezone(tz).date()
    while day <= last_day:
        windows = cfg["working_hours"].get(WEEKDAYS[day.weekday()], [])
        if per_day.get(day, 0) < max_per_day:
            for open_s, close_s in windows:
                start_local = datetime.combine(day, time.fromisoformat(open_s), tz)
                close_local = datetime.combine(day, time.fromisoformat(close_s), tz)
                cursor = start_local
                while cursor + duration <= close_local:
                    s_utc = cursor.astimezone(now.tzinfo)
                    e_utc = s_utc + duration
                    if s_utc >= earliest and e_utc <= horizon and not any(s_utc < b_end and e_utc > b_start for b_start, b_end in busy):
                        slots.append(Slot(s_utc, e_utc))
                    cursor += timedelta(minutes=SLOT_STEP_MINUTES)
        day += timedelta(days=1)
    return slots


def suggest_slots(
    db: Session,
    *,
    count: int | None = None,
    preferred_date: date | None = None,
    part_of_day: str | None = None,
    exclude_appointment_id: str | None = None,
) -> list[Slot]:
    """Pick a small, varied set of slots the way a human assistant would offer them."""
    cfg = get_all_settings(db)
    tz = ZoneInfo(cfg["timezone"])
    count = max(1, min(count or int(cfg["slots_to_offer"]), 10))
    slots = all_open_slots(db, exclude_appointment_id=exclude_appointment_id)

    if part_of_day in PARTS_OF_DAY:
        lo, hi = PARTS_OF_DAY[part_of_day]
        slots = [s for s in slots if lo <= s.start.astimezone(tz).hour < hi]

    if preferred_date:
        same_day = [s for s in slots if s.start.astimezone(tz).date() == preferred_date]
        if same_day:
            step = max(1, len(same_day) // count)
            return same_day[::step][:count]
        slots = [s for s in slots if s.start.astimezone(tz).date() >= preferred_date]

    # Spread across days, alternating earlier / later times, like "Tue 11 AM, Wed 4 PM, Thu 12 PM".
    by_day: dict[date, list[Slot]] = {}
    for s in slots:
        by_day.setdefault(s.start.astimezone(tz).date(), []).append(s)
    picks: list[Slot] = []
    for i, day in enumerate(sorted(by_day)):
        day_slots = by_day[day]
        position = [0.25, 0.75, 0.5][i % 3]
        picks.append(day_slots[min(int(len(day_slots) * position), len(day_slots) - 1)])
        if len(picks) >= count:
            break
    if len(picks) < count:  # few days available: fill from the remaining slots
        for s in slots:
            if s not in picks:
                picks.append(s)
            if len(picks) >= count:
                break
    return sorted(picks, key=lambda s: s.start)


def _ensure_free(db: Session, start: datetime, exclude_appointment_id: str | None = None) -> Slot:
    start = as_utc(start)
    for slot in all_open_slots(db, exclude_appointment_id=exclude_appointment_id):
        if slot.start == start:
            return slot
    raise BookingError("That time is no longer available. Offer fresh slots.")


def upcoming_appointment(db: Session, contact_id: str) -> Appointment | None:
    return (
        db.query(Appointment)
        .filter(
            Appointment.contact_id == contact_id,
            Appointment.status.in_(ACTIVE_APPOINTMENT_STATUSES),
            Appointment.end_at > now_utc(),
        )
        .order_by(Appointment.start_at)
        .first()
    )


def book_meeting(
    db: Session,
    contact: Contact,
    start: datetime,
    *,
    booked_by: str = "bot",
    actor_user_id: str | None = None,
    meet_link: str | None = None,
    notes: str | None = None,
    skip_availability_check: bool = False,
) -> Appointment:
    cfg = get_all_settings(db)
    if existing := upcoming_appointment(db, contact.id):
        raise BookingError(f"This client already has a meeting on {fmt_ist(existing.start_at)}. Reschedule it instead.")

    if skip_availability_check:
        start = as_utc(start)
        slot = Slot(start, start + timedelta(minutes=int(cfg["meeting_duration_minutes"])))
    else:
        slot = _ensure_free(db, start)

    appt = Appointment(
        contact_id=contact.id, start_at=slot.start, end_at=slot.end, status=AppointmentStatus.scheduled,
        attendee_email=contact.email, booked_by=booked_by, notes=notes,
    )
    db.add(appt)
    db.flush()

    lead = contact.lead
    services = ", ".join(lead.services) if lead and lead.services else "General discussion"
    description = (
        f"{cfg['meeting_name']} with {contact.display_name} (+{contact.wa_phone})\n"
        f"Business: {contact.business_type or '-'} | Company: {contact.company or '-'}\n"
        f"Interested in: {services}\n"
        f"Requirement: {(lead.requirement_summary if lead else None) or '-'}\n"
        f"Goal: {(lead.main_goal if lead else None) or '-'}"
    )
    event = google_calendar.create_event(
        summary=f"{cfg['company_name']} × {contact.company or contact.display_name} — {cfg['meeting_name']}",
        description=description, start=slot.start, end=slot.end, attendee_email=contact.email, request_id=appt.id,
    )
    if event:
        appt.calendar_event_id = event.event_id
        appt.meet_link = event.meet_link
    if not appt.meet_link:
        appt.meet_link = meet_link or cfg["meeting_link"] or None

    if lead and lead.stage in (LeadStage.new, LeadStage.engaged, LeadStage.qualified, LeadStage.nurture):
        lead.stage = LeadStage.meeting_booked

    log_activity(
        db, contact.id, "meeting_booked", f"Meeting booked for {fmt_ist(slot.start)} IST",
        actor="bot" if booked_by == "bot" else "user", actor_user_id=actor_user_id,
        data={"appointment_id": appt.id, "start_at": slot.start.isoformat()},
    )
    return appt


def reschedule_meeting(db: Session, appt: Appointment, new_start: datetime, *, actor: str = "bot", actor_user_id: str | None = None, skip_availability_check: bool = False) -> Appointment:
    if appt.status not in ACTIVE_APPOINTMENT_STATUSES:
        raise BookingError("Only upcoming meetings can be rescheduled.")
    old = as_utc(appt.start_at)
    if skip_availability_check:
        duration = as_utc(appt.end_at) - old
        slot = Slot(as_utc(new_start), as_utc(new_start) + duration)
    else:
        slot = _ensure_free(db, new_start, exclude_appointment_id=appt.id)
    appt.start_at, appt.end_at = slot.start, slot.end
    appt.status = AppointmentStatus.rescheduled
    appt.reminder_24h_sent_at = None
    appt.reminder_1h_sent_at = None
    if appt.calendar_event_id:
        google_calendar.move_event(appt.calendar_event_id, slot.start, slot.end)
    log_activity(
        db, appt.contact_id, "meeting_rescheduled", f"Meeting moved from {fmt_ist(old)} to {fmt_ist(slot.start)} IST",
        actor=actor, actor_user_id=actor_user_id, data={"appointment_id": appt.id},
    )
    return appt


def cancel_meeting(db: Session, appt: Appointment, reason: str | None, *, actor: str = "bot", actor_user_id: str | None = None) -> Appointment:
    if appt.status not in ACTIVE_APPOINTMENT_STATUSES:
        raise BookingError("This meeting is not active.")
    appt.status = AppointmentStatus.cancelled
    if appt.calendar_event_id:
        google_calendar.cancel_event(appt.calendar_event_id)
    lead = db.query(Lead).filter(Lead.contact_id == appt.contact_id).one_or_none()
    if lead and lead.stage == LeadStage.meeting_booked:
        lead.stage = LeadStage.qualified
    log_activity(
        db, appt.contact_id, "meeting_cancelled", f"Meeting on {fmt_ist(appt.start_at)} cancelled" + (f": {reason}" if reason else ""),
        actor=actor, actor_user_id=actor_user_id, data={"appointment_id": appt.id},
    )
    return appt
