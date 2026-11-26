export type Role = "admin" | "member";
export type Mode = "bot" | "human";
export type Stage =
  | "new"
  | "engaged"
  | "qualified"
  | "meeting_booked"
  | "meeting_done"
  | "proposal_sent"
  | "won"
  | "lost"
  | "nurture";
export type AppointmentStatus = "scheduled" | "rescheduled" | "completed" | "cancelled" | "no_show";

export interface User {
  id: string;
  email: string;
  name: string;
  role: Role;
  is_active: boolean;
  created_at: string;
  last_login_at: string | null;
}

export interface Message {
  id: string;
  direction: "inbound" | "outbound";
  sender: "contact" | "bot" | "user" | "system";
  sender_user_id: string | null;
  sender_name: string | null;
  msg_type: string;
  body: string;
  payload: {
    options?: { id: string; title: string; description?: string }[];
    id?: string;
    title?: string;
    kind?: string;
    template_name?: string;
  } | null;
  status: string;
  error: string | null;
  created_at: string;
}

export interface ConversationItem {
  id: string;
  contact_id: string;
  contact_name: string;
  wa_phone: string;
  mode: Mode;
  needs_attention: boolean;
  handoff_reason: string | null;
  last_message_at: string | null;
  last_message_preview: string | null;
  unread_count: number;
  stage: Stage | null;
  is_test: boolean;
  window_open: boolean;
}

export interface ConversationDetail extends ConversationItem {
  window_expires_at: string | null;
  messages: Message[];
}

export interface Contact {
  id: string;
  wa_phone: string;
  profile_name: string | null;
  name: string | null;
  display_name: string;
  email: string | null;
  company: string | null;
  website: string | null;
  business_type: string | null;
  city: string | null;
  language: string | null;
  source: string | null;
  is_test: boolean;
  created_at: string;
}

export interface ContactListItem extends Contact {
  stage: Stage | null;
  score: number;
  services: string[];
  last_message_at: string | null;
  next_appointment_at: string | null;
}

export interface Lead {
  id: string;
  stage: Stage;
  services: string[];
  requirement_summary: string | null;
  main_goal: string | null;
  budget_context: string | null;
  timeline: string | null;
  existing_tools: string | null;
  score: number;
  lost_reason: string | null;
  owner_user_id: string | null;
  updated_at: string;
}

export interface Appointment {
  id: string;
  contact_id: string;
  contact_name: string | null;
  wa_phone: string | null;
  start_at: string;
  end_at: string;
  status: AppointmentStatus;
  meet_link: string | null;
  attendee_email: string | null;
  notes: string | null;
  booked_by: string;
  created_at: string;
}

export interface ContactDetail {
  contact: Contact;
  lead: Lead | null;
  conversation_id: string | null;
  appointments: Appointment[];
}

export interface Note {
  id: string;
  body: string;
  created_at: string;
  user_id: string | null;
  user_name: string | null;
}

export interface Activity {
  id: string;
  kind: string;
  actor: string;
  description: string;
  created_at: string;
  actor_name: string | null;
}

export interface Slot {
  start_at: string;
  end_at: string;
  label: string;
}

export type WorkingHours = Record<"mon" | "tue" | "wed" | "thu" | "fri" | "sat" | "sun", [string, string][]>;

export interface SettingsValues {
  bot_enabled: boolean;
  agent_name: string;
  company_name: string;
  timezone: string;
  meeting_name: string;
  meeting_duration_minutes: number;
  meeting_buffer_minutes: number;
  min_notice_hours: number;
  booking_window_days: number;
  max_meetings_per_day: number;
  slots_to_offer: number;
  meeting_link: string;
  working_hours: WorkingHours;
  extra_instructions: string;
}

export interface SettingsResponse {
  values: SettingsValues;
  integrations: Record<string, boolean>;
}

export interface DashboardData {
  period_days: number;
  kpis: {
    new_contacts: number;
    meetings_booked: number;
    booking_rate: number;
    meetings_completed: number;
    no_shows: number;
    needs_attention: number;
    inbound_messages: number;
    bot_messages: number;
    team_messages: number;
  };
  funnel: { label: string; count: number }[];
  daily: { date: string; contacts: number; meetings: number }[];
  top_services: { service: string; count: number }[];
  attention: ConversationItem[];
  upcoming: Appointment[];
}
