from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import pytest

from app.models import Appointment, AppointmentStatus
from app.services import booking
from app.services.app_settings import set_setting
from app.services.messaging import get_or_create_contact

IST = ZoneInfo("Asia/Kolkata")


def _contact(db, phone="919000000001", **fields):
    c = get_or_create_contact(db, phone, "Test")
    for k, v in fields.items():
        setattr(c, k, v)
    db.commit()
    return c


def test_slots_are_inside_working_hours_and_respect_notice(db):
    slots = booking.all_open_slots(db)
    assert slots
    now = datetime.now(timezone.utc)
    for s in slots:
        local = s.start.astimezone(IST)
        assert local.weekday() != 6  # Sunday closed by default
        assert s.start >= now + timedelta(hours=3) - timedelta(seconds=1)
        assert 10 <= local.hour < 19
        assert (s.end - s.start) == timedelta(minutes=30)


def test_suggest_slots_spread_across_days(db):
    slots = booking.suggest_slots(db, count=3)
    assert len(slots) == 3
    days = {s.start.astimezone(IST).date() for s in slots}
    assert len(days) == 3


def test_booking_blocks_slot_and_buffer(db):
    c1 = _contact(db, "919000000001", name="A", email="a@x.in")
    c2 = _contact(db, "919000000002", name="B", email="b@x.in")
    slot = booking.all_open_slots(db)[4]
    booking.book_meeting(db, c1, slot.start)
    db.commit()

    remaining = {s.start for s in booking.all_open_slots(db)}
    assert slot.start not in remaining
    assert slot.start + timedelta(minutes=30) not in remaining  # 15 min buffer blocks the next half-hour start
    with pytest.raises(booking.BookingError):
        booking.book_meeting(db, c2, slot.start)


def test_one_active_meeting_per_contact(db):
    c = _contact(db, name="A", email="a@x.in")
    slots = booking.all_open_slots(db)
    booking.book_meeting(db, c, slots[0].start)
    db.commit()
    with pytest.raises(booking.BookingError):
        booking.book_meeting(db, c, slots[10].start)


def test_reschedule_and_cancel(db):
    c = _contact(db, name="A", email="a@x.in")
    slots = booking.all_open_slots(db)
    appt = booking.book_meeting(db, c, slots[0].start)
    db.commit()
    booking.reschedule_meeting(db, appt, slots[12].start)
    db.commit()
    assert appt.status == AppointmentStatus.rescheduled
    booking.cancel_meeting(db, appt, "client busy")
    db.commit()
    assert db.get(Appointment, appt.id).status == AppointmentStatus.cancelled
    assert booking.upcoming_appointment(db, c.id) is None


def test_closed_days_have_no_slots(db):
    set_setting(db, "working_hours", {d: [] for d in ["mon", "tue", "wed", "thu", "fri", "sat", "sun"]})
    db.commit()
    assert booking.all_open_slots(db) == []


def test_max_meetings_per_day(db):
    set_setting(db, "max_meetings_per_day", 1)
    db.commit()
    c = _contact(db, name="A", email="a@x.in")
    first = booking.all_open_slots(db)[0]
    booking.book_meeting(db, c, first.start)
    db.commit()
    day = first.start.astimezone(IST).date()
    assert all(s.start.astimezone(IST).date() != day for s in booking.all_open_slots(db))
