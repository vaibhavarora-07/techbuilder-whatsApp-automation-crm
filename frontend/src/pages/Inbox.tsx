import { useEffect, useMemo, useState, type FormEvent, type KeyboardEvent } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { AlertTriangle, ArrowLeft, Bot, CalendarClock, ExternalLink, MessagesSquare, Search, Send, UserRound } from "lucide-react";
import { get, patch, post } from "../api/client";
import type { ContactDetail, ConversationDetail, ConversationItem, Mode, Stage } from "../api/types";
import Thread from "../components/Thread";
import { Avatar, Empty, ErrorNote, ModeBadge, PageLoader, Score, Spinner, StageBadge } from "../components/ui";
import { STAGES, dateTime, phone, relative } from "../lib/format";
import { useAgentName } from "../lib/hooks";

const FILTERS = [
  { key: "all", label: "All" },
  { key: "attention", label: "Waiting for team" },
  { key: "human", label: "Team handling" },
  { key: "bot", label: "AI handling" },
] as const;

function ConversationList({ activeId }: { activeId?: string }) {
  const [filter, setFilter] = useState<(typeof FILTERS)[number]["key"]>("all");
  const [q, setQ] = useState("");
  const { data, isLoading } = useQuery({
    queryKey: ["conversations", filter, q],
    queryFn: () => get<ConversationItem[]>(`/api/conversations?filter=${filter}${q ? `&q=${encodeURIComponent(q)}` : ""}`),
    refetchInterval: 5000,
  });

  return (
    <div className="flex h-full flex-col">
      <div className="space-y-2.5 border-b border-paper-line p-3">
        <div className="relative">
          <Search className="pointer-events-none absolute left-2.5 top-2.5 h-4 w-4 text-ink-faint" aria-hidden />
          <input className="input pl-8" placeholder="Search name, phone, company" value={q} onChange={(e) => setQ(e.target.value)} aria-label="Search conversations" />
        </div>
        <div className="flex gap-1 overflow-x-auto" role="tablist" aria-label="Filter conversations">
          {FILTERS.map((f) => (
            <button
              key={f.key}
              role="tab"
              aria-selected={filter === f.key}
              onClick={() => setFilter(f.key)}
              className={`whitespace-nowrap rounded px-2 py-1 text-[12px] transition-colors ${
                filter === f.key ? "bg-ink text-white" : "text-ink-soft hover:bg-paper-sunk"
              }`}
            >
              {f.label}
            </button>
          ))}
        </div>
      </div>
      <ul className="min-h-0 flex-1 overflow-y-auto" aria-label="Conversations">
        {isLoading && <PageLoader />}
        {data?.length === 0 && (
          <Empty icon={<MessagesSquare className="h-6 w-6" />} title={filter === "attention" ? "Nothing waiting on you" : "No conversations yet"}>
            {filter === "all" && "When someone messages your WhatsApp number, the chat shows up here."}
          </Empty>
        )}
        {data?.map((c) => (
          <li key={c.id}>
            <Link
              to={`/inbox/${c.id}`}
              aria-current={c.id === activeId ? "page" : undefined}
              className={`flex gap-3 border-b border-paper-line px-3 py-3 transition-colors ${
                c.id === activeId ? "bg-teal-50" : "hover:bg-paper"
              } ${c.needs_attention ? "border-l-2 border-l-amber-500" : "border-l-2 border-l-transparent"}`}
            >
              <Avatar name={c.contact_name} tone={c.needs_attention ? "attention" : "neutral"} />
              <div className="min-w-0 flex-1">
                <div className="flex items-baseline justify-between gap-2">
                  <p className={`truncate text-[13.5px] ${c.unread_count ? "font-semibold" : "font-medium"}`}>{c.contact_name}</p>
                  <span className="num shrink-0 text-2xs text-ink-mute">{relative(c.last_message_at)}</span>
                </div>
                <p className="truncate text-[12.5px] text-ink-mute">{c.last_message_preview}</p>
                <div className="mt-1.5 flex items-center gap-1.5">
                  {c.needs_attention ? (
                    <span className="inline-flex h-5 items-center gap-1 rounded bg-amber-50 px-1.5 text-2xs font-medium text-amber-700">
                      <AlertTriangle className="h-3 w-3" aria-hidden /> Waiting for team
                    </span>
                  ) : (
                    <ModeBadge mode={c.mode} />
                  )}
                  <StageBadge stage={c.stage} />
                  {c.unread_count > 0 && <span className="num ml-auto rounded-full bg-teal-600 px-1.5 text-2xs text-white">{c.unread_count}</span>}
                </div>
              </div>
            </Link>
          </li>
        ))}
      </ul>
    </div>
  );
}

function ModeSwitch({ conv }: { conv: ConversationDetail }) {
  const qc = useQueryClient();
  const m = useMutation({
    mutationFn: (mode: Mode) => post(`/api/conversations/${conv.id}/mode`, { mode }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["conversations"] }),
  });
  const options: { mode: Mode; label: string; icon: typeof Bot }[] = [
    { mode: "bot", label: "AI replies", icon: Bot },
    { mode: "human", label: "I'll reply", icon: UserRound },
  ];
  return (
    <div className="inline-flex rounded border border-paper-line bg-paper p-0.5" role="radiogroup" aria-label="Who replies to this chat">
      {options.map(({ mode, label, icon: Icon }) => {
        const active = conv.mode === mode;
        return (
          <button
            key={mode}
            role="radio"
            aria-checked={active}
            disabled={m.isPending}
            onClick={() => !active && m.mutate(mode)}
            className={`inline-flex h-7 items-center gap-1.5 rounded-[4px] px-2.5 text-[12px] font-medium transition-colors ${
              active ? (mode === "bot" ? "bg-agent-500 text-white" : "bg-teal-600 text-white") : "text-ink-soft hover:text-ink"
            }`}
          >
            <Icon className="h-3.5 w-3.5" aria-hidden />
            {label}
          </button>
        );
      })}
    </div>
  );
}

function Composer({ conv }: { conv: ConversationDetail }) {
  const qc = useQueryClient();
  const [text, setText] = useState("");
  const [template, setTemplate] = useState("");
  const [params, setParams] = useState("");
  const send = useMutation({
    mutationFn: () => post(`/api/conversations/${conv.id}/messages`, { body: text }),
    onSuccess: () => {
      setText("");
      qc.invalidateQueries({ queryKey: ["conversations"] });
    },
  });
  const sendTemplate = useMutation({
    mutationFn: () =>
      post(`/api/conversations/${conv.id}/template`, {
        template_name: template.trim(),
        body_params: params.split("|").map((p) => p.trim()).filter(Boolean),
      }),
    onSuccess: () => {
      setTemplate("");
      setParams("");
      qc.invalidateQueries({ queryKey: ["conversations"] });
    },
  });

  if (!conv.window_open) {
    return (
      <div className="border-t border-paper-line bg-paper-raised p-3">
        <p className="mb-2 text-[12.5px] text-ink-mute">
          The 24-hour reply window has closed. WhatsApp only allows an approved template until the client writes again.
        </p>
        <form
          className="flex flex-wrap gap-2"
          onSubmit={(e) => {
            e.preventDefault();
            sendTemplate.mutate();
          }}
        >
          <input className="input w-48 flex-none" placeholder="template_name" value={template} onChange={(e) => setTemplate(e.target.value)} aria-label="Template name" />
          <input className="input min-w-[160px] flex-1" placeholder="Variables, separated by |" value={params} onChange={(e) => setParams(e.target.value)} aria-label="Template variables" />
          <button className="btn-primary" disabled={!template.trim() || sendTemplate.isPending}>
            Send template
          </button>
        </form>
        <div className="mt-2">
          <ErrorNote error={sendTemplate.error} />
        </div>
      </div>
    );
  }

  const submit = (e?: FormEvent) => {
    e?.preventDefault();
    if (text.trim() && !send.isPending) send.mutate();
  };
  const onKey = (e: KeyboardEvent<HTMLTextAreaElement>) => {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      submit();
    }
  };

  return (
    <form onSubmit={submit} className="border-t border-paper-line bg-paper-raised p-3">
      {conv.mode === "bot" && <p className="mb-1.5 text-2xs text-ink-mute">Sending a message pauses the AI for this chat. You can hand it back any time.</p>}
      <div className="flex items-end gap-2">
        <textarea
          className="input max-h-40 min-h-[40px] flex-1 resize-none"
          rows={1}
          placeholder={conv.is_test ? "This is a test chat. Use Test the agent to talk as the client." : "Reply on WhatsApp…  (Enter to send, Shift+Enter for new line)"}
          value={text}
          onChange={(e) => setText(e.target.value)}
          onKeyDown={onKey}
          aria-label="Reply"
        />
        <button className="btn-primary h-10 w-10 px-0" disabled={!text.trim() || send.isPending} aria-label="Send">
          {send.isPending ? <Spinner className="text-white" /> : <Send className="h-4 w-4" />}
        </button>
      </div>
      <div className="mt-2">
        <ErrorNote error={send.error} />
      </div>
    </form>
  );
}

function ContactPanel({ contactId }: { contactId: string }) {
  const qc = useQueryClient();
  const { data } = useQuery({ queryKey: ["contact", contactId], queryFn: () => get<ContactDetail>(`/api/contacts/${contactId}`), refetchInterval: 8000 });
  const stage = useMutation({
    mutationFn: (s: Stage) => patch(`/api/contacts/${contactId}/lead`, { stage: s }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["contact", contactId] });
      qc.invalidateQueries({ queryKey: ["conversations"] });
    },
  });
  if (!data) return <PageLoader />;
  const { contact: c, lead } = data;
  const next = data.appointments.find((a) => (a.status === "scheduled" || a.status === "rescheduled") && new Date(a.end_at) > new Date());
  const rows: [string, string | null | undefined][] = [
    ["Business", c.business_type],
    ["Company", c.company],
    ["Email", c.email],
    ["Website", c.website],
    ["City", c.city],
    ["Found us via", c.source],
  ];

  return (
    <div className="space-y-5 p-4">
      <div className="flex items-center gap-3">
        <Avatar name={c.display_name} size="lg" />
        <div className="min-w-0">
          <p className="truncate font-semibold">{c.display_name}</p>
          <p className="num text-[12px] text-ink-mute">{phone(c.wa_phone)}</p>
        </div>
      </div>

      {lead && (
        <div className="space-y-2">
          <label className="label" htmlFor="stage">
            Stage
          </label>
          <select id="stage" className="input" value={lead.stage} onChange={(e) => stage.mutate(e.target.value as Stage)} disabled={stage.isPending}>
            {STAGES.map((s) => (
              <option key={s.value} value={s.value}>
                {s.label}
              </option>
            ))}
          </select>
          <div className="flex items-center justify-between pt-1">
            <span className="text-2xs text-ink-mute">Lead score</span>
            <Score value={lead.score} />
          </div>
        </div>
      )}

      {next && (
        <div className="rounded border border-teal-100 bg-teal-50 p-3">
          <p className="flex items-center gap-1.5 text-[12px] font-medium text-teal-700">
            <CalendarClock className="h-3.5 w-3.5" aria-hidden /> Next meeting
          </p>
          <p className="mt-0.5 text-[13px]">{dateTime(next.start_at)}</p>
          {next.meet_link && (
            <a href={next.meet_link} target="_blank" rel="noreferrer" className="mt-1 inline-flex items-center gap-1 text-[12px] text-teal-700 underline-offset-2 hover:underline">
              Join link <ExternalLink className="h-3 w-3" aria-hidden />
            </a>
          )}
        </div>
      )}

      {lead && (lead.services.length > 0 || lead.requirement_summary) && (
        <div>
          <p className="eyebrow mb-1.5">What they need</p>
          {lead.services.length > 0 && (
            <div className="mb-2 flex flex-wrap gap-1">
              {lead.services.map((s) => (
                <span key={s} className="rounded bg-paper-sunk px-1.5 py-0.5 text-2xs text-ink-soft">
                  {s}
                </span>
              ))}
            </div>
          )}
          {lead.requirement_summary && <p className="text-[13px] text-ink-soft">{lead.requirement_summary}</p>}
          {lead.main_goal && (
            <p className="mt-1.5 text-[13px] text-ink-soft">
              <span className="text-ink-mute">Goal: </span>
              {lead.main_goal}
            </p>
          )}
          {lead.budget_context && (
            <p className="mt-1.5 text-[13px] text-ink-soft">
              <span className="text-ink-mute">Budget: </span>
              {lead.budget_context}
            </p>
          )}
          {lead.timeline && (
            <p className="mt-1.5 text-[13px] text-ink-soft">
              <span className="text-ink-mute">Timeline: </span>
              {lead.timeline}
            </p>
          )}
        </div>
      )}

      <dl className="space-y-1.5 text-[13px]">
        {rows
          .filter(([, v]) => v)
          .map(([k, v]) => (
            <div key={k} className="flex gap-2">
              <dt className="w-24 shrink-0 text-ink-mute">{k}</dt>
              <dd className="min-w-0 break-words">{v}</dd>
            </div>
          ))}
      </dl>

      <Link to={`/contacts/${c.id}`} className="btn-secondary w-full">
        Full profile, notes & history
      </Link>
    </div>
  );
}

function ConversationView({ id }: { id: string }) {
  const qc = useQueryClient();
  const navigate = useNavigate();
  const agentName = useAgentName();
  const { data: conv, isLoading, error } = useQuery({
    queryKey: ["conversation", id],
    queryFn: () => get<ConversationDetail>(`/api/conversations/${id}`),
    refetchInterval: 3000,
  });
  const resolve = useMutation({
    mutationFn: () => post(`/api/conversations/${id}/resolve`),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["conversations"] }),
  });

  const unread = conv?.unread_count ?? 0;
  useEffect(() => {
    if (unread > 0) post(`/api/conversations/${id}/read`).then(() => qc.invalidateQueries({ queryKey: ["conversations"] }));
  }, [id, unread, qc]);

  const windowNote = useMemo(() => {
    if (!conv?.window_expires_at || conv.is_test) return null;
    const hours = (new Date(conv.window_expires_at).getTime() - Date.now()) / 3_600_000;
    return hours > 0 && hours < 4 ? `Reply window closes in ${Math.max(1, Math.round(hours * 60)) < 60 ? `${Math.round(hours * 60)} min` : `${Math.round(hours)} h`}` : null;
  }, [conv?.window_expires_at, conv?.is_test]);

  if (isLoading) return <PageLoader />;
  if (error || !conv) return <div className="p-6"><ErrorNote error={error ?? "Conversation not found"} /></div>;

  return (
    <div className="flex h-full min-w-0">
      <section className="flex min-w-0 flex-1 flex-col" aria-label={`Chat with ${conv.contact_name}`}>
        <header className="flex flex-wrap items-center gap-3 border-b border-paper-line bg-paper-raised px-4 py-2.5">
          <button className="btn-ghost btn-sm lg:hidden" onClick={() => navigate("/inbox")} aria-label="Back to conversations">
            <ArrowLeft className="h-4 w-4" />
          </button>
          <div className="min-w-0 flex-1">
            <Link to={`/contacts/${conv.contact_id}`} className="block truncate font-semibold hover:underline">
              {conv.contact_name}
            </Link>
            <p className="num text-2xs text-ink-mute">
              {phone(conv.wa_phone)}
              {windowNote && <span className="ml-2 text-amber-700">· {windowNote}</span>}
            </p>
          </div>
          <ModeSwitch conv={conv} />
        </header>

        {conv.needs_attention && (
          <div className="flex flex-wrap items-center gap-3 border-b border-amber-100 bg-amber-50 px-4 py-2.5" role="status">
            <AlertTriangle className="h-4 w-4 shrink-0 text-amber-700" aria-hidden />
            <p className="min-w-0 flex-1 text-[13px] text-amber-700">
              <span className="font-medium">Waiting for team:</span> {conv.handoff_reason ?? "The agent asked a human to step in."}
            </p>
            <button className="btn-secondary btn-sm" onClick={() => resolve.mutate()} disabled={resolve.isPending}>
              Mark handled
            </button>
          </div>
        )}

        <div className="min-h-0 flex-1 overflow-y-auto bg-paper">
          <Thread messages={conv.messages} agentName={agentName} />
        </div>
        <Composer conv={conv} />
      </section>

      <aside className="hidden w-[300px] shrink-0 overflow-y-auto border-l border-paper-line bg-paper-raised xl:block" aria-label="Client details">
        <ContactPanel contactId={conv.contact_id} />
      </aside>
    </div>
  );
}

export default function Inbox() {
  const { conversationId } = useParams();
  return (
    <div className="flex h-full">
      <div className={`w-full shrink-0 border-r border-paper-line bg-paper-raised lg:block lg:w-[340px] ${conversationId ? "hidden" : "block"}`}>
        <ConversationList activeId={conversationId} />
      </div>
      <div className={`min-w-0 flex-1 ${conversationId ? "block" : "hidden lg:block"}`}>
        {conversationId ? (
          <ConversationView key={conversationId} id={conversationId} />
        ) : (
          <Empty icon={<MessagesSquare className="h-7 w-7" />} title="Pick a conversation">
            Chats waiting for the team are pinned to the top with an amber marker.
          </Empty>
        )}
      </div>
    </div>
  );
}
