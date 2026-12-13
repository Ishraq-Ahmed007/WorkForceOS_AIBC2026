"use client";

// The logged-in account, its workspaces and the active workspace's /api/me.
//
// status:
//   loading       first check still running
//   anonymous     not logged in (the shell sends people to /login)
//   no-workspace  logged in, but no workspace chosen yet (the shell sends people to /welcome)
//   ready         logged in, inside a workspace
//   offline       the server can't be reached

import { createContext, useCallback, useContext, useEffect, useMemo, useState } from "react";

import { ApiError, UNAUTHORIZED_EVENT, apiGet, apiPost } from "@/lib/api";
import type { Me, SessionInfo } from "@/lib/types";

export type SessionStatus = "loading" | "anonymous" | "no-workspace" | "ready" | "offline";

interface Session {
  status: SessionStatus;
  session: SessionInfo | null;
  me: Me | null;
  /** The active workspace's id, or null. Data hooks reload when it changes. */
  workspaceId: number | null;
  error: string | null;
  /** True if the member holds this permission in the active workspace (owners hold all). */
  can: (permission: string) => boolean;
  /** Re-read the session (after logging in, joining or creating a workspace). */
  refresh: () => Promise<void>;
  switchWorkspace: (id: number) => Promise<void>;
  logout: () => Promise<void>;
}

const SessionContext = createContext<Session | null>(null);

export function SessionProvider({ children }: { children: React.ReactNode }) {
  const [status, setStatus] = useState<SessionStatus>("loading");
  const [session, setSession] = useState<SessionInfo | null>(null);
  const [me, setMe] = useState<Me | null>(null);
  const [error, setError] = useState<string | null>(null);

  const refresh = useCallback(async () => {
    try {
      const s = await apiGet<SessionInfo>("/api/auth/me");
      setSession(s);
      setError(null);
      if (s.active_workspace_id === null) {
        setMe(null);
        setStatus("no-workspace");
        return;
      }
      const m = await apiGet<Me>("/api/me");
      setMe(m);
      setStatus("ready");
    } catch (err) {
      const e = err instanceof ApiError ? err : new ApiError(String(err), 0);
      if (e.status === 401) {
        setSession(null);
        setMe(null);
        setStatus("anonymous");
      } else if (e.status === 403) {
        setMe(null);
        setStatus("no-workspace");
      } else {
        setError(e.message);
        setStatus("offline");
      }
    }
  }, []);

  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect
    void refresh();
    const onUnauthorized = () => {
      setSession(null);
      setMe(null);
      setStatus("anonymous");
    };
    window.addEventListener(UNAUTHORIZED_EVENT, onUnauthorized);
    return () => window.removeEventListener(UNAUTHORIZED_EVENT, onUnauthorized);
  }, [refresh]);

  const switchWorkspace = useCallback(async (id: number) => {
    await apiPost(`/api/workspaces/${id}/switch`);
    await refresh();
  }, [refresh]);

  const logout = useCallback(async () => {
    try {
      await apiPost("/api/auth/logout");
    } finally {
      setSession(null);
      setMe(null);
      setStatus("anonymous");
    }
  }, []);

  const can = useCallback(
    (permission: string) => !!me && (me.user.is_owner || me.user.permissions.includes(permission)),
    [me],
  );

  const value = useMemo<Session>(() => ({
    status, session, me, error, can, refresh, switchWorkspace, logout,
    workspaceId: status === "ready" ? (me?.organization.id ?? null) : null,
  }), [status, session, me, error, can, refresh, switchWorkspace, logout]);

  return <SessionContext.Provider value={value}>{children}</SessionContext.Provider>;
}

export function useSession(): Session {
  const ctx = useContext(SessionContext);
  if (!ctx) throw new Error("useSession must be used inside <SessionProvider>");
  return ctx;
}
