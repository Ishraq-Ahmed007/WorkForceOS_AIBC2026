"use client";

import Link from "next/link";
import { useState } from "react";

import { useSession } from "@/components/session-provider";
import { Button, inputClass } from "@/components/ui";
import { ApiError, apiPost } from "@/lib/api";

export default function LoginPage() {
  const { refresh } = useSession();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await apiPost("/api/auth/login", { email, password });
      // the app shell sees the new session and moves on: to ?next=, home, or /welcome
      await refresh();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : String(err));
      setBusy(false);
    }
  };

  return (
    <form onSubmit={submit} className="rounded-xl border border-slate-200 bg-white p-6 shadow-sm">
      <h1 className="text-lg font-semibold text-slate-900">Log in</h1>
      <label className="mt-4 block text-sm font-medium text-slate-700">
        Email
        <input type="email" required autoComplete="email" value={email} onChange={(e) => setEmail(e.target.value)} className={inputClass} />
      </label>
      <label className="mt-3 block text-sm font-medium text-slate-700">
        Password
        <input type="password" required autoComplete="current-password" value={password} onChange={(e) => setPassword(e.target.value)} className={inputClass} />
      </label>
      {error && <p role="alert" className="mt-3 rounded-lg bg-rose-50 px-3 py-2 text-sm text-rose-800">{error}</p>}
      <Button type="submit" disabled={busy} className="mt-5 w-full">{busy ? "Logging in…" : "Log in"}</Button>
      <p className="mt-4 text-center text-sm text-slate-600">
        New to AgentAxis? <Link href="/signup" className="font-medium text-indigo-700 hover:underline">Create an account</Link>
      </p>
    </form>
  );
}
