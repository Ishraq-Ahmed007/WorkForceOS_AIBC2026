"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";

import { useSession } from "@/components/session-provider";
import { Button, inputClass } from "@/components/ui";
import { ApiError, apiPost } from "@/lib/api";

export default function SignupPage() {
  const { refresh } = useSession();
  const router = useRouter();
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await apiPost("/api/auth/register", { name, email, password });
      await refresh();
      router.replace("/welcome");
    } catch (err) {
      setError(err instanceof ApiError ? err.message : String(err));
      setBusy(false);
    }
  };

  return (
    <form onSubmit={submit} className="rounded-xl border border-slate-200 bg-white p-6 shadow-sm">
      <h1 className="text-lg font-semibold text-slate-900">Create your account</h1>
      <p className="mt-1 text-sm text-slate-500">
        Then create a workspace for your team, or join one with the key your manager gave you.
      </p>
      <label className="mt-4 block text-sm font-medium text-slate-700">
        Your name
        <input required maxLength={100} autoComplete="name" value={name} onChange={(e) => setName(e.target.value)} className={inputClass} />
      </label>
      <label className="mt-3 block text-sm font-medium text-slate-700">
        Email
        <input type="email" required autoComplete="email" value={email} onChange={(e) => setEmail(e.target.value)} className={inputClass} />
      </label>
      <label className="mt-3 block text-sm font-medium text-slate-700">
        Password
        <input type="password" required minLength={8} maxLength={128} autoComplete="new-password" value={password}
          onChange={(e) => setPassword(e.target.value)} className={inputClass} aria-describedby="password-hint" />
        <span id="password-hint" className="mt-1 block text-xs font-normal text-slate-500">At least 8 characters.</span>
      </label>
      {error && <p role="alert" className="mt-3 rounded-lg bg-rose-50 px-3 py-2 text-sm text-rose-800">{error}</p>}
      <Button type="submit" disabled={busy} className="mt-5 w-full">{busy ? "Creating account…" : "Create account"}</Button>
      <p className="mt-4 text-center text-sm text-slate-600">
        Already have an account? <Link href="/login" className="font-medium text-indigo-700 hover:underline">Log in</Link>
      </p>
    </form>
  );
}
