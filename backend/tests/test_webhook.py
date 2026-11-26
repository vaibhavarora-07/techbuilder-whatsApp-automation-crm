import hashlib
import hmac
import json

from app.config import get_settings
from app.models import Contact, ConversationMode, Message, MessageStatus
from app.services.agent.llm import LLMTurn


def _payload(text="Hi, need an app", msg_id="wamid.1", phone="919876543210", name="Priya"):
    return {
        "object": "whatsapp_business_account",
        "entry": [{"changes": [{"value": {
            "messaging_product": "whatsapp",
            "contacts": [{"wa_id": phone, "profile": {"name": name}}],
            "messages": [{"from": phone, "id": msg_id, "timestamp": "1700000000", "type": "text", "text": {"body": text}}],
        }}]}],
    }


def test_verify_handshake(client):
    token = get_settings().whatsapp_verify_token
    r = client.get("/api/webhook/whatsapp", params={"hub.mode": "subscribe", "hub.verify_token": token, "hub.challenge": "42"})
    assert r.status_code == 200 and r.text == "42"
    assert client.get("/api/webhook/whatsapp", params={"hub.mode": "subscribe", "hub.verify_token": "bad", "hub.challenge": "1"}).status_code == 403


def test_signature_required_when_secret_set(client, monkeypatch, scripted_llm):
    monkeypatch.setattr(get_settings(), "whatsapp_app_secret", "s3cret")
    body = json.dumps(_payload()).encode()
    assert client.post("/api/webhook/whatsapp", content=body, headers={"x-hub-signature-256": "sha256=bad"}).status_code == 401
    sig = "sha256=" + hmac.new(b"s3cret", body, hashlib.sha256).hexdigest()
    assert client.post("/api/webhook/whatsapp", content=body, headers={"x-hub-signature-256": sig, "content-type": "application/json"}).status_code == 200


def test_inbound_creates_contact_replies_and_dedupes(client, db, scripted_llm):
    scripted_llm.turns.append(LLMTurn(text="Hey Priya! What kind of app do you have in mind?", tool_calls=[], content=[], stop_reason="end_turn"))
    r = client.post("/api/webhook/whatsapp", json=_payload())
    assert r.status_code == 200
    # Same message delivered twice by Meta → stored once, no second reply.
    client.post("/api/webhook/whatsapp", json=_payload())

    contact = db.query(Contact).filter(Contact.wa_phone == "919876543210").one()
    assert contact.profile_name == "Priya"
    msgs = db.query(Message).filter(Message.conversation_id == contact.conversation.id).order_by(Message.created_at).all()
    assert [(m.sender.value, m.body) for m in msgs] == [
        ("contact", "Hi, need an app"),
        ("bot", "Hey Priya! What kind of app do you have in mind?"),
    ]
    assert msgs[1].status == MessageStatus.simulated  # no WhatsApp credentials in tests


def test_human_mode_pauses_bot(admin_client, db, scripted_llm):
    admin_client.post("/api/webhook/whatsapp", json=_payload(msg_id="wamid.a"))  # no scripted turn → fallback reply
    contact = db.query(Contact).one()
    conv_id = contact.conversation.id
    assert admin_client.post(f"/api/conversations/{conv_id}/mode", json={"mode": "human"}).status_code == 200

    admin_client.post("/api/webhook/whatsapp", json=_payload(text="hello?", msg_id="wamid.b"))
    db.expire_all()
    last = db.query(Message).filter(Message.conversation_id == conv_id).order_by(Message.created_at.desc()).first()
    assert last.body == "hello?"  # bot stayed quiet


def test_team_reply_takes_over_and_status_updates(admin_client, db, scripted_llm):
    scripted_llm.turns.append(LLMTurn(text="Hi!", tool_calls=[], content=[], stop_reason="end_turn"))
    admin_client.post("/api/webhook/whatsapp", json=_payload(msg_id="wamid.x"))
    conv_id = db.query(Contact).one().conversation.id

    r = admin_client.post(f"/api/conversations/{conv_id}/messages", json={"body": "Hi Priya, Vaibhav here from TechBuilder."})
    assert r.status_code == 200
    detail = admin_client.get(f"/api/conversations/{conv_id}").json()
    assert detail["mode"] == ConversationMode.human.value
    assert detail["messages"][-1]["sender_name"] == "Vaibhav"

    # Delivery receipts update stored messages.
    msg = db.query(Message).filter(Message.body == "Hi!").one()
    msg.wa_message_id = "wamid.out1"
    db.commit()
    status_payload = {"entry": [{"changes": [{"value": {"statuses": [{"id": "wamid.out1", "status": "read"}]}}]}]}
    admin_client.post("/api/webhook/whatsapp", json=status_payload)
    db.expire_all()
    assert db.query(Message).filter(Message.wa_message_id == "wamid.out1").one().status == MessageStatus.read


def test_outside_window_requires_template(admin_client, db):
    from datetime import timedelta

    from app.services.messaging import get_or_create_contact
    from app.utils import now_utc

    c = get_or_create_contact(db, "919111111111", "Old lead")
    c.conversation.last_inbound_at = now_utc() - timedelta(hours=30)
    c.conversation.last_message_at = now_utc() - timedelta(hours=30)
    db.commit()
    r = admin_client.post(f"/api/conversations/{c.conversation.id}/messages", json={"body": "Hi again"})
    assert r.status_code == 409 and "24-hour" in r.json()["detail"]
