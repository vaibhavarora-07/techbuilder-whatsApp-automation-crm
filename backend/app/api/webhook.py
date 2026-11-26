"""WhatsApp Cloud API webhook (configure in Meta App Dashboard → WhatsApp → Configuration)."""

from __future__ import annotations

import json
import logging

from fastapi import APIRouter, BackgroundTasks, HTTPException, Query, Request, Response
from fastapi.responses import PlainTextResponse

from app.config import get_settings
from app.db import SessionLocal
from app.models import Conversation
from app.services.inbound import process_webhook_payload, reply_to_conversation, should_bot_reply
from app.services.whatsapp import verify_signature

router = APIRouter(prefix="/api/webhook", tags=["webhook"])
log = logging.getLogger(__name__)


@router.get("/whatsapp", response_class=PlainTextResponse)
def verify(
    hub_mode: str = Query(alias="hub.mode", default=""),
    hub_token: str = Query(alias="hub.verify_token", default=""),
    hub_challenge: str = Query(alias="hub.challenge", default=""),
):
    if hub_mode == "subscribe" and hub_token == get_settings().whatsapp_verify_token:
        return hub_challenge
    raise HTTPException(403, "Verification failed")


@router.post("/whatsapp")
async def receive(request: Request, background: BackgroundTasks):
    raw = await request.body()
    if not verify_signature(raw, request.headers.get("x-hub-signature-256")):
        raise HTTPException(401, "Invalid signature")
    try:
        payload = json.loads(raw or b"{}")
    except json.JSONDecodeError:
        raise HTTPException(400, "Invalid JSON") from None

    db = SessionLocal()
    try:
        pending = process_webhook_payload(db, payload)
        for conversation_id, message_id in pending:
            conv = db.get(Conversation, conversation_id)
            if conv and should_bot_reply(db, conv):
                background.add_task(reply_to_conversation, conversation_id, message_id)
    except Exception:  # noqa: BLE001 - always 200 so Meta doesn't retry-storm; we log instead
        log.exception("Webhook processing failed")
        db.rollback()
    finally:
        db.close()
    # Meta expects a fast 200; the AI reply runs after the response is sent.
    return Response(status_code=200)
