import { useState, type FormEvent } from "react";
import { Link } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { FlaskConical, RotateCcw, Send } from "lucide-react";
import { get, post } from "../api/client";
import type { Message } from "../api/types";
import Thread from "../components/Thread";
import { Empty, ErrorNote, PageHeader, Spinner } from "../components/ui";
import { useAgentName, useSettings } from "../lib/hooks";

interface PlaygroundState {
  contact_id: string;
  messages: Message[];
  events?: string[];
  usage?: Record<string, number>;
}

const STARTERS = [
  "hi need website for my gym in indore",
  "How much does a mobile app cost?",
  "Can you build a WhatsApp bot for my restaurant?",
  "Are you a real person?",
  "Write my college assignment on AI",
];

export default function Playground() {
  const qc = useQueryClient();
  const agentName = useAgentName();
  const settings = useSettings();
  const [text, setText] = useState("");
  const [events, setEvents] = useState<string[]>([]);
  const [pending, setPending] = useState<Message | null>(null);
  const { data } = useQuery({ queryKey: ["playground"], queryFn: () => get<PlaygroundState>("/api/playground") });

  const send = useMutation({
    mutationFn: (body: { text?: string; reply_id?: string; reply_title?: string }) => post<PlaygroundState>("/api/playground", body),
    onMutate: (body) => {
      setPending({
        id: "pending", direction: "inbound", sender: "contact", sender_user_id: null, sender_name: null,
        msg_type: body.reply_id ? "reply" : "text", body: body.reply_title ?? body.text ?? "", payload: null,
        status: "received", error: null, created_at: new Date().toISOString(),
      });
      setText("");
    },
    onSuccess: (res) => {
      qc.setQueryData(["playground"], res);
      setEvents(res.events ?? []);
    },
    onSettled: () => setPending(null),
  });
  const reset = useMutation({
    mutationFn: () => post("/api/playground/reset"),
    onSuccess: () => {
      setEvents([]);
      qc.invalidateQueries({ queryKey: ["playground"] });
    },
  });

  const submit = (e: FormEvent) => {
    e.preventDefault();
    if (text.trim() && !send.isPending) send.mutate({ text: text.trim() });
  };
  const messages = [...(data?.messages ?? []), ...(pending ? [pending] : [])];
  const aiReady = settings.data?.integrations.ai;

  return (
    <div className="flex h-full flex-col">
      <PageHeader
        title="Test the agent"
        description={
          <>
            Chat as if you were a client. This uses the live agent, your knowledge base and real availability. Nothing is sent on WhatsApp, but bookings made here are
            real test meetings, so use Reset when you're done.
          </>
        }
        actions={
          <>
            {data?.contact_id && (
              <Link to={`/contacts/${data.contact_id}`} className="btn-secondary">
                See what the CRM captured
              </Link>
            )}
            <button className="btn-secondary" onClick={() => reset.mutate()} disabled={reset.isPending}>
              <RotateCcw className="h-4 w-4" aria-hidden /> Reset
            </button>
          </>
        }
      />
      {settings.data && !aiReady && (
        <p className="mx-5 mt-4 rounded border border-amber-100 bg-amber-50 px-3 py-2 text-[13px] text-amber-700 md:mx-8">
          No AI key is set on the server, so the agent only sends its fallback message. Set LLM_PROVIDER=gemini and LLM_API_KEY (free from Google AI Studio), then restart.
        </p>
      )}
      <div className="flex min-h-0 flex-1">
        <section className="flex min-w-0 flex-1 flex-col">
          <div className="min-h-0 flex-1 overflow-y-auto bg-paper">
            {messages.length === 0 ? (
              <Empty icon={<FlaskConical className="h-7 w-7" />} title={`Say hi to ${agentName}`}>
                <span className="mt-3 flex flex-wrap justify-center gap-1.5">
                  {STARTERS.map((s) => (
                    <button key={s} className="rounded border border-paper-line bg-paper-raised px-2.5 py-1 text-[12.5px] text-ink-soft hover:border-teal-500 hover:text-ink" onClick={() => send.mutate({ text: s })}>
                      {s}
                    </button>
                  ))}
                </span>
              </Empty>
            ) : (
              <Thread messages={messages} agentName={agentName} typing={send.isPending} onPick={(id, title) => !send.isPending && send.mutate({ reply_id: id, reply_title: title })} />
            )}
          </div>
          <form onSubmit={submit} className="border-t border-paper-line bg-paper-raised p-3">
            <div className="flex gap-2">
              <input className="input h-10 flex-1" placeholder="Message as the client…" value={text} onChange={(e) => setText(e.target.value)} aria-label="Message as the client" />
              <button className="btn-primary h-10 w-10 px-0" disabled={!text.trim() || send.isPending} aria-label="Send">
                {send.isPending ? <Spinner className="text-white" /> : <Send className="h-4 w-4" />}
              </button>
            </div>
            <div className="mt-2">
              <ErrorNote error={send.error} />
            </div>
          </form>
        </section>
        <aside className="hidden w-[280px] shrink-0 overflow-y-auto border-l border-paper-line bg-paper-raised p-4 lg:block" aria-label="Agent actions">
          <p className="eyebrow mb-2">What the agent did last turn</p>
          {events.length === 0 ? (
            <p className="text-[12.5px] text-ink-mute">Tool calls (saving details, finding slots, booking, handing off) show up here.</p>
          ) : (
            <ul className="space-y-1.5">
              {events.map((e, i) => (
                <li key={i} className="rounded bg-agent-50 px-2 py-1.5 font-mono text-[11.5px] text-agent-700">
                  {e}
                </li>
              ))}
            </ul>
          )}
        </aside>
      </div>
    </div>
  );
}
