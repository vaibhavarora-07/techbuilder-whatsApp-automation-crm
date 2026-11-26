"""Business settings stored in the database and editable from the CRM.

Defaults live here; the database only stores values that were changed.
"""

from __future__ import annotations

from copy import deepcopy
from pathlib import Path
from typing import Any

from sqlalchemy.orm import Session

from app.config import BASE_DIR
from app.models import AppSetting

KB_FILE = BASE_DIR / "knowledge" / "techbuilder_knowledge_base.md"

WEEKDAYS = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"]

DEFAULTS: dict[str, Any] = {
    "bot_enabled": True,
    "agent_name": "Riya",
    "company_name": "TechBuilder",
    "timezone": "Asia/Kolkata",
    "meeting_name": "Discovery and Showcase Meeting",
    "meeting_duration_minutes": 30,
    "meeting_buffer_minutes": 15,
    "min_notice_hours": 3,
    "booking_window_days": 14,
    "max_meetings_per_day": 6,
    "slots_to_offer": 3,
    "meeting_link": "",  # static Google Meet / Zoom room used when Google Calendar is not connected
    # Working hours per weekday as [["HH:MM", "HH:MM"], ...]; an empty list means closed.
    "working_hours": {
        "mon": [["10:00", "19:00"]],
        "tue": [["10:00", "19:00"]],
        "wed": [["10:00", "19:00"]],
        "thu": [["10:00", "19:00"]],
        "fri": [["10:00", "19:00"]],
        "sat": [["10:00", "16:00"]],
        "sun": [],
    },
    "extra_instructions": "",  # additional persona / tone instructions for the agent
}

EDITABLE_KEYS = set(DEFAULTS) | {"knowledge_base"}


def default_knowledge_base() -> str:
    path = Path(KB_FILE)
    return path.read_text(encoding="utf-8") if path.exists() else ""


def get_setting(db: Session, key: str) -> Any:
    row = db.get(AppSetting, key)
    if row is not None:
        return row.value
    if key == "knowledge_base":
        return default_knowledge_base()
    return deepcopy(DEFAULTS.get(key))


def get_all_settings(db: Session) -> dict[str, Any]:
    values = deepcopy(DEFAULTS)
    for row in db.query(AppSetting).all():
        if row.key in DEFAULTS:
            values[row.key] = row.value
    return values


def set_setting(db: Session, key: str, value: Any, user_id: str | None = None) -> None:
    if key not in EDITABLE_KEYS:
        raise KeyError(key)
    row = db.get(AppSetting, key)
    if row is None:
        db.add(AppSetting(key=key, value=value, updated_by=user_id))
    else:
        row.value = value
        row.updated_by = user_id
