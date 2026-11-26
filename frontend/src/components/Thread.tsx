import { useEffect, useRef } from "react";
import { AlertCircle, Bot, Check, CheckCheck, Clock, FileText, Paperclip } from "lucide-react";
import type { Message } from "../api/types";
import { dayLabel, time } from "../lib/format";

function StatusMark({ status, error }: { status: string; error: string | null }) {
  if (status === "failed")
    return (
      <span className="inline-flex items-center gap-0.5 text-danger-700" title={error ?? "Failed"}>
        <AlertCircle className="h-3 w-3" aria-hidden /> Not delivered
      </span>
    );
  if (status === "read") return <CheckCheck className="h-3.5 w-3.5 text-teal-500" aria-label="Read" />;
  if (status === "delivered") return <CheckCheck className="h-3.5 w-3.5" aria-label="Delivered" />;
  if (status === "sent") return <Check className="h-3.5 w-3.5" aria-label="Sent" />;
  if (status === "queued") return <Clock className="h-3 w-3" aria-label="Sending" />;
  if (status === "simulated") return <span title="Test message, not sent to WhatsApp">test</span>;
  return null;
}

function Body({ m, onPick }: { m: Message; onPick?: (id: string, title: string) => void }) {
  if (m.msg_type === "media")
    return (
      <span className="inline-flex items-center gap-1.5 text-ink-soft">
        <Paperclip className="h-3.5 w-3.5" aria-hidden />
        {m.payload?.kind ?? "Attachment"}
        {m.body && <span className="text-ink">: {m.body}</span>}
      </span>
    );
  if (m.msg_type === "reply")
    return (
      <span>
        <span className="mr-1 rounded bg-paper-sunk px-1 text-2xs text-ink-mute">tapped</span>
        {m.body}
      </span>
    );
  if (m.msg_type === "template")
    return (
      <span className="inline-flex items-start gap-1.5">
        <FileText className="mt-0.5 h-3.5 w-3.5 shrink-0 text-ink-mute" aria-hidden />
        <span>{m.body}</span>
      </span>
    );
  return (
    <>
      <span className="whitespace-pre-wrap break-words">{m.body}</span>
      {m.msg_type === "interactive" && m.payload?.options && (
        <span className="mt-2 flex flex-wrap gap-1.5">
          {m.payload.options.map((o) =>
            onPick ? (
              <button
                key={o.id}
                type="button"
                onClick={() => onPick(o.id, o.title)}
                className="rounded border border-agent-500/30 bg-white px-2 py-1 font-mono text-[11.5px] text-agent-700 transition-colors hover:border-agent-500 hover:bg-agent-50 active:bg-agent-100"
              >
                {o.title}
              </button>
            ) : (
              <span key={o.id} className="rounded border border-agent-500/20 bg-white px-2 py-1 font-mono text-[11.5px] text-agent-700">
                {o.title}
              </span>
            ),
          )}
        </span>
      )}
    </>
  );
}

export default function Thread({ messages, agentName = "Agent", onPick, typing }: { messages: Message[]; agentName?: string; onPick?: (id: string, title: string) => void; typing?: boolean }) {
  const endRef = useRef<HTMLDivElement>(null);
  useEffect(() => {
    endRef.current?.scrollIntoView({ block: "end" });
  }, [messages.length, typing]);

  let lastDay = "";
  return (
    <div className="space-y-1.5 px-4 py-5 md:px-8" role="log" aria-live="polite">
      {messages.map((m, i) => {
        const day = dayLabel(m.created_at);
        const showDay = day !== lastDay;
        lastDay = day;
        const prev = messages[i - 1];
        const grouped = prev && prev.sender === m.sender && !showDay && new Date(m.created_at).getTime() - new Date(prev.created_at).getTime() < 5 * 60_000;
        const inbound = m.direction === "inbound";

        return (
          <div key={m.id}>
            {showDay && (
              <div className="my-4 flex items-center gap-3" role="separator">
                <span className="h-px flex-1 bg-paper-line" />
                <span className="eyebrow">{day}</span>
                <span className="h-px flex-1 bg-paper-line" />
              </div>
            )}
            {m.sender === "system" && m.msg_type !== "template" ? (
              <p className="mx-auto max-w-md py-1 text-center text-2xs text-ink-mute">{m.body}</p>
            ) : (
              <div className={`flex ${inbound ? "justify-start" : "justify-end"} ${grouped ? "" : "pt-2"}`}>
                <div className="max-w-[min(78%,560px)]">
                  {!grouped && !inbound && (
                    <p className={`mb-0.5 text-right text-2xs ${m.sender === "bot" ? "text-agent-700" : "text-teal-700"}`}>
                      {m.sender === "bot" ? (
                        <span className="inline-flex items-center gap-1">
                          <Bot className="h-3 w-3" aria-hidden />
                          {agentName} · AI
                        </span>
                      ) : m.sender === "system" ? (
                        "Automated"
                      ) : (
                        m.sender_name ?? "Team"
                      )}
                    </p>
                  )}
                  <div
                    className={`rounded-lg px-3 py-2 text-[13.5px] leading-relaxed ${
                      inbound
                        ? "rounded-tl-sm border border-paper-line bg-paper-raised"
                        : m.sender === "bot"
                          ? "rounded-tr-sm bg-agent-50"
                          : "rounded-tr-sm bg-teal-50"
                    } ${m.status === "failed" ? "ring-1 ring-danger-500/40" : ""}`}
                  >
                    <Body m={m} onPick={onPick} />
                    <span className={`mt-1 flex items-center gap-1 font-mono text-[10.5px] text-ink-mute ${inbound ? "" : "justify-end"}`}>
                      {time(m.created_at)}
                      {!inbound && <StatusMark status={m.status} error={m.error} />}
                    </span>
                  </div>
                </div>
              </div>
            )}
          </div>
        );
      })}
      {typing && (
        <div className="flex justify-end pt-2" aria-label={`${agentName} is typing`}>
          <div className="flex gap-1 rounded-lg rounded-tr-sm bg-agent-50 px-3 py-3">
            {[0, 1, 2].map((i) => (
              <span key={i} className="h-1.5 w-1.5 animate-bounce rounded-full bg-agent-500/60" style={{ animationDelay: `${i * 120}ms` }} />
            ))}
          </div>
        </div>
      )}
      <div ref={endRef} />
    </div>
  );
}
