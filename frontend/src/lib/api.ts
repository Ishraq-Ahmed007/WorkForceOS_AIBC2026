// Small typed wrapper around fetch for the FastAPI backend.
//
// DEMO SECURITY ONLY: the browser sends only the demo user key
// (X-Demo-User). It never sends an organization id; the backend
// decides the organization from the user.

import type { DemoUserKey } from "./types";

export const API_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

export class ApiError extends Error {
  constructor(
    message: string,
    public status: number,
  ) {
    super(message);
  }
}

function describe(detail: unknown, fallback: string): string {
  if (typeof detail === "string") return detail;
  // FastAPI validation errors arrive as a list of { loc, msg } objects.
  if (Array.isArray(detail)) {
    return detail.map((d) => `${(d.loc ?? []).slice(1).join(".")}: ${d.msg}`).join("; ");
  }
  return fallback;
}

async function request<T>(path: string, demoUser: DemoUserKey, init: RequestInit): Promise<T> {
  let res: Response;
  try {
    res = await fetch(`${API_URL}${path}`, {
      ...init,
      headers: { "X-Demo-User": demoUser, ...(init.headers ?? {}) },
      cache: "no-store",
    });
  } catch (err) {
    if ((err as Error).name === "AbortError") throw err;
    throw new ApiError(`Cannot reach the backend at ${API_URL}. Is it running?`, 0);
  }
  if (!res.ok) {
    let detail = res.statusText;
    try {
      detail = describe((await res.json()).detail, detail);
    } catch {
      /* body was not JSON */
    }
    throw new ApiError(detail, res.status);
  }
  return (await res.json()) as T;
}

export function apiGet<T>(path: string, demoUser: DemoUserKey, signal?: AbortSignal): Promise<T> {
  return request<T>(path, demoUser, { signal });
}

export function apiPost<T>(path: string, demoUser: DemoUserKey, body?: unknown): Promise<T> {
  return request<T>(path, demoUser, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body ?? {}),
  });
}
