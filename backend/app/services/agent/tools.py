"""Tools the agent can call. Each tool returns a short JSON-able result for the model."""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass, field
from datetime import date
from typing import Any
from zoneinfo import ZoneInfo

from email_validator import EmailNotValidError, validate_email
from sqlalchemy.orm import Session

from app.models import Contact, LeadStage
from app.services import booking
from app.services.activity import log_activity
from app.services.app_settings import get_all_settings
from app.services.notifier import alert_team
from app.utils import as_utc, fmt_ist

log = logging.getLogger(__name__)

FREE_EMAIL_DOMAINS = {"gmail.com", "yahoo.com", "yahoo.co.in", "hotmail.com", "outlook.com", "icloud.com", "rediffmail.com", "live.com", "proton.me", "protonmail.com"}

TOOL_DEFINITIONS: list[dict[str, Any]] = [
    {
        "name": "update_lead_profile",
        "description": "Save details the client has shared into the CRM. Call it as soon as you learn anything new. Only include fields you actually learned.",
        "input_schema": {
            "type": "object",
            "properties": {
                "name": {"type": "string", "description": "Client's name as they gave it"},
                "email": {"type": "string"},
                "company": {"type": "string"},
                "website": {"type": "string", "description": "Website or Instagram handle"},
                "business_type": {"type": "string", "description": "Industry / type of business, e.g. 'gym', 'D2C jewelry brand'"},
                "city": {"type": "string"},
                "language": {"type": "string", "description": "English, Hindi or Hinglish"},
                "source": {"type": "string", "description": "How they heard about us"},
                "services": {"type": "array", "items": {"type": "string"}, "description": "Matching TechBuilder service names from the knowledge base"},
                "requirement_summary": {"type": "string", "description": "1–3 sentence summary of what they need, in your words"},
                "main_goal": {"type": "string"},
                "budget_context": {"type": "string", "description": "Anything they said about budget comfort. Never a price you suggested."},
                "timeline": {"type": "string"},
                "existing_tools": {"type": "string"},
            },
        },
    },
    {
        "name": "find_meeting_slots",
        "description": "Find open slots for the meeting. The options are automatically sent to the client as tappable buttons after your message.",
        "input_schema": {
            "type": "object",
            "properties": {
                "preferred_date": {"type": "string", "description": "YYYY-MM-DD if the client asked for a specific day"},
                "part_of_day": {"type": "string", "enum": ["morning", "afternoon", "evening"]},
                "count": {"type": "integer", "minimum": 1, "maximum": 6},
            },
        },
    },
    {
        "name": "book_meeting",
        "description": "Book the meeting for a slot the client chose. Requires the client's name and email to be saved first.",
        "input_schema": {
            "type": "object",
            "properties": {"slot_id": {"type": "string", "description": "The slot_id of the chosen option, e.g. slot:2026-11-26T05:30Z"}},
            "required": ["slot_id"],
        },
    },
    {
        "name": "get_my_meeting",
        "description": "Get the client's upcoming meeting, if any.",
        "input_schema": {"type": "object", "properties": {}},
    },
    {
        "name": "reschedule_meeting",
        "description": "Move the client's upcoming meeting to a new slot they chose (offer slots with find_meeting_slots first).",
        "input_schema": {"type": "object", "properties": {"slot_id": {"type": "string"}}, "required": ["slot_id"]},
    },
    {
        "name": "cancel_meeting",
        "description": "Cancel the client's upcoming meeting when they clearly ask to cancel.",
        "input_schema": {"type": "object", "properties": {"reason": {"type": "string"}}},
    },
    {
        "name": "handoff_to_team",
        "description": "Alert the team to reply personally (pricing escalation, uncovered question, complaint, asks for a person, partnerships/jobs). The CRM marks the chat 'Waiting for team'.",
        "input_schema": {
            "type": "object",
            "properties": {
                "reason": {"type": "string", "description": "Short reason, e.g. 'Wants a ballpark quote before the call'"},
                "summary": {"type": "string", "description": "2–3 sentence summary of the client and what they need from the team"},
            },
            "required": ["reason", "summary"],
        },
    },
]


@dataclass
class ToolContext:
    db: Session
    contact: Contact
    pending_slot_picker: list[booking.Slot] = field(default_factory=list)
    events: list[str] = field(default_factory=list)  # for logs / playground debug panel


def _clean(value: Any, limit: int = 500) -> str | None:
    if value is None:
        return None
    text = re.sub(r"\s+", " ", str(value)).strip()
    return text[:limit] or None


def compute_score(contact: Contact) -> int:
    lead = contact.lead
    if lead is None:
        return 0
    score = 0
    if lead.services or lead.requirement_summary:
        score += 2
    if lead.main_goal:
        score += 1
    if lead.budget_context:
        score += 2
    if lead.timeline:
        score += 1
    if contact.company or contact.website:
        score += 1
    if contact.email:
        score += 1
        if contact.email.split("@")[-1].lower() not in FREE_EMAIL_DOMAINS:
            score += 1
    if contact.name and contact.business_type:
        score += 1
    return min(score, 10)


def _advance_stage(contact: Contact) -> None:
    lead = contact.lead
    if lead is None:
        return
    has_need = bool(lead.services or lead.requirement_summary)
    if lead.stage == LeadStage.new and (has_need or contact.business_type or contact.name):
        lead.stage = LeadStage.engaged
    if lead.stage == LeadStage.engaged and has_need and contact.name and contact.business_type and lead.main_goal:
        lead.stage = LeadStage.qualified


def tool_update_lead_profile(ctx: ToolContext, args: dict) -> dict:
    c, lead = ctx.contact, ctx.contact.lead
    changed: list[str] = []

    if email := _clean(args.get("email"), 255):
        try:
            email = validate_email(email, check_deliverability=False).normalized
        except EmailNotValidError:
            return {"ok": False, "error": f"'{email}' doesn't look like a valid email. Ask the client to double-check it."}
        if c.email != email:
            c.email = email
            changed.append("email")

    for field_name, limit in (("name", 120), ("company", 160), ("website", 255), ("business_type", 160), ("city", 120), ("language", 32), ("source", 120)):
        value = _clean(args.get(field_name), limit)
        if value and getattr(c, field_name) != value:
            setattr(c, field_name, value)
            changed.append(field_name)

    if lead is not None:
        if services := args.get("services"):
            merged = list(dict.fromkeys([*(lead.services or []), *[_clean(s, 120) for s in services if _clean(s, 120)]]))
            if merged != (lead.services or []):
                lead.services = merged
                changed.append("services")
        for field_name, limit in (("requirement_summary", 2000), ("main_goal", 1000), ("budget_context", 1000), ("timeline", 255), ("existing_tools", 255)):
            value = _clean(args.get(field_name), limit)
            if value and getattr(lead, field_name) != value:
                setattr(lead, field_name, value)
                changed.append(field_name)

    old_stage = lead.stage if lead else None
    _advance_stage(c)
    if lead is not None:
        lead.score = compute_score(c)
        if lead.stage != old_stage:
            log_activity(ctx.db, c.id, "stage_changed", f"Stage: {old_stage.value} → {lead.stage.value}", actor="bot")
    if changed:
        log_activity(ctx.db, c.id, "profile_updated", "Agent saved: " + ", ".join(changed), actor="bot", data={k: args.get(k) for k in changed})
    ctx.events.append(f"update_lead_profile({', '.join(changed) or 'no changes'})")
    return {"ok": True, "saved": changed}


def tool_find_meeting_slots(ctx: ToolContext, args: dict) -> dict:
    preferred: date | None = None
    if raw := args.get("preferred_date"):
        try:
            preferred = date.fromisoformat(str(raw))
        except ValueError:
            preferred = None
    slots = booking.suggest_slots(ctx.db, count=args.get("count"), preferred_date=preferred, part_of_day=args.get("part_of_day"))
    tz = ZoneInfo(get_all_settings(ctx.db)["timezone"])
    ctx.events.append(f"find_meeting_slots → {len(slots)} slots")
    if not slots:
        return {"ok": False, "error": "No open slots in the booking window. Apologise and offer to have the team reach out with a time (handoff_to_team)."}
    ctx.pending_slot_picker = slots
    return {
        "ok": True,
        "note": "These options will be sent as tappable buttons right after your message. Don't list them in your text.",
        "slots": [{"slot_id": s.id, "label": s.label(tz)} for s in slots],
    }


def _require_booking_details(c: Contact) -> str | None:
    missing = [n for n, v in (("name", c.name), ("email", c.email)) if not v]
    return f"Missing {', '.join(missing)}. Ask the client for it, save it with update_lead_profile, then book." if missing else None


def tool_book_meeting(ctx: ToolContext, args: dict) -> dict:
    if error := _require_booking_details(ctx.contact):
        return {"ok": False, "error": error}
    try:
        start = booking.parse_slot_id(str(args.get("slot_id", "")))
        appt = booking.book_meeting(ctx.db, ctx.contact, start)
    except booking.BookingError as exc:
        return {"ok": False, "error": str(exc)}
    ctx.contact.lead.score = compute_score(ctx.contact)
    tz = ZoneInfo(get_all_settings(ctx.db)["timezone"])
    ctx.events.append(f"book_meeting → {appt.id}")
    alert_team(
        f"New meeting booked: {ctx.contact.display_name} — {fmt_ist(appt.start_at, tz)}",
        f"Client: {ctx.contact.display_name} (+{ctx.contact.wa_phone})\nEmail: {ctx.contact.email}\n"
        f"Business: {ctx.contact.business_type}\nServices: {', '.join(ctx.contact.lead.services or [])}\n"
        f"Requirement: {ctx.contact.lead.requirement_summary}\nMeet link: {appt.meet_link or '(add one in the CRM)'}",
    )
    return {
        "ok": True,
        "when": fmt_ist(appt.start_at, tz),
        "duration_minutes": int((as_utc(appt.end_at) - as_utc(appt.start_at)).total_seconds() // 60),
        "invite_sent_to": ctx.contact.email if appt.calendar_event_id else None,
        "meet_link": appt.meet_link,
    }


def tool_get_my_meeting(ctx: ToolContext, args: dict) -> dict:
    appt = booking.upcoming_appointment(ctx.db, ctx.contact.id)
    if not appt:
        return {"ok": True, "meeting": None}
    tz = ZoneInfo(get_all_settings(ctx.db)["timezone"])
    return {"ok": True, "meeting": {"when": fmt_ist(appt.start_at, tz), "status": appt.status.value, "meet_link": appt.meet_link}}


def tool_reschedule_meeting(ctx: ToolContext, args: dict) -> dict:
    appt = booking.upcoming_appointment(ctx.db, ctx.contact.id)
    if not appt:
        return {"ok": False, "error": "No upcoming meeting to reschedule. Offer to book one."}
    try:
        booking.reschedule_meeting(ctx.db, appt, booking.parse_slot_id(str(args.get("slot_id", ""))))
    except booking.BookingError as exc:
        return {"ok": False, "error": str(exc)}
    tz = ZoneInfo(get_all_settings(ctx.db)["timezone"])
    ctx.events.append(f"reschedule_meeting → {appt.id}")
    return {"ok": True, "new_time": fmt_ist(appt.start_at, tz)}


def tool_cancel_meeting(ctx: ToolContext, args: dict) -> dict:
    appt = booking.upcoming_appointment(ctx.db, ctx.contact.id)
    if not appt:
        return {"ok": False, "error": "No upcoming meeting found."}
    booking.cancel_meeting(ctx.db, appt, _clean(args.get("reason")))
    ctx.events.append(f"cancel_meeting → {appt.id}")
    return {"ok": True, "cancelled": True}


def tool_handoff_to_team(ctx: ToolContext, args: dict) -> dict:
    conv = ctx.contact.conversation
    reason = _clean(args.get("reason"), 300) or "Needs a team member"
    summary = _clean(args.get("summary"), 2000) or ""
    conv.needs_attention = True
    conv.handoff_reason = reason
    log_activity(ctx.db, ctx.contact.id, "handoff", f"Waiting for team: {reason}", actor="bot", data={"summary": summary})
    alert_team(
        f"WhatsApp client needs you: {ctx.contact.display_name}",
        f"Reason: {reason}\n\n{summary}\n\nPhone: +{ctx.contact.wa_phone}\nOpen the CRM inbox to reply.",
    )
    ctx.events.append(f"handoff_to_team({reason})")
    return {"ok": True, "note": "Team alerted. Tell the client someone will reply here personally; keep helping meanwhile."}


HANDLERS = {
    "update_lead_profile": tool_update_lead_profile,
    "find_meeting_slots": tool_find_meeting_slots,
    "book_meeting": tool_book_meeting,
    "get_my_meeting": tool_get_my_meeting,
    "reschedule_meeting": tool_reschedule_meeting,
    "cancel_meeting": tool_cancel_meeting,
    "handoff_to_team": tool_handoff_to_team,
}


def run_tool(ctx: ToolContext, name: str, args: dict) -> dict:
    handler = HANDLERS.get(name)
    if handler is None:
        return {"ok": False, "error": f"Unknown tool {name}"}
    try:
        with ctx.db.begin_nested():  # a failing tool must not corrupt the rest of the turn
            return handler(ctx, args or {})
    except Exception:  # noqa: BLE001
        log.exception("Tool %s failed", name)
        return {"ok": False, "error": f"Internal error while running {name}. Continue without it; hand off if needed."}

