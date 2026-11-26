import { useEffect, useRef, type ReactNode } from "react";
import { Bot, Loader2, UserRound, X } from "lucide-react";
import type { Mode, Stage } from "../api/types";
import { initials, stageLabel } from "../lib/format";

export function Spinner({ className = "" }: { className?: string }) {
  return <Loader2 aria-hidden className={`h-4 w-4 animate-spin text-ink-mute ${className}`} />;
}

export function PageLoader() {
  return (
    <div className="flex h-full min-h-[40vh] items-center justify-center" role="status" aria-label="Loading">
      <Spinner className="h-5 w-5" />
    </div>
  );
}

export function PageHeader({ title, description, actions }: { title: string; description?: ReactNode; actions?: ReactNode }) {
  return (
    <header className="flex flex-wrap items-end justify-between gap-3 border-b border-paper-line px-5 pb-4 pt-6 md:px-8">
      <div>
        <h1 className="text-[22px] font-semibold leading-tight">{title}</h1>
        {description && <p className="mt-1 max-w-2xl text-[13px] text-ink-mute">{description}</p>}
      </div>
      {actions && <div className="flex flex-wrap items-center gap-2">{actions}</div>}
    </header>
  );
}

const STAGE_TONE: Record<Stage, string> = {
  new: "bg-paper-sunk text-ink-soft",
  engaged: "bg-paper-sunk text-ink",
  qualified: "bg-teal-50 text-teal-700",
  meeting_booked: "bg-teal-100 text-teal-900",
  meeting_done: "bg-teal-100 text-teal-900",
  proposal_sent: "bg-agent-50 text-agent-700",
  won: "bg-teal-600 text-white",
  lost: "bg-danger-50 text-danger-700",
  nurture: "bg-amber-50 text-amber-700",
};

export function StageBadge({ stage }: { stage: Stage | null | undefined }) {
  if (!stage) return null;
  return <span className={`inline-flex h-5 items-center rounded px-1.5 text-2xs font-medium ${STAGE_TONE[stage]}`}>{stageLabel(stage)}</span>;
}

export function ModeBadge({ mode }: { mode: Mode }) {
  return mode === "bot" ? (
    <span className="inline-flex h-5 items-center gap-1 rounded bg-agent-50 px-1.5 text-2xs font-medium text-agent-700">
      <Bot className="h-3 w-3" aria-hidden /> AI handling
    </span>
  ) : (
    <span className="inline-flex h-5 items-center gap-1 rounded bg-teal-50 px-1.5 text-2xs font-medium text-teal-700">
      <UserRound className="h-3 w-3" aria-hidden /> Team handling
    </span>
  );
}

export function Score({ value }: { value: number }) {
  const tone = value >= 7 ? "bg-teal-600" : value >= 4 ? "bg-teal-500/60" : "bg-ink-faint/60";
  return (
    <span className="inline-flex items-center gap-1.5" title={`Lead score ${value}/10`}>
      <span className="relative h-1.5 w-10 overflow-hidden rounded-full bg-paper-sunk" aria-hidden>
        <span className={`absolute inset-y-0 left-0 ${tone}`} style={{ width: `${value * 10}%` }} />
      </span>
      <span className="num text-2xs text-ink-mute">{value}</span>
    </span>
  );
}

export function Avatar({ name, size = "md", tone = "neutral" }: { name: string; size?: "sm" | "md" | "lg"; tone?: "neutral" | "attention" }) {
  const dims = size === "sm" ? "h-7 w-7 text-[11px]" : size === "lg" ? "h-12 w-12 text-base" : "h-9 w-9 text-[12px]";
  const colors = tone === "attention" ? "bg-amber-100 text-amber-700" : "bg-paper-sunk text-ink-soft";
  return (
    <span aria-hidden className={`inline-flex shrink-0 items-center justify-center rounded-full font-medium ${dims} ${colors}`}>
      {initials(name)}
    </span>
  );
}

export function Empty({ icon, title, children }: { icon?: ReactNode; title: string; children?: ReactNode }) {
  return (
    <div className="flex flex-col items-center justify-center px-6 py-16 text-center">
      {icon && <div className="mb-3 text-ink-faint">{icon}</div>}
      <p className="font-medium text-ink">{title}</p>
      {children && <div className="mt-1 max-w-sm text-[13px] text-ink-mute">{children}</div>}
    </div>
  );
}

export function ErrorNote({ error }: { error: unknown }) {
  if (!error) return null;
  return (
    <p role="alert" className="rounded border border-danger-500/20 bg-danger-50 px-3 py-2 text-[13px] text-danger-700">
      {error instanceof Error ? error.message : String(error)}
    </p>
  );
}

export function Field({ label, hint, children, htmlFor }: { label: string; hint?: ReactNode; children: ReactNode; htmlFor?: string }) {
  return (
    <div>
      <label className="label" htmlFor={htmlFor}>
        {label}
      </label>
      {children}
      {hint && <p className="mt-1 text-2xs text-ink-mute">{hint}</p>}
    </div>
  );
}

export function Modal({ open, onClose, title, children, footer }: { open: boolean; onClose: () => void; title: string; children: ReactNode; footer?: ReactNode }) {
  const ref = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    const d = ref.current;
    if (!d) return;
    if (open && !d.open) d.showModal();
    if (!open && d.open) d.close();
  }, [open]);
  return (
    <dialog
      ref={ref}
      onClose={onClose}
      onClick={(e) => e.target === ref.current && onClose()}
      className="w-[min(520px,calc(100vw-24px))] rounded-lg border border-paper-line bg-paper-raised p-0 text-ink shadow-pop backdrop:bg-ink/30"
    >
      <div className="flex items-center justify-between border-b border-paper-line px-5 py-3">
        <h2 className="text-[15px] font-semibold">{title}</h2>
        <button className="btn-ghost btn-sm" onClick={onClose} aria-label="Close">
          <X className="h-4 w-4" />
        </button>
      </div>
      <div className="space-y-4 px-5 py-4">{children}</div>
      {footer && <div className="flex justify-end gap-2 border-t border-paper-line px-5 py-3">{footer}</div>}
    </dialog>
  );
}

export function Toggle({ checked, onChange, label, disabled }: { checked: boolean; onChange: (v: boolean) => void; label: string; disabled?: boolean }) {
  return (
    <button
      type="button"
      role="switch"
      aria-checked={checked}
      aria-label={label}
      disabled={disabled}
      onClick={() => onChange(!checked)}
      className={`relative inline-flex h-5 w-9 shrink-0 items-center rounded-full transition-colors disabled:opacity-50 ${checked ? "bg-teal-600" : "bg-ink-faint/50"}`}
    >
      <span className={`inline-block h-4 w-4 rounded-full bg-white shadow transition-transform ${checked ? "translate-x-[18px]" : "translate-x-0.5"}`} />
    </button>
  );
}
