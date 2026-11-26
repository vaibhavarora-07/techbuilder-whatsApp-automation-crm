"""Small shared helpers."""

from __future__ import annotations

import re
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

IST = ZoneInfo("Asia/Kolkata")


def as_utc(dt: datetime | None) -> datetime | None:
    """Normalise a datetime to aware UTC (SQLite returns naive values)."""
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def now_utc() -> datetime:
    return datetime.now(timezone.utc)


def normalize_phone(raw: str) -> str:
    """Keep digits only. WhatsApp sends numbers as E.164 without '+', e.g. 919366046155."""
    digits = re.sub(r"\D", "", raw or "")
    if len(digits) == 10:  # bare Indian mobile number
        digits = "91" + digits
    return digits


def fmt_ist(dt: datetime, tz: ZoneInfo = IST) -> str:
    """Human format used in WhatsApp messages: 'Wed 26 Nov, 11:00 AM'."""
    local = as_utc(dt).astimezone(tz)
    return local.strftime("%a %d %b, %I:%M %p").replace(" 0", " ")


def truncate(text: str, limit: int) -> str:
    text = (text or "").strip()
    return text if len(text) <= limit else text[: limit - 1].rstrip() + "…"
