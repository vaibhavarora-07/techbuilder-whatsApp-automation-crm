import { useEffect, useState, type FormEvent } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowLeft, Bot, CalendarPlus, ExternalLink, MessagesSquare, Trash2, UserRound } from "lucide-react";
import { del, get, patch, post } from "../api/client";
import type { Activity, Contact, ContactDetail as Detail, Lead, Note, Stage } from "../api/types";
import { BookMeetingModal, MeetingActions } from "../components/MeetingControls";
import { Avatar, ErrorNote, Field, PageLoader, Score, StageBadge } from "../components/ui";
import { APPOINTMENT_LABELS, STAGES, dateTime, phone } from "../lib/format";
import { useAuth } from "../lib/auth";

type ContactForm = Pick<Contact, "name" | "email" | "company" | "website" | "business_type" | "city" | "language" | "source">;
type LeadForm = Pick<Lead, "stage" | "requirement_summary" | "main_goal" | "budget_context" | "timeline" | "existing_tools" | "lost_reason"> & { services: string };

function ProfileForm({ detail }: { detail: Detail }) {
  const qc = useQueryClient();
  const c = detail.contact;
  const l = detail.lead;
  const [contact, setContact] = useState<ContactForm>({ name: c.name, email: c.email, company: c.company, website: c.website, business_type: c.business_type, city: c.city, language: c.language, source: c.source });
  const [lead, setLead] = useState<LeadForm>({
    stage: l?.stage ?? "new", services: (l?.services ?? []).join(", "), requirement_summary: l?.requirement_summary ?? "", main_goal: l?.main_goal ?? "",
    budget_context: l?.budget_context ?? "", timeline: l?.timeline ?? "", existing_tools: l?.existing_tools ?? "", lost_reason: l?.lost_reason ?? "",
  });
  const [saved, setSaved] = useState(false);
  useEffect(() => setSaved(false), [contact, lead]);

  const save = useMutation({
    mutationFn: async () => {
      const clean = Object.fromEntries(Object.entries(contact).map(([k, v]) => [k, v === "" ? null : v]));
      await patch(`/api/contacts/${c.id}`, clean);
      await patch(`/api/contacts/${c.id}/lead`, { ...lead, services: lead.services.split(",").map((s) => s.trim()).filter(Boolean) });
    },
    onSuccess: () => {
      setSaved(true);
      qc.invalidateQueries({ queryKey: ["contact", c.id] });
      qc.invalidateQueries({ queryKey: ["activity", c.id] });
    },
  });

  const text = (key: keyof ContactForm, label: string, type = "text") => (
    <Field label={label} htmlFor={`f-${key}`}>
      <input id={`f-${key}`} type={type} className="input" value={contact[key] ?? ""} onChange={(e) => setContact({ ...contact, [key]: e.target.value })} />
    </Field>
  );
  const area = (key: Exclude<keyof LeadForm, "stage">, label: string, rows = 2) => (
    <Field label={label} htmlFor={`l-${key}`}>
      <textarea id={`l-${key}`} rows={rows} className="input" value={lead[key] ?? ""} onChange={(e) => setLead({ ...lead, [key]: e.target.value })} />
    </Field>
  );

  const submit = (e: FormEvent) => {
    e.preventDefault();
    save.mutate();
  };

  return (
    <form onSubmit={submit} className="space-y-6">
      <section className="card p-5">
        <h2 className="mb-4 text-[15px] font-semibold">Client</h2>
        <div className="grid gap-3 sm:grid-cols-2">
          {text("name", "Name")}
          {text("email", "Email", "email")}
          {text("business_type", "Business type")}
          {text("company", "Company")}
          {text("website", "Website / Instagram")}
          {text("city", "City")}
          {text("language", "Language")}
          {text("source", "How they found us")}
        </div>
      </section>
      <section className="card p-5">
        <div className="mb-4 flex items-center justify-between">
          <h2 className="text-[15px] font-semibold">Requirement</h2>
          {l && <Score value={l.score} />}
        </div>
        <div className="grid gap-3">
          <div className="grid gap-3 sm:grid-cols-2">
            <Field label="Stage" htmlFor="l-stage">
              <select id="l-stage" className="input" value={lead.stage} onChange={(e) => setLead({ ...lead, stage: e.target.value as Stage })}>
                {STAGES.map((s) => (
                  <option key={s.value} value={s.value}>
                    {s.label}
                  </option>
                ))}
              </select>
            </Field>
            <Field label="Services (comma separated)" htmlFor="l-services">
              <input id="l-services" className="input" value={lead.services} onChange={(e) => setLead({ ...lead, services: e.target.value })} />
            </Field>
          </div>
          {area("requirement_summary", "What they need", 3)}
          {area("main_goal", "Main goal")}
          <div className="grid gap-3 sm:grid-cols-2">
            {area("budget_context", "Budget context")}
            {area("timeline", "Timeline")}
          </div>
          {area("existing_tools", "Existing tools", 1)}
          {lead.stage === "lost" && area("lost_reason", "Why we lost it")}
        </div>
      </section>
      <div className="flex items-center gap-3">
        <button className="btn-primary" disabled={save.isPending}>
          Save changes
        </button>
        {saved && <span className="text-[12.5px] text-teal-700">Saved</span>}
        <ErrorNote error={save.error} />
      </div>
    </form>
  );
}

function Notes({ contactId }: { contactId: string }) {
  const qc = useQueryClient();
  const [body, setBody] = useState("");
  const { data } = useQuery({ queryKey: ["notes", contactId], queryFn: () => get<Note[]>(`/api/contacts/${contactId}/notes`) });
  const add = useMutation({
    mutationFn: () => post(`/api/contacts/${contactId}/notes`, { body }),
    onSuccess: () => {
      setBody("");
      qc.invalidateQueries({ queryKey: ["notes", contactId] });
    },
  });
  return (
    <div className="space-y-3">
      <form
        onSubmit={(e) => {
          e.preventDefault();
          if (body.trim()) add.mutate();
        }}
        className="space-y-2"
      >
        <textarea className="input" rows={3} placeholder="Add a private note for the team (the client never sees this)" value={body} onChange={(e) => setBody(e.target.value)} aria-label="New note" />
        <button className="btn-secondary btn-sm" disabled={!body.trim() || add.isPending}>
          Add note
        </button>
      </form>
      <ul className="space-y-2">
        {data?.map((n) => (
          <li key={n.id} className="rounded border border-paper-line bg-paper p-3">
            <p className="whitespace-pre-wrap text-[13px]">{n.body}</p>
            <p className="mt-1.5 text-2xs text-ink-mute">
              {n.user_name ?? "Someone"} · {dateTime(n.created_at)}
            </p>
          </li>
        ))}
      </ul>
    </div>
  );
}

function Timeline({ contactId }: { contactId: string }) {
  const { data } = useQuery({ queryKey: ["activity", contactId], queryFn: () => get<Activity[]>(`/api/contacts/${contactId}/activity`), refetchInterval: 10000 });
  return (
    <ol className="relative space-y-3 border-l border-paper-line pl-4">
      {data?.map((a) => (
        <li key={a.id} className="relative">
          <span className={`absolute -left-[21px] top-1 flex h-2.5 w-2.5 rounded-full ring-4 ring-paper-raised ${a.actor === "bot" ? "bg-agent-500" : a.actor === "user" ? "bg-teal-600" : "bg-ink-faint"}`} aria-hidden />
          <p className="text-[13px]">{a.description}</p>
          <p className="mt-0.5 flex items-center gap-1 text-2xs text-ink-mute">
            {a.actor === "bot" ? <Bot className="h-3 w-3" aria-hidden /> : a.actor === "user" ? <UserRound className="h-3 w-3" aria-hidden /> : null}
            {a.actor === "bot" ? "Agent" : a.actor_name ?? (a.actor === "contact" ? "Client" : "System")} · {dateTime(a.created_at)}
          </p>
        </li>
      ))}
      {data?.length === 0 && <li className="text-[13px] text-ink-mute">Nothing yet.</li>}
    </ol>
  );
}

export default function ContactDetail() {
  const { contactId = "" } = useParams();
  const { user } = useAuth();
  const navigate = useNavigate();
  const [tab, setTab] = useState<"meetings" | "notes" | "activity">("meetings");
  const [booking, setBooking] = useState(false);
  const { data, isLoading, error } = useQuery({ queryKey: ["contact", contactId], queryFn: () => get<Detail>(`/api/contacts/${contactId}`) });
  const remove = useMutation({ mutationFn: () => del(`/api/contacts/${contactId}`), onSuccess: () => navigate("/contacts") });

  if (isLoading) return <PageLoader />;
  if (error || !data) return <div className="p-8"><ErrorNote error={error ?? "Not found"} /></div>;
  const c = data.contact;

  return (
    <div>
      <header className="border-b border-paper-line px-5 pb-5 pt-5 md:px-8">
        <Link to="/contacts" className="mb-3 inline-flex items-center gap-1 text-[12px] text-ink-mute hover:text-ink">
          <ArrowLeft className="h-3.5 w-3.5" aria-hidden /> Contacts
        </Link>
        <div className="flex flex-wrap items-center gap-4">
          <Avatar name={c.display_name} size="lg" />
          <div className="min-w-0 flex-1">
            <h1 className="truncate text-[22px] font-semibold">{c.display_name}</h1>
            <p className="num text-[12.5px] text-ink-mute">
              {phone(c.wa_phone)} · since {dateTime(c.created_at)}
            </p>
          </div>
          <StageBadge stage={data.lead?.stage} />
          <div className="flex flex-wrap gap-2">
            {data.conversation_id && (
              <Link to={`/inbox/${data.conversation_id}`} className="btn-secondary">
                <MessagesSquare className="h-4 w-4" aria-hidden /> Open chat
              </Link>
            )}
            <button className="btn-primary" onClick={() => setBooking(true)}>
              <CalendarPlus className="h-4 w-4" aria-hidden /> Book meeting
            </button>
            {user?.role === "admin" && (
              <button
                className="btn-ghost"
                aria-label="Delete contact"
                title="Delete contact and all their data"
                onClick={() => window.confirm(`Permanently delete ${c.display_name} and all their messages, meetings and notes? This can't be undone.`) && remove.mutate()}
              >
                <Trash2 className="h-4 w-4" />
              </button>
            )}
          </div>
        </div>
      </header>

      <div className="grid gap-6 p-5 md:p-8 xl:grid-cols-[1.25fr_1fr]">
        <ProfileForm key={data.lead?.updated_at ?? c.id} detail={data} />

        <section className="card self-start">
          <div className="flex border-b border-paper-line px-2" role="tablist">
            {(["meetings", "notes", "activity"] as const).map((t) => (
              <button
                key={t}
                role="tab"
                aria-selected={tab === t}
                onClick={() => setTab(t)}
                className={`-mb-px border-b-2 px-3 py-3 text-[13px] capitalize ${tab === t ? "border-teal-600 font-medium text-ink" : "border-transparent text-ink-mute hover:text-ink"}`}
              >
                {t === "activity" ? "History" : t}
              </button>
            ))}
          </div>
          <div className="p-5">
            {tab === "meetings" && (
              <ul className="space-y-3">
                {data.appointments.length === 0 && <li className="text-[13px] text-ink-mute">No meetings yet.</li>}
                {data.appointments.map((a) => (
                  <li key={a.id} className="rounded border border-paper-line p-3">
                    <div className="flex items-start justify-between gap-2">
                      <div>
                        <p className="font-medium">{dateTime(a.start_at)}</p>
                        <p className="text-2xs text-ink-mute">
                          {APPOINTMENT_LABELS[a.status]} · booked by {a.booked_by === "bot" ? "agent" : "team"}
                        </p>
                      </div>
                      {a.meet_link && (
                        <a href={a.meet_link} target="_blank" rel="noreferrer" className="inline-flex items-center gap-1 text-[12px] text-teal-700 hover:underline">
                          Link <ExternalLink className="h-3 w-3" aria-hidden />
                        </a>
                      )}
                    </div>
                    <div className="mt-2">
                      <MeetingActions appt={{ ...a, contact_name: c.display_name }} />
                    </div>
                  </li>
                ))}
              </ul>
            )}
            {tab === "notes" && <Notes contactId={c.id} />}
            {tab === "activity" && <Timeline contactId={c.id} />}
          </div>
        </section>
      </div>
      {booking && <BookMeetingModal contactId={c.id} open={booking} onClose={() => setBooking(false)} />}
    </div>
  );
}
