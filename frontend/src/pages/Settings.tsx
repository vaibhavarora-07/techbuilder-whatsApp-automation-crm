import { useEffect, useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { CheckCircle2, CircleDashed, Plus, X } from "lucide-react";
import { put } from "../api/client";
import type { SettingsResponse, SettingsValues, WorkingHours } from "../api/types";
import { ErrorNote, Field, PageHeader, PageLoader, Toggle } from "../components/ui";
import { useSettings } from "../lib/hooks";

const DAYS: { key: keyof WorkingHours; label: string }[] = [
  { key: "mon", label: "Monday" },
  { key: "tue", label: "Tuesday" },
  { key: "wed", label: "Wednesday" },
  { key: "thu", label: "Thursday" },
  { key: "fri", label: "Friday" },
  { key: "sat", label: "Saturday" },
  { key: "sun", label: "Sunday" },
];

const INTEGRATIONS: { key: string; label: string; hint: string }[] = [
  { key: "whatsapp", label: "WhatsApp Cloud API", hint: "WHATSAPP_PHONE_NUMBER_ID + WHATSAPP_ACCESS_TOKEN" },
  { key: "whatsapp_signature", label: "Webhook signature check", hint: "WHATSAPP_APP_SECRET" },
  { key: "ai", label: "AI agent", hint: "LLM_PROVIDER + LLM_API_KEY (free: Gemini, Groq)" },
  { key: "google_calendar", label: "Google Calendar + Meet links", hint: "GOOGLE_CLIENT_ID / SECRET / REFRESH_TOKEN" },
  { key: "reminder_templates", label: "Meeting reminders", hint: "TEMPLATE_REMINDER_24H / _1H (approved templates)" },
  { key: "email_alerts", label: "Email alerts to the team", hint: "SMTP_* + TEAM_ALERT_EMAILS" },
];

function NumberField({ label, value, onChange, hint, min = 0, max = 1000 }: { label: string; value: number; onChange: (v: number) => void; hint?: string; min?: number; max?: number }) {
  const id = label.replace(/\W+/g, "-").toLowerCase();
  return (
    <Field label={label} hint={hint} htmlFor={id}>
      <input id={id} type="number" min={min} max={max} className="input num" value={value} onChange={(e) => onChange(Number(e.target.value))} />
    </Field>
  );
}

export default function SettingsPage() {
  const qc = useQueryClient();
  const { data, isLoading } = useSettings();
  const [v, setV] = useState<SettingsValues | null>(null);
  const [saved, setSaved] = useState(false);
  useEffect(() => {
    if (data) setV(data.values);
  }, [data]);

  const save = useMutation({
    mutationFn: () => put<SettingsResponse>("/api/settings", { values: v }),
    onSuccess: (res) => {
      qc.setQueryData(["settings"], res);
      setSaved(true);
      setTimeout(() => setSaved(false), 2500);
    },
  });

  if (isLoading || !v || !data) return <PageLoader />;
  const set = <K extends keyof SettingsValues>(key: K, value: SettingsValues[K]) => setV({ ...v, [key]: value });
  const setDay = (day: keyof WorkingHours, ranges: [string, string][]) => set("working_hours", { ...v.working_hours, [day]: ranges });

  return (
    <div>
      <PageHeader
        title="Settings"
        description="How the agent introduces itself and when meetings can be booked."
        actions={
          <>
            {saved && <span className="text-[12.5px] text-teal-700">Saved</span>}
            <button className="btn-primary" onClick={() => save.mutate()} disabled={save.isPending}>
              Save settings
            </button>
          </>
        }
      />
      <div className="grid gap-6 p-5 md:p-8 xl:grid-cols-[1fr_340px]">
        <div className="space-y-6">
          <ErrorNote error={save.error} />

          <section className="card p-5">
            <div className="flex items-start justify-between gap-4">
              <div>
                <h2 className="text-[15px] font-semibold">WhatsApp agent</h2>
                <p className="mt-0.5 text-[13px] text-ink-mute">When off, every new message waits in the inbox for the team.</p>
              </div>
              <Toggle checked={v.bot_enabled} onChange={(x) => set("bot_enabled", x)} label="Agent replies automatically" />
            </div>
            <div className="mt-4 grid gap-3 sm:grid-cols-2">
              <Field label="Agent name" hint="How it introduces itself, e.g. Riya from TechBuilder." htmlFor="agent_name">
                <input id="agent_name" className="input" value={v.agent_name} onChange={(e) => set("agent_name", e.target.value)} />
              </Field>
              <Field label="Company name" htmlFor="company_name">
                <input id="company_name" className="input" value={v.company_name} onChange={(e) => set("company_name", e.target.value)} />
              </Field>
            </div>
            <div className="mt-3">
              <Field label="Extra instructions" hint="Tone or rules on top of the knowledge base, e.g. “Always reply in Hinglish if the client does.”" htmlFor="extra">
                <textarea id="extra" rows={3} className="input" value={v.extra_instructions} onChange={(e) => set("extra_instructions", e.target.value)} />
              </Field>
            </div>
          </section>

          <section className="card p-5">
            <h2 className="text-[15px] font-semibold">Meeting</h2>
            <div className="mt-4 grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
              <Field label="Meeting name" htmlFor="meeting_name">
                <input id="meeting_name" className="input" value={v.meeting_name} onChange={(e) => set("meeting_name", e.target.value)} />
              </Field>
              <NumberField label="Length (minutes)" value={v.meeting_duration_minutes} onChange={(x) => set("meeting_duration_minutes", x)} min={10} max={240} />
              <NumberField label="Buffer between meetings (min)" value={v.meeting_buffer_minutes} onChange={(x) => set("meeting_buffer_minutes", x)} max={120} />
              <NumberField label="Minimum notice (hours)" value={v.min_notice_hours} onChange={(x) => set("min_notice_hours", x)} max={168} />
              <NumberField label="Book up to (days ahead)" value={v.booking_window_days} onChange={(x) => set("booking_window_days", x)} min={1} max={90} />
              <NumberField label="Max meetings per day" value={v.max_meetings_per_day} onChange={(x) => set("max_meetings_per_day", x)} min={1} max={30} />
              <NumberField label="Slots offered at once" value={v.slots_to_offer} onChange={(x) => set("slots_to_offer", x)} min={1} max={6} hint="3 or fewer show as buttons; more as a list." />
              <div className="sm:col-span-2">
                <Field label="Default meeting link" hint="Used when Google Calendar isn't connected (e.g. your permanent Meet or Zoom room)." htmlFor="meeting_link">
                  <input id="meeting_link" className="input" placeholder="https://meet.google.com/abc-defg-hij" value={v.meeting_link} onChange={(e) => set("meeting_link", e.target.value)} />
                </Field>
              </div>
            </div>
          </section>

          <section className="card p-5">
            <h2 className="text-[15px] font-semibold">Working hours</h2>
            <p className="mt-0.5 text-[13px] text-ink-mute">The agent only offers slots inside these hours ({v.timezone}).</p>
            <ul className="mt-4 divide-y divide-paper-line">
              {DAYS.map(({ key, label }) => {
                const ranges = v.working_hours[key] ?? [];
                const open = ranges.length > 0;
                return (
                  <li key={key} className="flex flex-wrap items-center gap-3 py-2.5">
                    <span className="w-28 text-[13px]">{label}</span>
                    <Toggle checked={open} onChange={(on) => setDay(key, on ? [["10:00", "19:00"]] : [])} label={`${label} open`} />
                    {!open && <span className="text-[12.5px] text-ink-mute">Closed</span>}
                    <div className="flex flex-wrap gap-2">
                      {ranges.map(([from, to], i) => (
                        <span key={i} className="inline-flex items-center gap-1">
                          <input type="time" className="input num h-8 w-[132px]" value={from} aria-label={`${label} from`} onChange={(e) => setDay(key, ranges.map((r, j) => (j === i ? [e.target.value, r[1]] : r)))} />
                          <span className="text-ink-mute">–</span>
                          <input type="time" className="input num h-8 w-[132px]" value={to} aria-label={`${label} to`} onChange={(e) => setDay(key, ranges.map((r, j) => (j === i ? [r[0], e.target.value] : r)))} />
                          {ranges.length > 1 && (
                            <button className="btn-ghost btn-sm" onClick={() => setDay(key, ranges.filter((_, j) => j !== i))} aria-label="Remove time range">
                              <X className="h-3.5 w-3.5" />
                            </button>
                          )}
                        </span>
                      ))}
                      {open && (
                        <button className="btn-ghost btn-sm" onClick={() => setDay(key, [...ranges, ["14:00", "18:00"]])} aria-label={`Add another range on ${label}`}>
                          <Plus className="h-3.5 w-3.5" /> Split
                        </button>
                      )}
                    </div>
                  </li>
                );
              })}
            </ul>
          </section>
        </div>

        <aside className="card self-start p-5">
          <h2 className="text-[15px] font-semibold">Connections</h2>
          <p className="mt-0.5 text-[12.5px] text-ink-mute">Set in backend/.env on the server. See the README for each.</p>
          <ul className="mt-4 space-y-3">
            {INTEGRATIONS.map((i) => {
              const ok = data.integrations[i.key];
              return (
                <li key={i.key} className="flex gap-2.5">
                  {ok ? <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-teal-600" aria-label="Connected" /> : <CircleDashed className="mt-0.5 h-4 w-4 shrink-0 text-ink-faint" aria-label="Not connected" />}
                  <div>
                    <p className="text-[13px]">{i.label}</p>
                    <p className="font-mono text-[10.5px] text-ink-mute">{i.hint}</p>
                  </div>
                </li>
              );
            })}
          </ul>
        </aside>
      </div>
    </div>
  );
}
