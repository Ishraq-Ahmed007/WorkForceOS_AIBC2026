// Small typed wrapper around fetch for the AgentAxis API.
//
// Requests go to /api on this same site (next.config.ts forwards them to the
// FastAPI server), so the browser sends the HttpOnly login cookie
// automatically. The browser never sends an organization id: the server
// takes the workspace from the session.

export class ApiError extends Error {
  constructor(
    message: string,
    public status: number,
  ) {
    super(message);
  }
}

/** Fired on any 401 so the session can send the person to the login page. */
export const UNAUTHORIZED_EVENT = "agentaxis:unauthorized";

function describe(detail: unknown, fallback: string): string {
  if (typeof detail === "string") return detail;
  // FastAPI validation errors arrive as a list of { loc, msg } objects.
  if (Array.isArray(detail)) {
    return detail.map((d) => `${(d.loc ?? []).slice(1).join(".")}: ${d.msg}`).join("; ");
  }
  return fallback;
}

async function request<T>(path: string, init: RequestInit): Promise<T> {
  let res: Response;
  try {
    res = await fetch(path, { ...init, credentials: "same-origin", cache: "no-store" });
  } catch (err) {
    if ((err as Error).name === "AbortError") throw err;
    throw new ApiError("Cannot reach the AgentAxis server. Is it running?", 0);
  }
  if (!res.ok) {
    let detail = res.statusText;
    try {
      detail = describe((await res.json()).detail, detail);
    } catch {
      /* body was not JSON (for example the proxy couldn't reach the server) */
    }
    if (res.status === 500 && detail === "Internal Server Error") {
      throw new ApiError("Cannot reach the AgentAxis server. Is it running?", 0);
    }
    if (res.status === 401 && typeof window !== "undefined" && !path.startsWith("/api/auth/login")) {
      window.dispatchEvent(new Event(UNAUTHORIZED_EVENT));
    }
    throw new ApiError(detail, res.status);
  }
  if (res.status === 204) return undefined as T;
  return (await res.json()) as T;
}

function jsonInit(method: string, body?: unknown): RequestInit {
  return { method, headers: { "Content-Type": "application/json" }, body: JSON.stringify(body ?? {}) };
}

export function apiGet<T>(path: string, signal?: AbortSignal): Promise<T> {
  return request<T>(path, { signal });
}

export function apiPost<T>(path: string, body?: unknown): Promise<T> {
  return request<T>(path, jsonInit("POST", body));
}

export function apiPatch<T>(path: string, body: unknown): Promise<T> {
  return request<T>(path, jsonInit("PATCH", body));
}

export function apiDelete(path: string): Promise<void> {
  return request<void>(path, { method: "DELETE" });
}
