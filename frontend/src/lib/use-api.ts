"use client";

import { useCallback, useEffect, useState } from "react";

import { useSession } from "@/components/session-provider";
import { ApiError, apiGet } from "@/lib/api";
import type { DemoUserKey } from "@/lib/types";

export interface ApiState<T> {
  data: T | null;
  error: ApiError | null;
  loading: boolean;
  /** Fetch again (for example after an action changed the data). */
  reload: () => void;
}

type RequestState<T> = Omit<ApiState<T>, "reload"> & { path: string; user: DemoUserKey };

/** Fetch path as the current demo user. Pass null to skip the request. */
export function useApi<T>(path: string | null): ApiState<T> {
  const { demoUser } = useSession();
  const [state, setState] = useState<RequestState<T> | null>(null);
  const [tick, setTick] = useState(0);
  const reload = useCallback(() => setTick((value) => value + 1), []);

  useEffect(() => {
    if (!path) return;
    const controller = new AbortController();
    const request = { path, user: demoUser };
    // Keep the current response visible during a refresh of the same request.
    // eslint-disable-next-line react-hooks/set-state-in-effect
    setState((previous) => ({
      ...request,
      data: previous?.path === path && previous.user === demoUser ? previous.data : null,
      error: null,
      loading: true,
    }));
    apiGet<T>(path, demoUser, controller.signal)
      .then((data) => {
        if (!controller.signal.aborted) setState({ ...request, data, error: null, loading: false });
      })
      .catch((err) => {
        if (controller.signal.aborted) return;
        const error = err instanceof ApiError ? err : new ApiError(String(err), 0);
        setState({ ...request, data: null, error, loading: false });
      });
    return () => controller.abort();
  }, [path, demoUser, tick]);

  return state?.path === path && state.user === demoUser
    ? { data: state.data, error: state.error, loading: state.loading, reload }
    : { data: null, error: null, loading: path !== null, reload };
}
