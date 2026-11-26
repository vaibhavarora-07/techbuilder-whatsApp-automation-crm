"""Business settings and the agent's knowledge base."""

from __future__ import annotations

import re

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db import get_db
from app.deps import get_current_user, require_admin
from app.models import AppSetting, User
from app.schemas import KnowledgeBaseIn, KnowledgeBaseOut, SettingsOut, SettingsUpdate
from app.services.app_settings import (
    DEFAULTS,
    WEEKDAYS,
    default_knowledge_base,
    get_all_settings,
    get_setting,
    set_setting,
)

router = APIRouter(prefix="/api/settings", tags=["settings"])

HHMM = re.compile(r"^([01]\d|2[0-3]):[0-5]\d$")


def _validate(key: str, value):
    expected = type(DEFAULTS[key])
    if expected is bool and not isinstance(value, bool):
        raise HTTPException(400, f"{key} must be true/false")
    if expected is int:
        if not isinstance(value, int) or isinstance(value, bool) or value < 0 or value > 10_000:
            raise HTTPException(400, f"{key} must be a whole number")
    if expected is str and not isinstance(value, str):
        raise HTTPException(400, f"{key} must be text")
    if key == "meeting_duration_minutes" and not 10 <= value <= 240:
        raise HTTPException(400, "Meeting length must be between 10 and 240 minutes")
    if key == "slots_to_offer" and not 1 <= value <= 6:
        raise HTTPException(400, "Offer between 1 and 6 slots")
    if key == "timezone":
        from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
        try:
            ZoneInfo(value)
        except (ZoneInfoNotFoundError, ValueError):
            raise HTTPException(400, "Unknown timezone") from None
    if key == "working_hours":
        if not isinstance(value, dict) or set(value) - set(WEEKDAYS):
            raise HTTPException(400, "working_hours must map mon..sun to time ranges")
        for day in WEEKDAYS:
            for rng in value.get(day, []):
                if not (isinstance(rng, list) and len(rng) == 2 and all(isinstance(t, str) and HHMM.match(t) for t in rng) and rng[0] < rng[1]):
                    raise HTTPException(400, f"Invalid hours for {day}: use HH:MM–HH:MM with start before end")
        value = {d: value.get(d, []) for d in WEEKDAYS}
    return value


@router.get("", response_model=SettingsOut)
def read_settings(_: User = Depends(get_current_user), db: Session = Depends(get_db)):
    s = get_settings()
    return SettingsOut(
        values=get_all_settings(db),
        integrations={
            "whatsapp": s.whatsapp_configured,
            "whatsapp_signature": bool(s.whatsapp_app_secret),
            "anthropic": s.ai_configured,
            "ai": s.ai_configured,
            "google_calendar": s.google_calendar_configured,
            "email_alerts": bool(s.smtp_host and s.alert_email_list),
            "reminder_templates": bool(s.template_reminder_24h or s.template_reminder_1h),
        },
    )


@router.put("", response_model=SettingsOut)
def update_settings(body: SettingsUpdate, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    for key, value in body.values.items():
        if key not in DEFAULTS:
            raise HTTPException(400, f"Unknown setting: {key}")
        set_setting(db, key, _validate(key, value), admin.id)
    db.commit()
    return read_settings(admin, db)


@router.get("/knowledge-base", response_model=KnowledgeBaseOut)
def read_kb(_: User = Depends(get_current_user), db: Session = Depends(get_db)):
    row = db.get(AppSetting, "knowledge_base")
    return KnowledgeBaseOut(content=get_setting(db, "knowledge_base"), updated_at=row.updated_at if row else None)


@router.put("/knowledge-base", response_model=KnowledgeBaseOut)
def update_kb(body: KnowledgeBaseIn, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    set_setting(db, "knowledge_base", body.content, admin.id)
    db.commit()
    return read_kb(admin, db)


@router.post("/knowledge-base/reset", response_model=KnowledgeBaseOut)
def reset_kb(admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    """Restore the knowledge base from knowledge/techbuilder_knowledge_base.md."""
    set_setting(db, "knowledge_base", default_knowledge_base(), admin.id)
    db.commit()
    return read_kb(admin, db)
