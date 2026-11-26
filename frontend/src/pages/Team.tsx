import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { UserPlus } from "lucide-react";
import { get, patch, post } from "../api/client";
import type { Role, User } from "../api/types";
import { Avatar, ErrorNote, Field, Modal, PageHeader, PageLoader } from "../components/ui";
import { dateTime } from "../lib/format";
import { useAuth } from "../lib/auth";

function AddUser({ open, onClose }: { open: boolean; onClose: () => void }) {
  const qc = useQueryClient();
  const [form, setForm] = useState({ name: "", email: "", password: "", role: "member" as Role });
  const m = useMutation({
    mutationFn: () => post("/api/users", form),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["users"] });
      onClose();
    },
  });
  return (
    <Modal
      open={open}
      onClose={onClose}
      title="Add a team member"
      footer={
        <>
          <button className="btn-secondary" onClick={onClose}>
            Cancel
          </button>
          <button className="btn-primary" onClick={() => m.mutate()} disabled={m.isPending || !form.name || !form.email || !form.password}>
            Add
          </button>
        </>
      }
    >
      <Field label="Name" htmlFor="u-name">
        <input id="u-name" className="input" value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} />
      </Field>
      <Field label="Email" htmlFor="u-email">
        <input id="u-email" type="email" className="input" value={form.email} onChange={(e) => setForm({ ...form, email: e.target.value })} />
      </Field>
      <Field label="Temporary password" hint="At least 10 characters with upper and lower case and a number. Ask them to change it after signing in." htmlFor="u-pass">
        <input id="u-pass" type="text" autoComplete="off" className="input font-mono" value={form.password} onChange={(e) => setForm({ ...form, password: e.target.value })} />
      </Field>
      <Field label="Role" hint="Admins can change settings, the knowledge base and the team." htmlFor="u-role">
        <select id="u-role" className="input" value={form.role} onChange={(e) => setForm({ ...form, role: e.target.value as Role })}>
          <option value="member">Member</option>
          <option value="admin">Admin</option>
        </select>
      </Field>
      <ErrorNote error={m.error} />
    </Modal>
  );
}

function ResetPassword({ user, onClose }: { user: User; onClose: () => void }) {
  const [password, setPassword] = useState("");
  const m = useMutation({ mutationFn: () => patch(`/api/users/${user.id}`, { password }), onSuccess: onClose });
  return (
    <Modal
      open
      onClose={onClose}
      title={`Reset password · ${user.name}`}
      footer={
        <>
          <button className="btn-secondary" onClick={onClose}>
            Cancel
          </button>
          <button className="btn-primary" onClick={() => m.mutate()} disabled={!password || m.isPending}>
            Reset & sign them out
          </button>
        </>
      }
    >
      <Field label="New temporary password" htmlFor="rp">
        <input id="rp" className="input font-mono" autoComplete="off" value={password} onChange={(e) => setPassword(e.target.value)} />
      </Field>
      <ErrorNote error={m.error} />
    </Modal>
  );
}

export default function Team() {
  const qc = useQueryClient();
  const { user: me } = useAuth();
  const [adding, setAdding] = useState(false);
  const [resetting, setResetting] = useState<User | null>(null);
  const { data, isLoading } = useQuery({ queryKey: ["users"], queryFn: () => get<User[]>("/api/users") });
  const update = useMutation({
    mutationFn: ({ id, body }: { id: string; body: Partial<User> }) => patch(`/api/users/${id}`, body),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["users"] }),
  });

  return (
    <div>
      <PageHeader
        title="Team"
        description="Who can sign in to the CRM."
        actions={
          <button className="btn-primary" onClick={() => setAdding(true)}>
            <UserPlus className="h-4 w-4" aria-hidden /> Add member
          </button>
        }
      />
      <div className="p-5 md:p-8">
        <ErrorNote error={update.error} />
        {isLoading && <PageLoader />}
        <ul className="card divide-y divide-paper-line">
          {data?.map((u) => (
            <li key={u.id} className={`flex flex-wrap items-center gap-3 px-4 py-3 ${u.is_active ? "" : "opacity-60"}`}>
              <Avatar name={u.name} />
              <div className="min-w-0 flex-1">
                <p className="font-medium">
                  {u.name} {u.id === me?.id && <span className="text-2xs text-ink-mute">(you)</span>}
                </p>
                <p className="truncate text-[12.5px] text-ink-mute">
                  {u.email} · last sign-in {u.last_login_at ? dateTime(u.last_login_at) : "never"}
                </p>
              </div>
              <select
                className="input h-8 w-auto"
                value={u.role}
                aria-label={`Role for ${u.name}`}
                disabled={update.isPending}
                onChange={(e) => update.mutate({ id: u.id, body: { role: e.target.value as Role } })}
              >
                <option value="member">Member</option>
                <option value="admin">Admin</option>
              </select>
              <button className="btn-secondary btn-sm" onClick={() => setResetting(u)}>
                Reset password
              </button>
              {u.id !== me?.id && (
                <button className={u.is_active ? "btn-danger btn-sm" : "btn-secondary btn-sm"} onClick={() => update.mutate({ id: u.id, body: { is_active: !u.is_active } })}>
                  {u.is_active ? "Deactivate" : "Reactivate"}
                </button>
              )}
            </li>
          ))}
        </ul>
      </div>
      {adding && <AddUser open={adding} onClose={() => setAdding(false)} />}
      {resetting && <ResetPassword user={resetting} onClose={() => setResetting(null)} />}
    </div>
  );
}
