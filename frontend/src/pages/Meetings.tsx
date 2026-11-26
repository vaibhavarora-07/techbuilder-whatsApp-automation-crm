import { useState } from "react";
import { Link } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { CalendarDays, ExternalLink } from "lucide-react";
import { get } from "../api/client";
import type { Appointment } from "../api/types";
import { MeetingActions } from "../components/MeetingControls";
import { Empty, ErrorNote, PageHeader, PageLoader } from "../components/ui";
import { APPOINTMENT_LABELS, dayLabel, phone, time } from "../lib/format";

const STATUS_TONE: Record<string, string> = {
  scheduled: "text-teal-700",
  rescheduled: "text-teal-700",
  completed: "text-ink-mute",
  cancelled: "text-danger-700 line-through",
  no_show: "text-amber-700",
};

export default function Meetings() {
  const [scope, setScope] = useState<"upcoming" | "past">("upcoming");
  const { data, isLoading, error } = useQuery({ queryKey: ["appointments", scope], queryFn: () => get<Appointment[]>(`/api/appointments?scope=${scope}`), refetchInterval: 30000 });

  const groups = new Map<string, Appointment[]>();
  data?.forEach((a) => {
    const key = dayLabel(a.start_at);
    groups.set(key, [...(groups.get(key) ?? []), a]);
  });

  return (
    <div>
      <PageHeader
        title="Meetings"
        description="Discovery and Showcase Meetings booked by the agent or the team. Times are in IST."
        actions={
          <div className="inline-flex rounded border border-paper-line bg-paper-raised p-0.5" role="radiogroup" aria-label="Show">
            {(["upcoming", "past"] as const).map((s) => (
              <button key={s} role="radio" aria-checked={scope === s} onClick={() => setScope(s)} className={`h-7 rounded-[4px] px-2.5 text-[12px] capitalize ${scope === s ? "bg-ink text-white" : "text-ink-soft hover:text-ink"}`}>
                {s}
              </button>
            ))}
          </div>
        }
      />
      <div className="p-5 md:p-8">
        <ErrorNote error={error} />
        {isLoading && <PageLoader />}
        {data?.length === 0 && (
          <Empty icon={<CalendarDays className="h-7 w-7" />} title={scope === "upcoming" ? "Nothing on the calendar yet" : "No past meetings"}>
            {scope === "upcoming" && "When the agent books a meeting on WhatsApp it appears here instantly."}
          </Empty>
        )}
        <div className="space-y-8">
          {[...groups.entries()].map(([day, items]) => (
            <section key={day} aria-labelledby={`d-${day}`}>
              <h2 id={`d-${day}`} className="eyebrow mb-2">
                {day}
              </h2>
              <ul className="card divide-y divide-paper-line">
                {items.map((a) => (
                  <li key={a.id} className="grid gap-3 px-4 py-3.5 sm:grid-cols-[96px_1fr_auto] sm:items-center">
                    <div>
                      <p className="num text-[15px] font-medium">{time(a.start_at)}</p>
                      <p className={`text-2xs ${STATUS_TONE[a.status]}`}>{APPOINTMENT_LABELS[a.status]}</p>
                    </div>
                    <div className="min-w-0">
                      <Link to={`/contacts/${a.contact_id}`} className="font-medium hover:underline">
                        {a.contact_name}
                      </Link>
                      <p className="num truncate text-[12px] text-ink-mute">
                        {a.wa_phone && phone(a.wa_phone)}
                        {a.attendee_email && ` · ${a.attendee_email}`}
                      </p>
                      {a.meet_link && (
                        <a href={a.meet_link} target="_blank" rel="noreferrer" className="mt-0.5 inline-flex items-center gap-1 text-[12px] text-teal-700 hover:underline">
                          Join link <ExternalLink className="h-3 w-3" aria-hidden />
                        </a>
                      )}
                    </div>
                    <MeetingActions appt={a} />
                  </li>
                ))}
              </ul>
            </section>
          ))}
        </div>
      </div>
    </div>
  );
}
