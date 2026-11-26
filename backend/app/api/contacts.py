"""Contacts, leads (pipeline), notes and the activity timeline."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy import func, or_
from sqlalchemy.orm import Session, joinedload

from app.api.serializers import appointment_out
from app.db import get_db
from app.deps import get_current_user, require_admin
from app.models import ACTIVE_APPOINTMENT_STATUSES, Activity, Appointment, Contact, Lead, LeadStage, Note, User
from app.schemas import (
    ActivityOut,
    AppointmentOut,
    ContactListItem,
    ContactOut,
    ContactUpdate,
    LeadOut,
    LeadUpdate,
    NoteIn,
    NoteOut,
)
from app.services.activity import log_activity
from app.services.agent.tools import compute_score
from app.utils import now_utc

router = APIRouter(prefix="/api/contacts", tags=["contacts"])


class ContactDetail(BaseModel):
    contact: ContactOut
    lead: LeadOut | None
    conversation_id: str | None
    appointments: list[AppointmentOut]


def _get(db: Session, contact_id: str) -> Contact:
    contact = db.get(Contact, contact_id)
    if not contact:
        raise HTTPException(404, "Contact not found")
    return contact


def _list_item(c: Contact, next_appt) -> ContactListItem:
    item = ContactListItem.model_validate(c)
    if c.lead:
        item.stage, item.score, item.services = c.lead.stage, c.lead.score, c.lead.services or []
    item.last_message_at = c.conversation.last_message_at if c.conversation else None
    item.next_appointment_at = next_appt
    return item


@router.get("", response_model=list[ContactListItem])
def list_contacts(
    q: str | None = Query(None, max_length=100),
    stage: LeadStage | None = None,
    include_test: bool = False,
    _: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    query = db.query(Contact).options(joinedload(Contact.lead), joinedload(Contact.conversation)).outerjoin(Lead)
    if not include_test:
        query = query.filter(Contact.is_test.is_(False))
    if stage:
        query = query.filter(Lead.stage == stage)
    if q:
        like = f"%{q.strip()}%"
        query = query.filter(or_(
            Contact.name.ilike(like), Contact.profile_name.ilike(like), Contact.wa_phone.ilike(like),
            Contact.email.ilike(like), Contact.company.ilike(like), Contact.business_type.ilike(like),
        ))
    contacts = query.order_by(Contact.created_at.desc()).limit(500).all()

    next_appts = dict(
        db.query(Appointment.contact_id, func.min(Appointment.start_at))
        .filter(Appointment.status.in_(ACTIVE_APPOINTMENT_STATUSES), Appointment.start_at > now_utc())
        .group_by(Appointment.contact_id).all()
    )
    return [_list_item(c, next_appts.get(c.id)) for c in contacts]


@router.get("/pipeline")
def pipeline(_: User = Depends(get_current_user), db: Session = Depends(get_db)):
    contacts = (
        db.query(Contact).join(Lead).options(joinedload(Contact.lead), joinedload(Contact.conversation))
        .filter(Contact.is_test.is_(False)).order_by(Lead.updated_at.desc()).limit(1000).all()
    )
    columns: dict[str, list] = {s.value: [] for s in LeadStage}
    for c in contacts:
        columns[c.lead.stage.value].append(_list_item(c, None).model_dump(mode="json"))
    return columns


@router.get("/{contact_id}", response_model=ContactDetail)
def get_contact(contact_id: str, _: User = Depends(get_current_user), db: Session = Depends(get_db)):
    c = _get(db, contact_id)
    appts = db.query(Appointment).filter(Appointment.contact_id == c.id).order_by(Appointment.start_at.desc()).all()
    return ContactDetail(
        contact=ContactOut.model_validate(c),
        lead=LeadOut.model_validate(c.lead) if c.lead else None,
        conversation_id=c.conversation.id if c.conversation else None,
        appointments=[appointment_out(a) for a in appts],
    )


@router.patch("/{contact_id}", response_model=ContactOut)
def update_contact(contact_id: str, body: ContactUpdate, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    c = _get(db, contact_id)
    changes = body.model_dump(exclude_unset=True)
    for key, value in changes.items():
        setattr(c, key, (value.strip() or None) if isinstance(value, str) else value)
    if c.lead:
        c.lead.score = compute_score(c)
    if changes:
        log_activity(db, c.id, "profile_updated", f"{user.name} edited: {', '.join(changes)}", actor="user", actor_user_id=user.id)
    db.commit()
    return c


@router.patch("/{contact_id}/lead", response_model=LeadOut)
def update_lead(contact_id: str, body: LeadUpdate, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    c = _get(db, contact_id)
    lead = c.lead or Lead(contact_id=c.id)
    if c.lead is None:
        db.add(lead)
    changes = body.model_dump(exclude_unset=True)
    old_stage = lead.stage
    for key, value in changes.items():
        setattr(lead, key, value)
    lead.score = compute_score(c)
    if "stage" in changes and old_stage != lead.stage:
        log_activity(db, c.id, "stage_changed", f"{user.name} moved stage: {old_stage.value if old_stage else 'new'} → {lead.stage.value}", actor="user", actor_user_id=user.id)
    elif changes:
        log_activity(db, c.id, "lead_updated", f"{user.name} edited lead: {', '.join(changes)}", actor="user", actor_user_id=user.id)
    db.commit()
    return lead


@router.get("/{contact_id}/notes", response_model=list[NoteOut])
def list_notes(contact_id: str, _: User = Depends(get_current_user), db: Session = Depends(get_db)):
    notes = db.query(Note).options(joinedload(Note.user)).filter(Note.contact_id == contact_id).order_by(Note.created_at.desc()).all()
    return [NoteOut.model_validate(n).model_copy(update={"user_name": n.user.name if n.user else None}) for n in notes]


@router.post("/{contact_id}/notes", response_model=NoteOut, status_code=201)
def add_note(contact_id: str, body: NoteIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    c = _get(db, contact_id)
    note = Note(contact_id=c.id, user_id=user.id, body=body.body.strip())
    db.add(note)
    db.commit()
    return NoteOut.model_validate(note).model_copy(update={"user_name": user.name})


@router.get("/{contact_id}/activity", response_model=list[ActivityOut])
def list_activity(contact_id: str, _: User = Depends(get_current_user), db: Session = Depends(get_db)):
    items = (
        db.query(Activity).options(joinedload(Activity.actor_user))
        .filter(Activity.contact_id == contact_id).order_by(Activity.created_at.desc()).limit(300).all()
    )
    return [ActivityOut.model_validate(a).model_copy(update={"actor_name": a.actor_user.name if a.actor_user else None}) for a in items]


@router.delete("/{contact_id}", status_code=204)
def delete_contact(contact_id: str, _: User = Depends(require_admin), db: Session = Depends(get_db)):
    """Permanently delete a contact and all their data (e.g. a data-deletion request)."""
    db.delete(_get(db, contact_id))
    db.commit()
