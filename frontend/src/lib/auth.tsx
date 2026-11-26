import { createContext, useCallback, useContext, useEffect, useState, type ReactNode } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { api, post } from "../api/client";
import type { User } from "../api/types";

interface AuthState {
  user: User | null;
  loading: boolean;
  login: (email: string, password: string) => Promise<void>;
  logout: () => Promise<void>;
  setUser: (u: User | null) => void;
}

const AuthContext = createContext<AuthState | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [loading, setLoading] = useState(true);
  const qc = useQueryClient();

  useEffect(() => {
    // Restore the session: try /me, and if the access token expired, refresh once.
    (async () => {
      try {
        setUser(await api<User>("/api/auth/me"));
      } catch {
        try {
          setUser(await post<User>("/api/auth/refresh"));
        } catch {
          setUser(null);
        }
      } finally {
        setLoading(false);
      }
    })();
    const onLoggedOut = () => {
      setUser(null);
      qc.clear();
    };
    window.addEventListener("tb:logged-out", onLoggedOut);
    return () => window.removeEventListener("tb:logged-out", onLoggedOut);
  }, [qc]);

  const login = useCallback(async (email: string, password: string) => {
    setUser(await post<User>("/api/auth/login", { email, password }));
  }, []);

  const logout = useCallback(async () => {
    await post("/api/auth/logout").catch(() => undefined);
    setUser(null);
    qc.clear();
  }, [qc]);

  return <AuthContext.Provider value={{ user, loading, login, logout, setUser }}>{children}</AuthContext.Provider>;
}

export function useAuth() {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth must be used inside AuthProvider");
  return ctx;
}
