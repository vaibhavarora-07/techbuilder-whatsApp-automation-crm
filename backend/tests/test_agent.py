"""End-to-end agent conversation through the playground API, with a scripted LLM."""

from app.models import Appointment, Contact, LeadStage
from app.services.agent.llm import LLMTurn, ToolCall
from app.services.agent.runner import split_bubbles


def turn(text="", calls=()):
    content = ([{"type": "text", "text": text}] if text else []) + [
        {"type": "tool_use", "id": c.id, "name": c.name, "input": c.input} for c in calls
    ]
    return LLMTurn(text=text, tool_calls=list(calls), content=content, stop_reason="tool_use" if calls else "end_turn")


def test_split_bubbles_whatsapp_style():
    assert split_bubbles("## Hi\n\n**Great** news\n\nsecond\n\nthird\n\nfourth") == ["Hi", "*Great* news", "second\n\nthird\n\nfourth"]


def test_full_conversation_books_meeting(admin_client, scripted_llm, db):
    # 1) Client introduces themselves → agent saves profile and offers slots.
    scripted_llm.turns += [
        turn("", [ToolCall("t1", "update_lead_profile", {
            "name": "Rahul", "email": "rahul@fitzone.in", "business_type": "Gym", "city": "Indore",
            "services": ["Web Development and E-commerce Solutions"], "requirement_summary": "Website with trial booking",
            "main_goal": "More trial sign-ups",
        })]),
        turn("", [ToolCall("t2", "find_meeting_slots", {})]),
        turn("Nice, gyms do really well with trial booking online.\n\nHere are a few times that work, pick whatever suits you 👇"),
    ]
    r = admin_client.post("/api/playground", json={"text": "Hi, I'm Rahul. Need a website for my gym in Indore, rahul@fitzone.in"})
    assert r.status_code == 200, r.text
    msgs = r.json()["messages"]
    bot = [m for m in msgs if m["sender"] == "bot"]
    assert [m["msg_type"] for m in bot] == ["text", "text", "interactive"]
    options = bot[-1]["payload"]["options"]
    assert len(options) == 3 and all(o["id"].startswith("slot:") for o in options)

    # The knowledge base and client context reach the model.
    system_text = scripted_llm.calls[0]["system"][0]["text"]
    assert "Discovery and Showcase Meeting" in system_text and "Never give any price" in system_text

    contact = db.query(Contact).filter(Contact.is_test.is_(True)).one()
    assert contact.name == "Rahul" and contact.lead.stage == LeadStage.qualified and contact.lead.score >= 5

    # 2) Client taps a slot → agent books it.
    chosen = options[1]
    scripted_llm.turns += [
        turn("", [ToolCall("t3", "book_meeting", {"slot_id": chosen["id"]})]),
        turn(f"Done! You're booked for {chosen['title']}.\n\nThe invite will come to rahul@fitzone.in."),
    ]
    r = admin_client.post("/api/playground", json={"reply_id": chosen["id"], "reply_title": chosen["title"]})
    assert r.status_code == 200, r.text
    # The tap reached the model with its slot id.
    last_user = scripted_llm.calls[-2]["messages"][-1]["content"]
    assert chosen["id"] in last_user

    db.expire_all()
    appt = db.query(Appointment).filter(Appointment.contact_id == contact.id).one()
    assert appt.start_at.strftime("%Y-%m-%dT%H:%M") in chosen["id"]
    assert db.get(Contact, contact.id).lead.stage == LeadStage.meeting_booked


def test_booking_without_email_is_refused(admin_client, scripted_llm, db):
    scripted_llm.turns += [
        turn("", [ToolCall("t1", "find_meeting_slots", {"count": 2})]),
        turn("Pick one 👇"),
    ]
    options = admin_client.post("/api/playground", json={"text": "book a call"}).json()["messages"][-1]["payload"]["options"]
    scripted_llm.turns += [
        turn("", [ToolCall("t2", "book_meeting", {"slot_id": options[0]["id"]})]),
        turn("Before I lock it in, what's your name and email for the invite?"),
    ]
    admin_client.post("/api/playground", json={"reply_id": options[0]["id"], "reply_title": options[0]["title"]})
    tool_result = scripted_llm.calls[-1]["messages"][-1]["content"][0]["content"]
    assert "Missing name, email" in tool_result
    assert db.query(Appointment).count() == 0


def test_handoff_flags_conversation(admin_client, scripted_llm, db):
    scripted_llm.turns += [
        turn("", [ToolCall("t1", "handoff_to_team", {"reason": "Wants ballpark price", "summary": "Gym owner wants price before call"})]),
        turn("Got it. I've passed this to our team and someone will get back to you here personally."),
    ]
    admin_client.post("/api/playground", json={"text": "just tell me the price range or I'm not booking"})
    contact = db.query(Contact).filter(Contact.is_test.is_(True)).one()
    assert contact.conversation.needs_attention is True
    assert contact.conversation.handoff_reason == "Wants ballpark price"


def test_llm_failure_sends_fallback_and_flags(admin_client, scripted_llm, db):
    # No scripted turns → the fake raises, like an API outage.
    r = admin_client.post("/api/playground", json={"text": "hello"})
    assert r.status_code == 200
    bot = [m for m in r.json()["messages"] if m["sender"] == "bot"]
    assert len(bot) == 1 and "team will get back" in bot[0]["body"]
    contact = db.query(Contact).filter(Contact.is_test.is_(True)).one()
    assert contact.conversation.needs_attention is True
