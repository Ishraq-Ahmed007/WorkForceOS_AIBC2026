"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";

import { AuthCard } from "@/components/app-shell";
import { useSession } from "@/components/session-provider";
import { Button, Field, Notice, inputClass } from "@/components/ui";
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

  const strength = password.length === 0 ? 0 : password.length < 8 ? 1 : password.length < 12 ? 2 : 3;

  return (
    <AuthCard title="Create your account" subtitle="Then create a workspace for your team, or join one with the key your manager gave you.">
      <form onSubmit={submit} className="space-y-4">
        <Field label="Your name">
          <input required maxLength={100} autoComplete="name" value={name} onChange={(e) => setName(e.target.value)} className={inputClass} />
        </Field>
        <Field label="Email">
          <input type="email" required autoComplete="email" value={email} onChange={(e) => setEmail(e.target.value)} className={inputClass} />
        </Field>
        <Field label="Password" hint={<span id="password-hint">At least 8 characters. Longer is stronger.</span>}>
          <input type="password" required minLength={8} maxLength={128} autoComplete="new-password" value={password}
            onChange={(e) => setPassword(e.target.value)} className={inputClass} aria-describedby="password-hint" />
          <span className="mt-2 flex gap-1" aria-hidden="true">
            {[1, 2, 3].map((i) => (
              <span key={i} className={`h-1 flex-1 rounded-full transition-colors duration-300 ${
                strength >= i ? (strength === 1 ? "bg-bad" : strength === 2 ? "bg-warn" : "bg-ok") : "bg-surface-3"}`} />
            ))}
          </span>
        </Field>
        {error && <Notice tone="bad">{error}</Notice>}
        <Button type="submit" loading={busy} className="h-10 w-full">{busy ? "Creating account…" : "Create account"}</Button>
      </form>
      <p className="mt-6 text-center text-sm text-fg-3">
        Already have an account? <Link href="/login" className="font-medium text-brand-ink hover:underline">Log in</Link>
      </p>
    </AuthCard>
  );
}
