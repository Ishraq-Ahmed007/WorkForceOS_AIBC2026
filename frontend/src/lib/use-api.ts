"use client";

import { useCallback, useEffect, useState } from "react";

import { useSession } from "@/components/session-provider";
import { ApiError, apiGet } from "@/lib/api";

export interface ApiState<T> {
  data: T | null;
  error: ApiError | null;
  loading: boolean;
  /** Fetch again (for example after an action changed the data). */
  reload: () => void;
}

/** Fetch `path` as the current demo user. Re-fetches when the path or user changes. Pass null to skip. */
export function useApi<T>(path: string | null): ApiState<T> {
  const { demoUser } = useSession();
  const [state, setState] = useState<Omit<ApiState<T>, "reload">>({ data: null, error: null, loading: true });
  const [tick, setTick] = useState(0);
  const reload = useCallback(() => setTick((t) => t + 1), []);

  useEffect(() => {
    if (!path) return;
    const controller = new AbortController();
    // eslint-disable-next-line react-hooks/set-state-in-effect
    setState((s) => ({ ...s, loading: true, error: null }));
    apiGet<T>(path, demoUser, controller.signal)
      .then((data) => setState({ data, error: null, loading: false }))
      .catch((err) => {
        if (err.name === "AbortError") return;
        const error = err instanceof ApiError ? err : new ApiError(String(err), 0);
        setState({ data: null, error, loading: false });
      });
    return () => controller.abort();
  }, [path, demoUser, tick]);

  return { ...state, reload };
}
