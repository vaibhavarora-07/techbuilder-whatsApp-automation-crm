"""Background jobs: meeting reminders via approved WhatsApp templates.

Template body variables expected (create these in WhatsApp Manager, category UTILITY):
  {{1}} client first name   {{2}} meeting time, e.g. "Wed 26 Nov, 11:00 AM"   {{3}} meeting link
"""

from __future__ import annotations

import logging
from datetime import timedelta
from zoneinfo import ZoneInfo

from apscheduler.schedulers.background import BackgroundScheduler

from app.config import get_settings
from app.db import session_scope
from app.models import ACTIVE_APPOINTMENT_STATUSES, Appointment, MessageSender
from app.services.activity import log_activity
from app.services.app_settings import get_all_settings
from app.services.messaging import send_outbound
from app.utils import as_utc, fmt_ist, now_utc

log = logging.getLogger(__name__)
_scheduler: BackgroundScheduler | None = None


def _send_reminder(db, appt: Appointment, template: str, label: str, tz: ZoneInfo) -> bool:
    contact = appt.contact
    first_name = (contact.name or contact.profile_name or "there").split()[0]
    when = fmt_ist(appt.start_at, tz)
    link = appt.meet_link or "The link will be shared shortly"
    msg = send_outbound(
        db, contact, sender=MessageSender.system,
        body=f"Reminder ({label}): your meeting is on {when}. {link}",
        msg_type="template",
        payload={"template_name": template, "language": get_settings().template_language, "body_params": [first_name, when, link]},
    )
    log_activity(db, contact.id, "reminder_sent", f"{label} reminder sent ({msg.status.value})", actor="system")
    return msg.status.value != "failed"


def send_due_reminders() -> None:
    s = get_settings()
    if not (s.template_reminder_24h or s.template_reminder_1h):
        return
    now = now_utc()
    with session_scope() as db:
        tz = ZoneInfo(get_all_settings(db)["timezone"])
        upcoming = (
            db.query(Appointment)
            .filter(Appointment.status.in_(ACTIVE_APPOINTMENT_STATUSES), Appointment.start_at > now, Appointment.start_at <= now + timedelta(hours=24))
            .all()
        )
        for appt in upcoming:
            start = as_utc(appt.start_at)
            until = start - now
            try:
                if s.template_reminder_1h and until <= timedelta(hours=1) and not appt.reminder_1h_sent_at:
                    if _send_reminder(db, appt, s.template_reminder_1h, "1 hour", tz):
                        appt.reminder_1h_sent_at = now
                        appt.reminder_24h_sent_at = appt.reminder_24h_sent_at or now
                elif s.template_reminder_24h and timedelta(hours=2) < until <= timedelta(hours=24) and not appt.reminder_24h_sent_at:
                    if _send_reminder(db, appt, s.template_reminder_24h, "24 hour", tz):
                        appt.reminder_24h_sent_at = now
                db.commit()
            except Exception:  # noqa: BLE001
                db.rollback()
                log.exception("Reminder failed for appointment %s", appt.id)


def start_scheduler() -> None:
    global _scheduler
    if _scheduler or not get_settings().enable_scheduler:
        return
    _scheduler = BackgroundScheduler(timezone="UTC")
    _scheduler.add_job(send_due_reminders, "interval", minutes=5, id="reminders", max_instances=1, coalesce=True)
    _scheduler.start()
    log.info("Scheduler started")


def stop_scheduler() -> None:
    global _scheduler
    if _scheduler:
        _scheduler.shutdown(wait=False)
        _scheduler = None
