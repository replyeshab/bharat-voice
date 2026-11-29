"use client";

import { createContext, useCallback, useContext, useEffect, useMemo, useState } from "react";
import { useRouter } from "next/navigation";
import { api } from "@/lib/api";

type User = { id: string; email: string; full_name: string; preferred_language: string };
type AuthValue = { user: User | null; loading: boolean; signIn: (email: string, password: string) => Promise<void>; register: (fullName: string, email: string, password: string) => Promise<void>; signOut: () => Promise<void>; refresh: () => Promise<void> };
const AuthContext = createContext<AuthValue | null>(null);

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [loading, setLoading] = useState(true);
  const router = useRouter();

  const refresh = useCallback(async () => {
    try {
      const current = await api<User>("/auth/me");
      setUser(current);
    } catch {
      setUser(null);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => { void refresh(); }, [refresh]);

  const signIn = useCallback(async (email: string, password: string) => {
    const nextUser = await api<User>("/auth/login", { method: "POST", body: JSON.stringify({ email, password }) });
    setUser(nextUser);
    router.replace("/dashboard");
  }, [router]);

  const register = useCallback(async (fullName: string, email: string, password: string) => {
    const nextUser = await api<User>("/auth/register", { method: "POST", body: JSON.stringify({ full_name: fullName, email, password }) });
    setUser(nextUser);
    router.replace("/dashboard");
  }, [router]);

  const signOut = useCallback(async () => {
    try { await api<void>("/auth/logout", { method: "POST" }); } finally { setUser(null); router.replace("/login"); }
  }, [router]);

  const value = useMemo(() => ({ user, loading, signIn, register, signOut, refresh }), [user, loading, signIn, register, signOut, refresh]);
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth() {
  const context = useContext(AuthContext);
  if (!context) throw new Error("useAuth must be used within AuthProvider");
  return context;
}
