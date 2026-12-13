"use client";

// Create a workspace (you become its owner) or join one with an invite key.
// Also reachable from the "+" in the workspace rail when you already have one.

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";

import { useSession } from "@/components/session-provider";
import { Button, cx, inputClass } from "@/components/ui";
import { ApiError, apiPost } from "@/lib/api";

export default function WelcomePage() {
  const { session, status, refresh, logout } = useSession();
  const router = useRouter();
  const [mode, setMode] = useState<"join" | "create">("join");
  const [code, setCode] = useState("");
  const [name, setName] = useState("");
  const [title, setTitle] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const act = async (e: React.FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      if (mode === "join") await apiPost("/api/workspaces/join", { code });
      else await apiPost("/api/workspaces", { name, title: title || null });
      await refresh();
      router.replace("/dashboard");
    } catch (err) {
      setError(err instanceof ApiError ? err.message : String(err));
      setBusy(false);
    }
  };

  const tab = (value: "join" | "create", label: string) => (
    <button
      type="button"
      onClick={() => { setMode(value); setError(null); }}
      aria-pressed={mode === value}
      className={cx("flex-1 px-3 py-2 text-sm font-medium", mode === value ? "bg-indigo-600 text-white" : "bg-white text-slate-700 hover:bg-slate-50")}
    >
      {label}
    </button>
  );

  return (
    <div className="rounded-xl border border-slate-200 bg-white p-6 shadow-sm">
      <h1 className="text-lg font-semibold text-slate-900">
        {session ? `Welcome, ${session.account.name.split(" ")[0]}` : "Welcome"}
      </h1>
      <p className="mt-1 text-sm text-slate-500">Join your team&apos;s workspace, or create a new one for your organization.</p>

      <div className="mt-4 flex overflow-hidden rounded-lg border border-slate-300" role="group" aria-label="Join or create">
        {tab("join", "Join with a key")}
        {tab("create", "Create a workspace")}
      </div>

      <form onSubmit={act} className="mt-4">
        {mode === "join" ? (
          <label className="block text-sm font-medium text-slate-700">
            Invite key
            <input required value={code} onChange={(e) => setCode(e.target.value)} placeholder="AXS-XXXX-XXXX-XXXX-XXXX"
              autoComplete="off" spellCheck={false} className={cx(inputClass, "font-mono uppercase tracking-wide")} />
            <span className="mt-1 block text-xs font-normal text-slate-500">Your manager creates this key in Settings → Members.</span>
          </label>
        ) : (
          <>
            <label className="block text-sm font-medium text-slate-700">
              Workspace name
              <input required minLength={2} maxLength={100} value={name} onChange={(e) => setName(e.target.value)}
                placeholder="e.g. Dhaka Pixel Studio" className={inputClass} />
            </label>
            <label className="mt-3 block text-sm font-medium text-slate-700">
              Your position <span className="font-normal text-slate-400">(optional)</span>
              <input maxLength={100} value={title} onChange={(e) => setTitle(e.target.value)} placeholder="e.g. Founder" className={inputClass} />
            </label>
            <p className="mt-2 text-xs text-slate-500">
              You become the owner. New workspaces start on the Free plan (up to 5 members and 2 active projects).
            </p>
          </>
        )}
        {error && <p role="alert" className="mt-3 rounded-lg bg-rose-50 px-3 py-2 text-sm text-rose-800">{error}</p>}
        <Button type="submit" disabled={busy} className="mt-5 w-full">
          {busy ? "Please wait…" : mode === "join" ? "Join workspace" : "Create workspace"}
        </Button>
      </form>

      <div className="mt-5 flex justify-between text-sm">
        {status === "ready" ? <Link href="/dashboard" className="text-indigo-700 hover:underline">← Back to your workspace</Link> : <span />}
        <button type="button" onClick={async () => { await logout(); router.replace("/login"); }} className="text-slate-500 hover:text-slate-800">
          Log out
        </button>
      </div>
    </div>
  );
}
