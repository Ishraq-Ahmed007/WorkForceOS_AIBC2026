"use client";

// Holds the current demo user (Manager / Employee) and their /api/me data.
// The choice is remembered in localStorage only as a convenience.

import { createContext, useCallback, useContext, useEffect, useState } from "react";

import { ApiError, apiGet } from "@/lib/api";
import type { DemoUserKey, Me } from "@/lib/types";

const STORAGE_KEY = "workforceos.demoUser";

interface Session {
  demoUser: DemoUserKey;
  setDemoUser: (key: DemoUserKey) => void;
  me: Me | null;
  error: string | null;
}

const SessionContext = createContext<Session | null>(null);

function readStoredUser(): DemoUserKey {
  try {
    const value = window.localStorage.getItem(STORAGE_KEY);
    return value === "employee" ? "employee" : "manager";
  } catch {
    return "manager";
  }
}

export function SessionProvider({ children }: { children: React.ReactNode }) {
  const [demoUser, setDemoUserState] = useState<DemoUserKey>("manager");
  const [me, setMe] = useState<Me | null>(null);
  const [error, setError] = useState<string | null>(null);

  // Restore the remembered user after the first render (localStorage is browser-only).
  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect
    setDemoUserState(readStoredUser());
  }, []);

  useEffect(() => {
    const controller = new AbortController();
    apiGet<Me>("/api/me", demoUser, controller.signal)
      .then((data) => {
        setMe(data);
        setError(null);
      })
      .catch((err) => {
        if (err.name === "AbortError") return;
        setMe(null);
        setError(err instanceof ApiError ? err.message : String(err));
      });
    return () => controller.abort();
  }, [demoUser]);

  const setDemoUser = useCallback((key: DemoUserKey) => {
    setDemoUserState(key);
    try {
      window.localStorage.setItem(STORAGE_KEY, key);
    } catch {
      /* storage unavailable: the choice just won't be remembered */
    }
  }, []);

  return (
    <SessionContext.Provider value={{ demoUser, setDemoUser, me, error }}>{children}</SessionContext.Provider>
  );
}

export function useSession(): Session {
  const ctx = useContext(SessionContext);
  if (!ctx) throw new Error("useSession must be used inside <SessionProvider>");
  return ctx;
}
