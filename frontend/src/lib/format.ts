import type { AppointmentStatus, Stage } from "../api/types";

const TZ = "Asia/Kolkata";

export const STAGES: { value: Stage; label: string }[] = [
  { value: "new", label: "New" },
  { value: "engaged", label: "Engaged" },
  { value: "qualified", label: "Qualified" },
  { value: "meeting_booked", label: "Meeting booked" },
  { value: "meeting_done", label: "Meeting done" },
  { value: "proposal_sent", label: "Proposal sent" },
  { value: "won", label: "Won" },
  { value: "lost", label: "Lost" },
  { value: "nurture", label: "Nurture" },
];

export const stageLabel = (s: Stage | null | undefined) => STAGES.find((x) => x.value === s)?.label ?? "—";

export const APPOINTMENT_LABELS: Record<AppointmentStatus, string> = {
  scheduled: "Scheduled",
  rescheduled: "Rescheduled",
  completed: "Completed",
  cancelled: "Cancelled",
  no_show: "No-show",
};

export function phone(wa: string) {
  if (wa.startsWith("test")) return "Playground";
  if (wa.startsWith("91") && wa.length === 12) return `+91 ${wa.slice(2, 7)} ${wa.slice(7)}`;
  return `+${wa}`;
}

export function dateTime(iso: string | null | undefined) {
  if (!iso) return "—";
  return new Intl.DateTimeFormat("en-IN", { timeZone: TZ, day: "numeric", month: "short", hour: "numeric", minute: "2-digit" }).format(new Date(iso));
}

export function dayLabel(iso: string) {
  const d = new Date(iso);
  const fmt = (x: Date) => new Intl.DateTimeFormat("en-CA", { timeZone: TZ }).format(x);
  const today = new Date();
  const tomorrow = new Date(Date.now() + 86400000);
  if (fmt(d) === fmt(today)) return "Today";
  if (fmt(d) === fmt(tomorrow)) return "Tomorrow";
  return new Intl.DateTimeFormat("en-IN", { timeZone: TZ, weekday: "long", day: "numeric", month: "long" }).format(d);
}

export function time(iso: string) {
  return new Intl.DateTimeFormat("en-IN", { timeZone: TZ, hour: "numeric", minute: "2-digit" }).format(new Date(iso));
}

export function relative(iso: string | null | undefined) {
  if (!iso) return "";
  const diff = (Date.now() - new Date(iso).getTime()) / 1000;
  if (diff < 45) return "now";
  if (diff < 3600) return `${Math.round(diff / 60)}m`;
  if (diff < 86400) return `${Math.round(diff / 3600)}h`;
  if (diff < 86400 * 7) return `${Math.round(diff / 86400)}d`;
  return new Intl.DateTimeFormat("en-IN", { timeZone: TZ, day: "numeric", month: "short" }).format(new Date(iso));
}

/** Convert an ISO instant to the value a <input type="datetime-local"> expects, in IST. */
export function toLocalInput(iso: string) {
  const parts = new Intl.DateTimeFormat("en-CA", {
    timeZone: TZ, year: "numeric", month: "2-digit", day: "2-digit", hour: "2-digit", minute: "2-digit", hourCycle: "h23",
  }).formatToParts(new Date(iso));
  const get = (t: string) => parts.find((p) => p.type === t)?.value ?? "00";
  return `${get("year")}-${get("month")}-${get("day")}T${get("hour")}:${get("minute")}`;
}

/** Interpret a datetime-local value as IST and return an ISO string. */
export function fromLocalInput(value: string) {
  return new Date(`${value}:00+05:30`).toISOString();
}

export function initials(name: string) {
  const clean = name.replace(/[^\p{L}\s]/gu, " ").trim();
  if (!clean) return "#";
  const parts = clean.split(/\s+/);
  return ((parts[0]?.[0] ?? "") + (parts.length > 1 ? parts[parts.length - 1][0] : "")).toUpperCase();
}
