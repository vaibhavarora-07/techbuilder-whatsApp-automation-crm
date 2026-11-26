import { useState } from "react";
import { Link } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { AlertTriangle, ArrowRight, CalendarDays, CheckCircle2 } from "lucide-react";
import { get } from "../api/client";
import type { DashboardData } from "../api/types";
import { Empty, ErrorNote, PageHeader, PageLoader } from "../components/ui";
import { dayLabel, relative, time } from "../lib/format";
import { useAuth } from "../lib/auth";

const PERIODS = [7, 30, 90];

function Kpi({ label, value, hint, tone }: { label: string; value: string | number; hint?: string; tone?: "attention" }) {
  return (
    <div className={`rounded-lg border p-4 ${tone === "attention" ? "border-amber-100 bg-amber-50" : "border-paper-line bg-paper-raised"}`}>
      <p className={`text-[12px] ${tone === "attention" ? "text-amber-700" : "text-ink-mute"}`}>{label}</p>
      <p className={`num mt-1 text-[28px] font-medium leading-none ${tone === "attention" ? "text-amber-700" : ""}`}>{value}</p>
      {hint && <p className="mt-1.5 text-2xs text-ink-mute">{hint}</p>}
    </div>
  );
}

function Funnel({ steps }: { steps: DashboardData["funnel"] }) {
  const max = Math.max(1, steps[0]?.count ?? 1);
  return (
    <ol className="space-y-2.5">
      {steps.map((s, i) => {
        const prev = steps[i - 1]?.count;
        const conv = prev ? Math.round((s.count / prev) * 100) : null;
        return (
          <li key={s.label} className="grid grid-cols-[120px_1fr_64px] items-center gap-3 text-[13px]">
            <span className="text-ink-soft">{s.label}</span>
            <span className="relative h-6 rounded bg-paper-sunk" aria-hidden>
              <span className="absolute inset-y-0 left-0 rounded bg-teal-600" style={{ width: `${Math.max(2, (s.count / max) * 100)}%`, opacity: 1 - i * 0.14 }} />
            </span>
            <span className="num text-right">
              {s.count}
              {conv !== null && <span className="ml-1 text-2xs text-ink-mute">{conv}%</span>}
            </span>
          </li>
        );
      })}
    </ol>
  );
}

function DailyBars({ daily }: { daily: DashboardData["daily"] }) {
  const max = Math.max(1, ...daily.map((d) => d.contacts));
  const w = 100 / daily.length;
  return (
    <figure>
      <svg viewBox="0 0 100 40" preserveAspectRatio="none" className="h-28 w-full" role="img" aria-label="New conversations and meetings booked per day">
        {daily.map((d, i) => (
          <g key={d.date}>
            <rect x={i * w + w * 0.15} width={w * 0.7} y={40 - (d.contacts / max) * 38} height={(d.contacts / max) * 38} fill="#CDE6E2">
              <title>{`${d.date}: ${d.contacts} new, ${d.meetings} booked`}</title>
            </rect>
            <rect x={i * w + w * 0.15} width={w * 0.7} y={40 - (d.meetings / max) * 38} height={(d.meetings / max) * 38} fill="#0F5F58" />
          </g>
        ))}
      </svg>
      <figcaption className="mt-2 flex gap-4 text-2xs text-ink-mute">
        <span className="inline-flex items-center gap-1.5">
          <span className="h-2 w-2 rounded-sm bg-teal-100" /> New conversations
        </span>
        <span className="inline-flex items-center gap-1.5">
          <span className="h-2 w-2 rounded-sm bg-teal-600" /> Meetings booked
        </span>
      </figcaption>
    </figure>
  );
}

export default function Dashboard() {
  const { user } = useAuth();
  const [days, setDays] = useState(30);
  const { data, isLoading, error } = useQuery({ queryKey: ["dashboard", days], queryFn: () => get<DashboardData>(`/api/dashboard?days=${days}`), refetchInterval: 30000 });

  const hour = Number(new Intl.DateTimeFormat("en-IN", { hour: "numeric", hourCycle: "h23", timeZone: "Asia/Kolkata" }).format(new Date()));
  const greeting = hour < 12 ? "Good morning" : hour < 17 ? "Good afternoon" : "Good evening";

  return (
    <div>
      <PageHeader
        title={`${greeting}, ${user?.name.split(" ")[0] ?? ""}`}
        description="How the WhatsApp agent is turning conversations into meetings."
        actions={
          <div className="inline-flex rounded border border-paper-line bg-paper-raised p-0.5" role="radiogroup" aria-label="Period">
            {PERIODS.map((p) => (
              <button
                key={p}
                role="radio"
                aria-checked={days === p}
                onClick={() => setDays(p)}
                className={`h-7 rounded-[4px] px-2.5 text-[12px] ${days === p ? "bg-ink text-white" : "text-ink-soft hover:text-ink"}`}
              >
                {p} days
              </button>
            ))}
          </div>
        }
      />
      {isLoading && <PageLoader />}
      <div className="p-5 md:p-8">
        <ErrorNote error={error} />
        {data && (
          <div className="space-y-6">
            <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
              <Kpi label="New conversations" value={data.kpis.new_contacts} hint={`${data.kpis.inbound_messages} messages received`} />
              <Kpi label="Meetings booked" value={data.kpis.meetings_booked} hint={`${data.kpis.booking_rate}% of conversations`} />
              <Kpi label="Meetings held" value={data.kpis.meetings_completed} hint={`${data.kpis.no_shows} no-shows`} />
              <Kpi label="Waiting for team" value={data.kpis.needs_attention} hint="Chats the agent handed over" tone={data.kpis.needs_attention ? "attention" : undefined} />
            </div>

            <div className="grid gap-6 lg:grid-cols-[1.4fr_1fr]">
              <section className="card p-5" aria-labelledby="funnel-h">
                <h2 id="funnel-h" className="mb-4 text-[15px] font-semibold">
                  Conversation to client
                </h2>
                <Funnel steps={data.funnel} />
                <div className="mt-6 border-t border-paper-line pt-4">
                  <DailyBars daily={data.daily} />
                </div>
              </section>

              <section className="card flex flex-col" aria-labelledby="attention-h">
                <div className="flex items-center justify-between border-b border-paper-line px-5 py-3.5">
                  <h2 id="attention-h" className="text-[15px] font-semibold">
                    Needs you
                  </h2>
                  <Link to="/inbox" className="inline-flex items-center gap-1 text-[12px] text-teal-700 hover:underline">
                    Inbox <ArrowRight className="h-3 w-3" aria-hidden />
                  </Link>
                </div>
                {data.attention.length === 0 ? (
                  <Empty icon={<CheckCircle2 className="h-6 w-6" />} title="All clear">
                    The agent is handling every open chat.
                  </Empty>
                ) : (
                  <ul className="divide-y divide-paper-line">
                    {data.attention.map((c) => (
                      <li key={c.id}>
                        <Link to={`/inbox/${c.id}`} className="flex gap-3 px-5 py-3 hover:bg-paper">
                          <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-amber-500" aria-hidden />
                          <span className="min-w-0 flex-1">
                            <span className="flex justify-between gap-2">
                              <span className="truncate font-medium">{c.contact_name}</span>
                              <span className="num text-2xs text-ink-mute">{relative(c.last_message_at)}</span>
                            </span>
                            <span className="block truncate text-[12.5px] text-ink-mute">{c.handoff_reason}</span>
                          </span>
                        </Link>
                      </li>
                    ))}
                  </ul>
                )}
              </section>
            </div>

            <div className="grid gap-6 lg:grid-cols-[1.4fr_1fr]">
              <section className="card" aria-labelledby="upcoming-h">
                <div className="flex items-center justify-between border-b border-paper-line px-5 py-3.5">
                  <h2 id="upcoming-h" className="text-[15px] font-semibold">
                    Upcoming meetings
                  </h2>
                  <Link to="/meetings" className="inline-flex items-center gap-1 text-[12px] text-teal-700 hover:underline">
                    All meetings <ArrowRight className="h-3 w-3" aria-hidden />
                  </Link>
                </div>
                {data.upcoming.length === 0 ? (
                  <Empty icon={<CalendarDays className="h-6 w-6" />} title="No meetings scheduled" />
                ) : (
                  <ul className="divide-y divide-paper-line">
                    {data.upcoming.map((a) => (
                      <li key={a.id} className="grid grid-cols-[90px_1fr] gap-3 px-5 py-3">
                        <div className="leading-tight">
                          <p className="num text-[13px] font-medium">{time(a.start_at)}</p>
                          <p className="text-2xs text-ink-mute">{dayLabel(a.start_at)}</p>
                        </div>
                        <Link to={`/contacts/${a.contact_id}`} className="min-w-0 hover:underline">
                          <p className="truncate font-medium">{a.contact_name}</p>
                          <p className="truncate text-[12.5px] text-ink-mute">{a.attendee_email ?? "No email yet"}</p>
                        </Link>
                      </li>
                    ))}
                  </ul>
                )}
              </section>

              <section className="card p-5" aria-labelledby="services-h">
                <h2 id="services-h" className="mb-4 text-[15px] font-semibold">
                  What clients ask for
                </h2>
                {data.top_services.length === 0 ? (
                  <p className="text-[13px] text-ink-mute">Services appear here as the agent learns what each client needs.</p>
                ) : (
                  <ul className="space-y-2.5">
                    {data.top_services.map((s) => (
                      <li key={s.service} className="flex items-center justify-between gap-3 text-[13px]">
                        <span className="min-w-0 truncate text-ink-soft">{s.service}</span>
                        <span className="num shrink-0">{s.count}</span>
                      </li>
                    ))}
                  </ul>
                )}
                <div className="mt-5 border-t border-paper-line pt-4 text-2xs text-ink-mute">
                  <span className="num text-ink">{data.kpis.bot_messages}</span> replies by the agent ·{" "}
                  <span className="num text-ink">{data.kpis.team_messages}</span> by the team
                </div>
              </section>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
