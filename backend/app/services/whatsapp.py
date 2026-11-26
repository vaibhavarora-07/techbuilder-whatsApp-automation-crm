"""WhatsApp Cloud API client (Meta Graph API).

Docs: https://developers.facebook.com/docs/whatsapp/cloud-api
"""

from __future__ import annotations

import hashlib
import hmac
import logging
from dataclasses import dataclass

import httpx

from app.config import get_settings
from app.utils import truncate

log = logging.getLogger(__name__)


class WhatsAppError(Exception):
    pass


@dataclass
class SendResult:
    ok: bool
    wa_message_id: str | None = None
    error: str | None = None


def verify_signature(raw_body: bytes, signature_header: str | None) -> bool:
    """Validate X-Hub-Signature-256 using the Meta app secret."""
    secret = get_settings().whatsapp_app_secret
    if not secret:
        # Allowed only outside production so local testing works without Meta.
        return not get_settings().is_production
    if not signature_header or not signature_header.startswith("sha256="):
        return False
    expected = hmac.new(secret.encode(), raw_body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, signature_header.removeprefix("sha256="))


class WhatsAppClient:
    def __init__(self) -> None:
        s = get_settings()
        self._url = f"https://graph.facebook.com/{s.whatsapp_api_version}/{s.whatsapp_phone_number_id}/messages"
        self._headers = {"Authorization": f"Bearer {s.whatsapp_access_token}"}

    def _post(self, payload: dict) -> SendResult:
        try:
            resp = httpx.post(self._url, json=payload, headers=self._headers, timeout=20)
        except httpx.HTTPError as exc:
            log.warning("WhatsApp request failed: %s", exc)
            return SendResult(ok=False, error=f"Network error: {exc}")
        if resp.status_code >= 400:
            try:
                err = resp.json().get("error", {})
                message = f"{err.get('code')}: {err.get('message')}"
            except ValueError:
                message = resp.text[:300]
            log.warning("WhatsApp API error %s: %s", resp.status_code, message)
            return SendResult(ok=False, error=message)
        data = resp.json()
        msg_id = (data.get("messages") or [{}])[0].get("id")
        return SendResult(ok=True, wa_message_id=msg_id)

    # --- outbound messages ----------------------------------------------------

    def send_text(self, to: str, body: str) -> SendResult:
        return self._post({
            "messaging_product": "whatsapp", "recipient_type": "individual", "to": to,
            "type": "text", "text": {"body": body[:4096], "preview_url": True},
        })

    def send_buttons(self, to: str, body: str, buttons: list[tuple[str, str]]) -> SendResult:
        """Up to 3 reply buttons. buttons = [(id, title<=20 chars)]."""
        return self._post({
            "messaging_product": "whatsapp", "recipient_type": "individual", "to": to, "type": "interactive",
            "interactive": {
                "type": "button",
                "body": {"text": body[:1024]},
                "action": {"buttons": [
                    {"type": "reply", "reply": {"id": bid[:256], "title": truncate(title, 20)}} for bid, title in buttons[:3]
                ]},
            },
        })

    def send_list(self, to: str, body: str, button_label: str, rows: list[tuple[str, str, str]]) -> SendResult:
        """Up to 10 list rows. rows = [(id, title<=24, description<=72)]."""
        return self._post({
            "messaging_product": "whatsapp", "recipient_type": "individual", "to": to, "type": "interactive",
            "interactive": {
                "type": "list",
                "body": {"text": body[:1024]},
                "action": {
                    "button": truncate(button_label, 20),
                    "sections": [{"title": "Available slots", "rows": [
                        {"id": rid[:200], "title": truncate(title, 24), "description": truncate(desc, 72)}
                        for rid, title, desc in rows[:10]
                    ]}],
                },
            },
        })

    def send_template(self, to: str, name: str, language: str, body_params: list[str]) -> SendResult:
        template: dict = {"name": name, "language": {"code": language}}
        if body_params:
            template["components"] = [{
                "type": "body",
                "parameters": [{"type": "text", "text": p[:1000]} for p in body_params],
            }]
        return self._post({"messaging_product": "whatsapp", "to": to, "type": "template", "template": template})

    def mark_read(self, wa_message_id: str, typing: bool = False) -> None:
        payload: dict = {"messaging_product": "whatsapp", "status": "read", "message_id": wa_message_id}
        if typing:
            # Shows "typing…" to the client for up to 25s or until we reply.
            payload["typing_indicator"] = {"type": "text"}
        result = self._post(payload)
        if not result.ok:
            log.info("mark_read failed (non-fatal): %s", result.error)
