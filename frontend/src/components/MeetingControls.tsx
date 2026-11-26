import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { get, patch, post } from "../api/client";
import type { Appointment, AppointmentStatus, Slot } from "../api/types";
import { fromLocalInput, toLocalInput } from "../lib/format";
import { ErrorNote, Field, Modal, Spinner } from "./ui";

function useInvalidateMeetings() {
  const qc = useQueryClient();
  return () => {
    for (const key of ["appointments", "contact", "dashboard", "contacts", "pipeline", "conversation"]) qc.invalidateQueries({ queryKey: [key] });
  };
}

function SlotPicker({ value, onChange, excludeId }: { value: string; onChange: (iso: string) => void; excludeId?: string }) {
  const { data, isLoading } = useQuery({
    queryKey: ["slots", excludeId],
    queryFn: () => get<Slot[]>(`/api/appointments/slots${excludeId ? `?exclude_appointment_id=${excludeId}` : ""}`),
  });
  return (
    <div>
      <p className="label">Open slots (from your working hours)</p>
      {isLoading ? (
        <Spinner />
      ) : (
        <div className="flex max-h-36 flex-wrap gap-1.5 overflow-y-auto">
          {data?.slice(0, 24).map((s) => (
            <button
              type="button"
              key={s.start_at}
              onClick={() => onChange(toLocalInput(s.start_at))}
              className={`rounded border px-2 py-1 font-mono text-[11.5px] transition-colors ${
                value === toLocalInput(s.start_at) ? "border-teal-600 bg-teal-600 text-white" : "border-paper-line bg-paper-raised hover:border-teal-500"
              }`}
            >
              {s.label}
            </button>
          ))}
          {data?.length === 0 && <p className="text-[12px] text-ink-mute">No open slots. Pick any time below.</p>}
        </div>
      )}
    </div>
  );
}

export function BookMeetingModal({ contactId, open, onClose }: { contactId: string; open: boolean; onClose: () => void }) {
  const invalidate = useInvalidateMeetings();
  const [when, setWhen] = useState("");
  const [link, setLink] = useState("");
  const [notify, setNotify] = useState(true);
  const [warning, setWarning] = useState<string | null>(null);
  const m = useMutation({
    mutationFn: () => post<{ warning: string | null }>("/api/appointments", { contact_id: contactId, start_at: fromLocalInput(when), meet_link: link || null, notify_client: notify }),
    onSuccess: (r) => {
      invalidate();
      if (r.warning) setWarning(r.warning);
      else onClose();
    },
  });
  return (
    <Modal
      open={open}
      onClose={onClose}
      title="Book a meeting"
      footer={
        <>
          <button className="btn-secondary" onClick={onClose}>
            {warning ? "Done" : "Cancel"}
          </button>
          {!warning && (
            <button className="btn-primary" disabled={!when || m.isPending} onClick={() => m.mutate()}>
              Book meeting
            </button>
          )}
        </>
      }
    >
      {warning ? (
        <p className="rounded bg-amber-50 px-3 py-2 text-[13px] text-amber-700">Booked. {warning}</p>
      ) : (
        <>
          <SlotPicker value={when} onChange={setWhen} />
          <Field label="Date and time (IST)" htmlFor="when">
            <input id="when" type="datetime-local" className="input" value={when} onChange={(e) => setWhen(e.target.value)} />
          </Field>
          <Field label="Meeting link" hint="Leave empty to use the default link from Settings, or the Google Meet link if Calendar is connected." htmlFor="link">
            <input id="link" className="input" placeholder="https://meet.google.com/…" value={link} onChange={(e) => setLink(e.target.value)} />
          </Field>
          <label className="flex items-center gap-2 text-[13px]">
            <input type="checkbox" checked={notify} onChange={(e) => setNotify(e.target.checked)} /> Tell the client on WhatsApp
          </label>
          <ErrorNote error={m.error} />
        </>
      )}
    </Modal>
  );
}

export function RescheduleModal({ appt, open, onClose }: { appt: Appointment; open: boolean; onClose: () => void }) {
  const invalidate = useInvalidateMeetings();
  const [when, setWhen] = useState(toLocalInput(appt.start_at));
  const [link, setLink] = useState(appt.meet_link ?? "");
  const [notify, setNotify] = useState(true);
  const m = useMutation({
    mutationFn: () => patch(`/api/appointments/${appt.id}`, { start_at: fromLocalInput(when), meet_link: link, notify_client: notify }),
    onSuccess: () => {
      invalidate();
      onClose();
    },
  });
  return (
    <Modal
      open={open}
      onClose={onClose}
      title={`Edit meeting · ${appt.contact_name ?? ""}`}
      footer={
        <>
          <button className="btn-secondary" onClick={onClose}>
            Cancel
          </button>
          <button className="btn-primary" disabled={!when || m.isPending} onClick={() => m.mutate()}>
            Save
          </button>
        </>
      }
    >
      <SlotPicker value={when} onChange={setWhen} excludeId={appt.id} />
      <Field label="Date and time (IST)" htmlFor="rs-when">
        <input id="rs-when" type="datetime-local" className="input" value={when} onChange={(e) => setWhen(e.target.value)} />
      </Field>
      <Field label="Meeting link" htmlFor="rs-link">
        <input id="rs-link" className="input" value={link} onChange={(e) => setLink(e.target.value)} />
      </Field>
      <label className="flex items-center gap-2 text-[13px]">
        <input type="checkbox" checked={notify} onChange={(e) => setNotify(e.target.checked)} /> Tell the client if the time changes
      </label>
      <ErrorNote error={m.error} />
    </Modal>
  );
}

export function MeetingActions({ appt }: { appt: Appointment }) {
  const invalidate = useInvalidateMeetings();
  const [editing, setEditing] = useState(false);
  const setStatus = useMutation({
    mutationFn: (status: AppointmentStatus) => patch(`/api/appointments/${appt.id}`, { status, notify_client: true }),
    onSuccess: invalidate,
  });
  const active = appt.status === "scheduled" || appt.status === "rescheduled";
  const started = new Date(appt.start_at) <= new Date();
  if (!active) return null;
  return (
    <div className="flex flex-wrap gap-1.5">
      {started ? (
        <>
          <button className="btn-secondary btn-sm" onClick={() => setStatus.mutate("completed")} disabled={setStatus.isPending}>
            Held
          </button>
          <button className="btn-secondary btn-sm" onClick={() => setStatus.mutate("no_show")} disabled={setStatus.isPending}>
            No-show
          </button>
        </>
      ) : (
        <button className="btn-secondary btn-sm" onClick={() => setEditing(true)}>
          Reschedule
        </button>
      )}
      <button
        className="btn-danger btn-sm"
        disabled={setStatus.isPending}
        onClick={() => window.confirm(`Cancel the meeting with ${appt.contact_name}? They'll be told on WhatsApp if the chat window is open.`) && setStatus.mutate("cancelled")}
      >
        Cancel
      </button>
      {editing && <RescheduleModal appt={appt} open={editing} onClose={() => setEditing(false)} />}
    </div>
  );
}
