"""Optional Google Calendar integration.

When GOOGLE_CLIENT_ID / GOOGLE_CLIENT_SECRET / GOOGLE_REFRESH_TOKEN are set:
- free/busy on the team calendar is respected when offering slots
- each booking creates a calendar event with a Google Meet link and emails the client an invite

Everything here is best-effort: if Google fails, booking still succeeds and the error is logged.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import datetime

from app.config import get_settings
from app.utils import as_utc

log = logging.getLogger(__name__)
SCOPES = ["https://www.googleapis.com/auth/calendar"]


@dataclass
class CalendarEvent:
    event_id: str
    meet_link: str | None


def _service():
    from google.oauth2.credentials import Credentials
    from googleapiclient.discovery import build

    s = get_settings()
    creds = Credentials(
        token=None,
        refresh_token=s.google_refresh_token,
        client_id=s.google_client_id,
        client_secret=s.google_client_secret,
        token_uri="https://oauth2.googleapis.com/token",
        scopes=SCOPES,
    )
    return build("calendar", "v3", credentials=creds, cache_discovery=False)


def enabled() -> bool:
    return get_settings().google_calendar_configured


def busy_intervals(start: datetime, end: datetime) -> list[tuple[datetime, datetime]]:
    if not enabled():
        return []
    try:
        cal_id = get_settings().google_calendar_id
        result = _service().freebusy().query(body={
            "timeMin": as_utc(start).isoformat(), "timeMax": as_utc(end).isoformat(), "items": [{"id": cal_id}],
        }).execute()
        busy = result.get("calendars", {}).get(cal_id, {}).get("busy", [])
        return [(datetime.fromisoformat(b["start"].replace("Z", "+00:00")), datetime.fromisoformat(b["end"].replace("Z", "+00:00"))) for b in busy]
    except Exception as exc:  # noqa: BLE001 - never block booking on calendar issues
        log.warning("Google free/busy failed: %s", exc)
        return []


def create_event(summary: str, description: str, start: datetime, end: datetime, attendee_email: str | None, request_id: str) -> CalendarEvent | None:
    if not enabled():
        return None
    body: dict = {
        "summary": summary,
        "description": description,
        "start": {"dateTime": as_utc(start).isoformat()},
        "end": {"dateTime": as_utc(end).isoformat()},
        "conferenceData": {"createRequest": {"requestId": request_id, "conferenceSolutionKey": {"type": "hangoutsMeet"}}},
        "reminders": {"useDefault": True},
    }
    if attendee_email:
        body["attendees"] = [{"email": attendee_email}]
    try:
        event = _service().events().insert(
            calendarId=get_settings().google_calendar_id, body=body, conferenceDataVersion=1,
            sendUpdates="all" if attendee_email else "none",
        ).execute()
        return CalendarEvent(event_id=event["id"], meet_link=event.get("hangoutLink"))
    except Exception as exc:  # noqa: BLE001
        log.warning("Google event create failed: %s", exc)
        return None


def move_event(event_id: str, start: datetime, end: datetime) -> None:
    if not enabled() or not event_id:
        return
    try:
        _service().events().patch(
            calendarId=get_settings().google_calendar_id, eventId=event_id, sendUpdates="all",
            body={"start": {"dateTime": as_utc(start).isoformat()}, "end": {"dateTime": as_utc(end).isoformat()}},
        ).execute()
    except Exception as exc:  # noqa: BLE001
        log.warning("Google event move failed: %s", exc)


def cancel_event(event_id: str) -> None:
    if not enabled() or not event_id:
        return
    try:
        _service().events().delete(calendarId=get_settings().google_calendar_id, eventId=event_id, sendUpdates="all").execute()
    except Exception as exc:  # noqa: BLE001
        log.warning("Google event cancel failed: %s", exc)
