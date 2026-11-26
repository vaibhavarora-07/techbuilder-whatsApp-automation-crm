import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { Search, UsersRound } from "lucide-react";
import { get } from "../api/client";
import type { ContactListItem, Stage } from "../api/types";
import { Avatar, Empty, ErrorNote, PageHeader, PageLoader, Score, StageBadge } from "../components/ui";
import { STAGES, dateTime, phone, relative } from "../lib/format";

export default function Contacts() {
  const [q, setQ] = useState("");
  const [stage, setStage] = useState<Stage | "">("");
  const navigate = useNavigate();
  const { data, isLoading, error } = useQuery({
    queryKey: ["contacts", q, stage],
    queryFn: () => get<ContactListItem[]>(`/api/contacts?${new URLSearchParams({ ...(q && { q }), ...(stage && { stage }) })}`),
  });

  return (
    <div>
      <PageHeader title="Contacts" description="Everyone who has messaged TechBuilder on WhatsApp, with what the agent learned about them." />
      <div className="flex flex-wrap gap-2 px-5 pt-5 md:px-8">
        <div className="relative w-full max-w-xs">
          <Search className="pointer-events-none absolute left-2.5 top-2.5 h-4 w-4 text-ink-faint" aria-hidden />
          <input className="input pl-8" placeholder="Name, phone, email, company…" value={q} onChange={(e) => setQ(e.target.value)} aria-label="Search contacts" />
        </div>
        <select className="input w-auto" value={stage} onChange={(e) => setStage(e.target.value as Stage | "")} aria-label="Filter by stage">
          <option value="">All stages</option>
          {STAGES.map((s) => (
            <option key={s.value} value={s.value}>
              {s.label}
            </option>
          ))}
        </select>
        {data && <p className="num ml-auto self-center text-[12px] text-ink-mute">{data.length} contacts</p>}
      </div>

      <div className="p-5 md:p-8">
        <ErrorNote error={error} />
        {isLoading && <PageLoader />}
        {data?.length === 0 && (
          <Empty icon={<UsersRound className="h-7 w-7" />} title="No contacts found">
            {q || stage ? "Try a different search or stage." : "Contacts are created automatically when someone messages your WhatsApp number."}
          </Empty>
        )}
        {!!data?.length && (
          <div className="card overflow-x-auto">
            <table className="w-full min-w-[760px] text-left text-[13px]">
              <thead>
                <tr className="border-b border-paper-line text-2xs uppercase tracking-[0.06em] text-ink-mute">
                  <th className="px-4 py-2.5 font-medium">Client</th>
                  <th className="px-4 py-2.5 font-medium">Business</th>
                  <th className="px-4 py-2.5 font-medium">Interested in</th>
                  <th className="px-4 py-2.5 font-medium">Stage</th>
                  <th className="px-4 py-2.5 font-medium">Score</th>
                  <th className="px-4 py-2.5 font-medium">Next meeting</th>
                  <th className="px-4 py-2.5 text-right font-medium">Last message</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-paper-line">
                {data.map((c) => (
                  <tr key={c.id} className="cursor-pointer transition-colors hover:bg-paper" onClick={() => navigate(`/contacts/${c.id}`)}>
                    <td className="px-4 py-3">
                      <Link to={`/contacts/${c.id}`} className="flex items-center gap-2.5" onClick={(e) => e.stopPropagation()}>
                        <Avatar name={c.display_name} size="sm" />
                        <span className="min-w-0">
                          <span className="block truncate font-medium">{c.display_name}</span>
                          <span className="num block text-2xs text-ink-mute">{phone(c.wa_phone)}</span>
                        </span>
                      </Link>
                    </td>
                    <td className="px-4 py-3 text-ink-soft">
                      {c.business_type ?? "—"}
                      {c.company && <span className="block text-2xs text-ink-mute">{c.company}</span>}
                    </td>
                    <td className="max-w-[220px] px-4 py-3 text-ink-soft">
                      <span className="line-clamp-2">{c.services.join(", ") || "—"}</span>
                    </td>
                    <td className="px-4 py-3">
                      <StageBadge stage={c.stage} />
                    </td>
                    <td className="px-4 py-3">
                      <Score value={c.score} />
                    </td>
                    <td className="num px-4 py-3 text-[12.5px] text-ink-soft">{c.next_appointment_at ? dateTime(c.next_appointment_at) : "—"}</td>
                    <td className="num px-4 py-3 text-right text-[12.5px] text-ink-mute">{relative(c.last_message_at)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
}
