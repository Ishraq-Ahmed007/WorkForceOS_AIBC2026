"use client";

import Link from "next/link";
import { useState } from "react";

import { AuthCard } from "@/components/app-shell";
import { useSession } from "@/components/session-provider";
import { Button, Field, Notice, inputClass } from "@/components/ui";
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
    <AuthCard title="Welcome back" subtitle="Log in to your AgentAxis account.">
      <form onSubmit={submit} className="space-y-4">
        <Field label="Email">
          <input type="email" required autoComplete="email" value={email} onChange={(e) => setEmail(e.target.value)} className={inputClass} />
        </Field>
        <Field label="Password">
          <input type="password" required autoComplete="current-password" value={password} onChange={(e) => setPassword(e.target.value)} className={inputClass} />
        </Field>
        {error && <Notice tone="bad">{error}</Notice>}
        <Button type="submit" loading={busy} className="h-10 w-full">{busy ? "Logging in…" : "Log in"}</Button>
      </form>
      <p className="mt-6 text-center text-sm text-fg-3">
        New to AgentAxis? <Link href="/signup" className="font-medium text-brand-ink hover:underline">Create an account</Link>
      </p>
    </AuthCard>
  );
}
