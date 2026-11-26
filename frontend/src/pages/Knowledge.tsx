import { useEffect, useMemo, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import DOMPurify from "dompurify";
import { marked } from "marked";
import { get, post, put } from "../api/client";
import { ErrorNote, PageHeader, PageLoader } from "../components/ui";
import { dateTime } from "../lib/format";
import { useAuth } from "../lib/auth";

interface KB {
  content: string;
  updated_at: string | null;
}

export default function Knowledge() {
  const qc = useQueryClient();
  const { user } = useAuth();
  const isAdmin = user?.role === "admin";
  const { data, isLoading, error } = useQuery({ queryKey: ["kb"], queryFn: () => get<KB>("/api/settings/knowledge-base") });
  const [draft, setDraft] = useState("");
  const [view, setView] = useState<"preview" | "edit">("preview");
  useEffect(() => {
    if (data) setDraft(data.content);
  }, [data]);

  const dirty = data ? draft !== data.content : false;
  const save = useMutation({ mutationFn: () => put<KB>("/api/settings/knowledge-base", { content: draft }), onSuccess: (kb) => qc.setQueryData(["kb"], kb) });
  const reset = useMutation({ mutationFn: () => post<KB>("/api/settings/knowledge-base/reset"), onSuccess: (kb) => qc.setQueryData(["kb"], kb) });

  const html = useMemo(() => DOMPurify.sanitize(marked.parse(draft, { async: false }) as string), [draft]);
  const placeholders = useMemo(() => (draft.match(/\[TB to fill[^\]]*\]/g) ?? []).length, [draft]);
  const outline = useMemo(() => draft.split("\n").filter((l) => l.startsWith("## ")).map((l) => l.slice(3)), [draft]);

  return (
    <div>
      <PageHeader
        title="Knowledge base"
        description="Everything the agent knows about TechBuilder. Edit it here and the next reply uses it immediately. No retraining needed."
        actions={
          isAdmin && (
            <>
              <div className="inline-flex rounded border border-paper-line bg-paper-raised p-0.5" role="radiogroup" aria-label="View">
                {(["preview", "edit"] as const).map((v) => (
                  <button key={v} role="radio" aria-checked={view === v} onClick={() => setView(v)} className={`h-7 rounded-[4px] px-2.5 text-[12px] capitalize ${view === v ? "bg-ink text-white" : "text-ink-soft hover:text-ink"}`}>
                    {v}
                  </button>
                ))}
              </div>
              <button className="btn-primary" disabled={!dirty || save.isPending} onClick={() => save.mutate()}>
                Save
              </button>
            </>
          )
        }
      />
      {isLoading && <PageLoader />}
      <div className="grid gap-6 p-5 md:p-8 lg:grid-cols-[220px_1fr]">
        <aside className="space-y-4 lg:sticky lg:top-6 lg:self-start">
          {placeholders > 0 && (
            <div className="rounded border border-amber-100 bg-amber-50 p-3 text-[12.5px] text-amber-700">
              <p className="num text-[20px] font-medium">{placeholders}</p>
              placeholders marked <code className="font-mono">[TB to fill]</code>. The agent won't invent these; it defers to the team until you fill them in.
            </div>
          )}
          <nav aria-label="Sections">
            <p className="eyebrow mb-1.5">Sections</p>
            <ul className="space-y-1 text-[12.5px] text-ink-soft">
              {outline.map((h) => (
                <li key={h} className="truncate">
                  {h}
                </li>
              ))}
            </ul>
          </nav>
          {data?.updated_at && <p className="text-2xs text-ink-mute">Last edited {dateTime(data.updated_at)}</p>}
          {isAdmin && (
            <button
              className="btn-ghost btn-sm"
              onClick={() => window.confirm("Replace the current knowledge base with the original file from the server? Your edits here will be lost.") && reset.mutate()}
            >
              Restore original
            </button>
          )}
        </aside>
        <div className="min-w-0 space-y-3">
          <ErrorNote error={error || save.error || reset.error} />
          {view === "edit" && isAdmin ? (
            <textarea
              className="input min-h-[70vh] font-mono text-[12.5px] leading-relaxed"
              value={draft}
              onChange={(e) => setDraft(e.target.value)}
              spellCheck
              aria-label="Knowledge base (Markdown)"
            />
          ) : (
            <article className="prose-kb card max-w-none px-6 py-5 md:px-10 md:py-8" dangerouslySetInnerHTML={{ __html: html }} />
          )}
          {dirty && <p className="text-[12.5px] text-amber-700">Unsaved changes. The agent is still using the saved version.</p>}
        </div>
      </div>
    </div>
  );
}
