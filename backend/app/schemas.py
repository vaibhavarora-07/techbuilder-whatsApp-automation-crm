"""Pydantic request/response schemas."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, EmailStr, Field

from app.models import AppointmentStatus, ConversationMode, LeadStage, UserRole


class ORM(BaseModel):
    model_config = ConfigDict(from_attributes=True)


# --- Auth & users --------------------------------------------------------------


class LoginIn(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=256)


class UserOut(ORM):
    id: str
    email: str
    name: str
    role: UserRole
    is_active: bool
    created_at: datetime
    last_login_at: datetime | None


class UserCreate(BaseModel):
    email: EmailStr
    name: str = Field(min_length=1, max_length=120)
    password: str = Field(min_length=1, max_length=256)
    role: UserRole = UserRole.member


class UserUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=120)
    role: UserRole | None = None
    is_active: bool | None = None
    password: str | None = Field(default=None, max_length=256)


class ChangePasswordIn(BaseModel):
    current_password: str
    new_password: str = Field(max_length=256)


# --- Contacts / leads ----------------------------------------------------------


class LeadOut(ORM):
    id: str
    stage: LeadStage
    services: list[str]
    requirement_summary: str | None
    main_goal: str | None
    budget_context: str | None
    timeline: str | None
    existing_tools: str | None
    score: int
    lost_reason: str | None
    owner_user_id: str | None
    updated_at: datetime


class ContactOut(ORM):
    id: str
    wa_phone: str
    profile_name: str | None
    name: str | None
    display_name: str
    email: str | None
    company: str | None
    website: str | None
    business_type: str | None
    city: str | None
    language: str | None
    source: str | None
    is_test: bool
    created_at: datetime


class ContactListItem(ContactOut):
    stage: LeadStage | None = None
    score: int = 0
    services: list[str] = []
    last_message_at: datetime | None = None
    next_appointment_at: datetime | None = None


class ContactUpdate(BaseModel):
    name: str | None = None
    email: EmailStr | None = None
    company: str | None = None
    website: str | None = None
    business_type: str | None = None
    city: str | None = None
    language: str | None = None
    source: str | None = None


class LeadUpdate(BaseModel):
    stage: LeadStage | None = None
    services: list[str] | None = None
    requirement_summary: str | None = None
    main_goal: str | None = None
    budget_context: str | None = None
    timeline: str | None = None
    existing_tools: str | None = None
    lost_reason: str | None = None
    owner_user_id: str | None = None


class NoteIn(BaseModel):
    body: str = Field(min_length=1, max_length=5000)


class NoteOut(ORM):
    id: str
    body: str
    created_at: datetime
    user_id: str | None
    user_name: str | None = None


class ActivityOut(ORM):
    id: str
    kind: str
    actor: str
    description: str
    data: dict | None
    created_at: datetime
    actor_name: str | None = None


# --- Conversations / messages --------------------------------------------------


class MessageOut(ORM):
    id: str
    direction: str
    sender: str
    sender_user_id: str | None
    sender_name: str | None = None
    msg_type: str
    body: str
    payload: dict | None
    status: str
    error: str | None
    created_at: datetime


class ConversationListItem(BaseModel):
    id: str
    contact_id: str
    contact_name: str
    wa_phone: str
    mode: ConversationMode
    needs_attention: bool
    handoff_reason: str | None
    last_message_at: datetime | None
    last_message_preview: str | None
    unread_count: int
    stage: LeadStage | None
    is_test: bool
    window_open: bool


class ConversationDetail(ConversationListItem):
    window_expires_at: datetime | None
    messages: list[MessageOut]


class SendMessageIn(BaseModel):
    body: str = Field(min_length=1, max_length=4096)


class SendTemplateIn(BaseModel):
    template_name: str = Field(min_length=1, max_length=512)
    language: str = "en"
    body_params: list[str] = []


class ModeIn(BaseModel):
    mode: ConversationMode


# --- Appointments --------------------------------------------------------------


class AppointmentOut(ORM):
    id: str
    contact_id: str
    contact_name: str | None = None
    wa_phone: str | None = None
    start_at: datetime
    end_at: datetime
    status: AppointmentStatus
    meet_link: str | None
    attendee_email: str | None
    notes: str | None
    booked_by: str
    created_at: datetime


class AppointmentCreate(BaseModel):
    contact_id: str
    start_at: datetime
    meet_link: str | None = None
    notes: str | None = None
    notify_client: bool = True


class AppointmentUpdate(BaseModel):
    status: AppointmentStatus | None = None
    start_at: datetime | None = None
    meet_link: str | None = None
    notes: str | None = None
    notify_client: bool = True


class SlotOut(BaseModel):
    start_at: datetime
    end_at: datetime
    label: str


# --- Settings / playground -----------------------------------------------------


class SettingsOut(BaseModel):
    values: dict[str, Any]
    integrations: dict[str, bool]


class SettingsUpdate(BaseModel):
    values: dict[str, Any]


class KnowledgeBaseOut(BaseModel):
    content: str
    updated_at: datetime | None


class KnowledgeBaseIn(BaseModel):
    content: str = Field(min_length=50, max_length=200_000)


class PlaygroundIn(BaseModel):
    text: str | None = Field(default=None, max_length=4096)
    reply_id: str | None = Field(default=None, max_length=200)  # simulate tapping a slot button
    reply_title: str | None = Field(default=None, max_length=200)
