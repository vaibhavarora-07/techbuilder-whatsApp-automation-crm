import { useState, type DragEvent } from "react";
import { Link } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { get, patch } from "../api/client";
import type { ContactListItem, Stage } from "../api/types";
import { ErrorNote, PageHeader, PageLoader, Score } from "../components/ui";
import { STAGES, dateTime, relative } from "../lib/format";

type Columns = Record<Stage, ContactListItem[]>;

export default function Pipeline() {
  const qc = useQueryClient();
  const [dragOver, setDragOver] = useState<Stage | null>(null);
  const { data, isLoading, error } = useQuery({ queryKey: ["pipeline"], queryFn: () => get<Columns>("/api/contacts/pipeline"), refetchInterval: 20000 });

  const move = useMutation({
    mutationFn: ({ id, stage }: { id: string; stage: Stage }) => patch(`/api/contacts/${id}/lead`, { stage }),
    onMutate: async ({ id, stage }) => {
      await qc.cancelQueries({ queryKey: ["pipeline"] });
      const prev = qc.getQueryData<Columns>(["pipeline"]);
      if (prev) {
        const next = Object.fromEntries(Object.entries(prev).map(([k, v]) => [k, v.filter((c) => c.id !== id)])) as Columns;
        const card = Object.values(prev).flat().find((c) => c.id === id);
        if (card) next[stage] = [{ ...card, stage }, ...next[stage]];
        qc.setQueryData(["pipeline"], next);
      }
      return { prev };
    },
    onError: (_e, _v, ctx) => ctx?.prev && qc.setQueryData(["pipeline"], ctx.prev),
    onSettled: () => qc.invalidateQueries({ queryKey: ["pipeline"] }),
  });

  const onDrop = (stage: Stage) => (e: DragEvent) => {
    e.preventDefault();
    setDragOver(null);
    const id = e.dataTransfer.getData("text/contact-id");
    if (id) move.mutate({ id, stage });
  };

  return (
    <div className="flex h-full flex-col">
      <PageHeader title="Pipeline" description="Drag a card to move a lead. The agent moves leads forward on its own as it learns more and books meetings." />
      {isLoading && <PageLoader />}
      <div className="px-5 pt-4 md:px-8">
        <ErrorNote error={error || move.error} />
      </div>
      {data && (
        <div className="flex min-h-0 flex-1 gap-3 overflow-x-auto p-5 md:px-8" role="list" aria-label="Pipeline stages">
          {STAGES.map(({ value, label }) => (
            <section
              key={value}
              role="listitem"
              aria-label={`${label}: ${data[value].length}`}
              onDragOver={(e) => {
                e.preventDefault();
                setDragOver(value);
              }}
              onDragLeave={() => setDragOver((s) => (s === value ? null : s))}
              onDrop={onDrop(value)}
              className={`flex w-[264px] shrink-0 flex-col rounded-lg border transition-colors ${dragOver === value ? "border-teal-500 bg-teal-50" : "border-paper-line bg-paper-sunk/60"}`}
            >
              <h2 className="flex items-center justify-between px-3 py-2.5 text-[12.5px] font-medium">
                {label}
                <span className="num text-ink-mute">{data[value].length}</span>
              </h2>
              <ul className="min-h-[80px] flex-1 space-y-2 overflow-y-auto px-2 pb-2">
                {data[value].map((c) => (
                  <li
                    key={c.id}
                    draggable
                    onDragStart={(e) => e.dataTransfer.setData("text/contact-id", c.id)}
                    className="cursor-grab rounded border border-paper-line bg-paper-raised p-3 transition-shadow hover:shadow-pop active:cursor-grabbing"
                  >
                    <Link to={`/contacts/${c.id}`} className="block font-medium hover:underline">
                      {c.display_name}
                    </Link>
                    <p className="truncate text-[12px] text-ink-mute">{[c.business_type, c.company].filter(Boolean).join(" · ") || "—"}</p>
                    {c.services[0] && <p className="mt-1.5 line-clamp-2 text-[12px] text-ink-soft">{c.services.join(", ")}</p>}
                    <div className="mt-2 flex items-center justify-between">
                      <Score value={c.score} />
                      <span className="num text-2xs text-ink-mute">{c.next_appointment_at ? dateTime(c.next_appointment_at) : relative(c.last_message_at)}</span>
                    </div>
                    {/* Keyboard / touch alternative to dragging */}
                    <label className="sr-only" htmlFor={`mv-${c.id}`}>
                      Move {c.display_name} to stage
                    </label>
                    <select
                      id={`mv-${c.id}`}
                      value={value}
                      onChange={(e) => move.mutate({ id: c.id, stage: e.target.value as Stage })}
                      className="mt-2 w-full rounded border border-transparent bg-transparent text-2xs text-ink-mute hover:border-paper-line focus:border-teal-500"
                    >
                      {STAGES.map((s) => (
                        <option key={s.value} value={s.value}>
                          Move to: {s.label}
                        </option>
                      ))}
                    </select>
                  </li>
                ))}
              </ul>
            </section>
          ))}
        </div>
      )}
    </div>
  );
}
