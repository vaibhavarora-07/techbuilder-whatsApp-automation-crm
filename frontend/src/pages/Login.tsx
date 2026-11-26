import { useState, type FormEvent } from "react";
import { Navigate, useLocation, useNavigate } from "react-router-dom";
import { ErrorNote, Spinner } from "../components/ui";
import { useAuth } from "../lib/auth";

export default function Login() {
  const { user, login, loading } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<unknown>(null);
  const [busy, setBusy] = useState(false);

  if (!loading && user) return <Navigate to="/" replace />;

  async function submit(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await login(email.trim(), password);
      navigate((location.state as { from?: string } | null)?.from ?? "/", { replace: true });
    } catch (err) {
      setError(err);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="grid min-h-[100dvh] md:grid-cols-[1.1fr_1fr]">
      {/* Left: what this desk is for, told as a real conversation */}
      <section className="relative hidden flex-col justify-between overflow-hidden bg-teal-700 p-10 text-white md:flex" aria-hidden>
        <div className="flex items-center gap-2">
          <svg viewBox="0 0 32 32" className="h-8 w-8">
            <rect width="32" height="32" rx="7" fill="#062B28" />
            <path d="M9 10h14v3.2h-5.4V23h-3.2v-9.8H9z" fill="#F5F6F4" />
            <circle cx="23" cy="21.5" r="2.2" fill="#E0A23B" />
          </svg>
          <span className="text-[15px] font-semibold">TechBuilder</span>
        </div>

        <div className="mx-auto w-full max-w-[380px] space-y-2.5 text-[13.5px]">
          <p className="mb-4 font-mono text-2xs uppercase tracking-[0.12em] text-teal-100/60">+91 93660 46155 · today</p>
          <div className="max-w-[80%] rounded-lg rounded-tl-sm bg-white px-3 py-2 text-ink">hi need website for my gym in indore</div>
          <div className="ml-auto max-w-[85%] rounded-lg rounded-tr-sm bg-agent-50 px-3 py-2 text-ink">
            Nice, gyms do really well with a good site, especially for trial bookings. Mainly walk-ins, or online payments too?
          </div>
          <div className="max-w-[80%] rounded-lg rounded-tl-sm bg-white px-3 py-2 text-ink">trial bookings mostly</div>
          <div className="ml-auto flex max-w-[85%] flex-col gap-1.5">
            <div className="rounded-lg rounded-tr-sm bg-agent-50 px-3 py-2 text-ink">Got it. A quick call with our team is the best next step 👇</div>
            <div className="flex gap-1.5 font-mono text-[11.5px]">
              {["Tue 4:00 PM", "Wed 11:00 AM", "Thu 6:00 PM"].map((s) => (
                <span key={s} className="rounded border border-teal-100/40 px-2 py-1 text-teal-50">
                  {s}
                </span>
              ))}
            </div>
          </div>
          <p className="pt-3 text-2xs text-teal-100/70">Meeting booked → lead moves to “Meeting booked” in your pipeline.</p>
        </div>

        <p className="max-w-sm text-[13px] text-teal-100/80">
          Every WhatsApp conversation, lead and meeting, in one place. The agent handles the first conversation; you take it from there.
        </p>
      </section>

      {/* Right: sign in */}
      <section className="flex items-center justify-center px-6 py-12">
        <form onSubmit={submit} className="w-full max-w-[340px] space-y-5" noValidate>
          <div>
            <p className="eyebrow">Client desk</p>
            <h1 className="mt-1 text-[26px] font-semibold">Sign in</h1>
            <p className="mt-1 text-[13px] text-ink-mute">Use the account your admin created for you.</p>
          </div>
          <div>
            <label className="label" htmlFor="email">
              Work email
            </label>
            <input id="email" className="input" type="email" autoComplete="username" required value={email} onChange={(e) => setEmail(e.target.value)} autoFocus />
          </div>
          <div>
            <label className="label" htmlFor="password">
              Password
            </label>
            <input id="password" className="input" type="password" autoComplete="current-password" required value={password} onChange={(e) => setPassword(e.target.value)} />
          </div>
          <ErrorNote error={error} />
          <button className="btn-primary h-10 w-full" disabled={busy || !email || !password}>
            {busy ? <Spinner className="text-white" /> : "Sign in"}
          </button>
          <p className="text-2xs text-ink-mute">Forgot your password? Ask an admin to reset it from Team.</p>
        </form>
      </section>
    </div>
  );
}
