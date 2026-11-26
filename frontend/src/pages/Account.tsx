import { useState, type FormEvent } from "react";
import { useMutation } from "@tanstack/react-query";
import { post } from "../api/client";
import { ErrorNote, Field, PageHeader } from "../components/ui";
import { useAuth } from "../lib/auth";

export default function Account() {
  const { user, logout } = useAuth();
  const [current, setCurrent] = useState("");
  const [next, setNext] = useState("");
  const [confirm, setConfirm] = useState("");
  const [done, setDone] = useState(false);
  const m = useMutation({
    mutationFn: () => post("/api/auth/change-password", { current_password: current, new_password: next }),
    onSuccess: () => {
      setDone(true);
      setCurrent("");
      setNext("");
      setConfirm("");
    },
  });
  const mismatch = confirm.length > 0 && next !== confirm;
  const submit = (e: FormEvent) => {
    e.preventDefault();
    if (!mismatch) m.mutate();
  };

  return (
    <div>
      <PageHeader title="Your account" description={`${user?.name} · ${user?.email}`} actions={<button className="btn-secondary" onClick={logout}>Sign out</button>} />
      <form onSubmit={submit} className="card m-5 max-w-md space-y-4 p-5 md:m-8">
        <h2 className="text-[15px] font-semibold">Change password</h2>
        <Field label="Current password" htmlFor="cur">
          <input id="cur" type="password" autoComplete="current-password" className="input" value={current} onChange={(e) => setCurrent(e.target.value)} />
        </Field>
        <Field label="New password" hint="At least 10 characters, with upper and lower case letters and a number." htmlFor="new">
          <input id="new" type="password" autoComplete="new-password" className="input" value={next} onChange={(e) => setNext(e.target.value)} />
        </Field>
        <Field label="Repeat new password" htmlFor="rep">
          <input id="rep" type="password" autoComplete="new-password" className="input" value={confirm} onChange={(e) => setConfirm(e.target.value)} aria-invalid={mismatch} />
        </Field>
        {mismatch && <p className="text-[12.5px] text-danger-700">Passwords don't match.</p>}
        <ErrorNote error={m.error} />
        {done && <p className="text-[12.5px] text-teal-700">Password changed. Other devices have been signed out.</p>}
        <button className="btn-primary" disabled={!current || !next || mismatch || m.isPending}>
          Change password
        </button>
      </form>
    </div>
  );
}
