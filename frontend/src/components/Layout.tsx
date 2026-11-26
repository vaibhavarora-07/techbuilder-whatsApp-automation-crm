import { NavLink, Outlet } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { BookOpen, CalendarDays, Columns3, FlaskConical, Gauge, LogOut, MessagesSquare, Settings, Users, UsersRound } from "lucide-react";
import { get } from "../api/client";
import type { ConversationItem } from "../api/types";
import { useAuth } from "../lib/auth";
import { Avatar } from "./ui";

const NAV = [
  { to: "/", label: "Overview", icon: Gauge, end: true },
  { to: "/inbox", label: "Inbox", icon: MessagesSquare },
  { to: "/contacts", label: "Contacts", icon: UsersRound },
  { to: "/pipeline", label: "Pipeline", icon: Columns3 },
  { to: "/meetings", label: "Meetings", icon: CalendarDays },
];
const AGENT_NAV = [
  { to: "/playground", label: "Test the agent", icon: FlaskConical },
  { to: "/knowledge", label: "Knowledge base", icon: BookOpen },
];
const ADMIN_NAV = [
  { to: "/settings", label: "Settings", icon: Settings },
  { to: "/team", label: "Team", icon: Users },
];

function useAttentionCount() {
  const { data } = useQuery({
    queryKey: ["conversations", "attention", ""],
    queryFn: () => get<ConversationItem[]>("/api/conversations?filter=attention"),
    refetchInterval: 15000,
  });
  return data?.length ?? 0;
}

function NavItem({ to, label, icon: Icon, end, badge }: { to: string; label: string; icon: typeof Gauge; end?: boolean; badge?: number }) {
  return (
    <NavLink
      to={to}
      end={end}
      className={({ isActive }) =>
        `group flex h-9 items-center gap-2.5 rounded px-2.5 text-[13px] transition-colors ${
          isActive ? "bg-teal-900 text-white" : "text-teal-100/80 hover:bg-teal-900/60 hover:text-white"
        }`
      }
    >
      <Icon className="h-4 w-4 shrink-0" aria-hidden />
      <span className="flex-1 truncate">{label}</span>
      {!!badge && (
        <span className="num rounded bg-amber-500 px-1.5 text-2xs font-medium text-white" aria-label={`${badge} waiting for team`}>
          {badge}
        </span>
      )}
    </NavLink>
  );
}

export default function Layout() {
  const { user, logout } = useAuth();
  const attention = useAttentionCount();
  const isAdmin = user?.role === "admin";

  return (
    <div className="flex h-[100dvh] flex-col md:flex-row">
      <a href="#main" className="sr-only focus:not-sr-only focus:absolute focus:left-2 focus:top-2 focus:z-50 focus:rounded focus:bg-white focus:px-3 focus:py-2">
        Skip to content
      </a>

      {/* Desktop sidebar */}
      <aside className="hidden w-[232px] shrink-0 flex-col bg-teal-700 px-3 py-4 md:flex">
        <div className="mb-6 flex items-center gap-2 px-2">
          <svg viewBox="0 0 32 32" className="h-7 w-7" aria-hidden>
            <rect width="32" height="32" rx="7" fill="#062B28" />
            <path d="M9 10h14v3.2h-5.4V23h-3.2v-9.8H9z" fill="#F5F6F4" />
            <circle cx="23" cy="21.5" r="2.2" fill="#E0A23B" />
          </svg>
          <div className="leading-tight">
            <p className="text-[14px] font-semibold text-white">TechBuilder</p>
            <p className="text-2xs text-teal-100/70">Client desk</p>
          </div>
        </div>
        <nav className="space-y-0.5" aria-label="Main">
          {NAV.map((n) => (
            <NavItem key={n.to} {...n} badge={n.to === "/inbox" ? attention : undefined} />
          ))}
        </nav>
        <p className="mb-1.5 mt-6 px-2.5 text-2xs font-medium uppercase tracking-[0.08em] text-teal-100/50">WhatsApp agent</p>
        <nav className="space-y-0.5" aria-label="Agent">
          {AGENT_NAV.map((n) => (
            <NavItem key={n.to} {...n} />
          ))}
        </nav>
        {isAdmin && (
          <>
            <p className="mb-1.5 mt-6 px-2.5 text-2xs font-medium uppercase tracking-[0.08em] text-teal-100/50">Admin</p>
            <nav className="space-y-0.5" aria-label="Admin">
              {ADMIN_NAV.map((n) => (
                <NavItem key={n.to} {...n} />
              ))}
            </nav>
          </>
        )}
        <div className="mt-auto flex items-center gap-2 border-t border-teal-900 px-1 pt-3">
          <NavLink to="/account" className="flex min-w-0 flex-1 items-center gap-2 rounded p-1 hover:bg-teal-900/60" title="Your account">
            <Avatar name={user?.name ?? "?"} size="sm" />
            <span className="min-w-0 leading-tight">
              <span className="block truncate text-[13px] text-white">{user?.name}</span>
              <span className="block truncate text-2xs capitalize text-teal-100/70">{user?.role}</span>
            </span>
          </NavLink>
          <button onClick={logout} className="rounded p-2 text-teal-100/80 hover:bg-teal-900/60 hover:text-white" aria-label="Sign out" title="Sign out">
            <LogOut className="h-4 w-4" />
          </button>
        </div>
      </aside>

      <main id="main" className="min-h-0 min-w-0 flex-1 overflow-y-auto pb-16 md:pb-0">
        <Outlet />
      </main>

      {/* Mobile tab bar */}
      <nav aria-label="Main" className="fixed inset-x-0 bottom-0 z-30 flex border-t border-teal-900 bg-teal-700 md:hidden">
        {[...NAV, { to: "/playground", label: "Test", icon: FlaskConical }, { to: "/account", label: "Me", icon: Settings }].map(({ to, label, icon: Icon, ...rest }) => (
          <NavLink
            key={to}
            to={to}
            end={"end" in rest}
            className={({ isActive }) => `relative flex flex-1 flex-col items-center gap-0.5 py-2 text-[10px] ${isActive ? "text-white" : "text-teal-100/70"}`}
          >
            <Icon className="h-5 w-5" aria-hidden />
            {label}
            {to === "/inbox" && attention > 0 && <span className="absolute right-[22%] top-1.5 h-2 w-2 rounded-full bg-amber-500" aria-label="Needs attention" />}
          </NavLink>
        ))}
      </nav>
    </div>
  );
}
