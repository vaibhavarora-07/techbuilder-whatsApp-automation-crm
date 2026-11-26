"""Team alerts by email (optional). The CRM itself always shows alerts in the inbox."""

from __future__ import annotations

import logging
import smtplib
import threading
from email.message import EmailMessage

from app.config import get_settings

log = logging.getLogger(__name__)


def _send(subject: str, body: str) -> None:
    s = get_settings()
    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = s.smtp_from or s.smtp_user
    msg["To"] = ", ".join(s.alert_email_list)
    msg.set_content(body)
    try:
        with smtplib.SMTP(s.smtp_host, s.smtp_port, timeout=20) as smtp:
            smtp.starttls()
            if s.smtp_user:
                smtp.login(s.smtp_user, s.smtp_password)
            smtp.send_message(msg)
    except Exception as exc:  # noqa: BLE001 - alerts must never break the main flow
        log.warning("Team alert email failed: %s", exc)


def alert_team(subject: str, body: str) -> None:
    s = get_settings()
    if not (s.smtp_host and s.alert_email_list):
        return
    threading.Thread(target=_send, args=(subject, body), daemon=True).start()
