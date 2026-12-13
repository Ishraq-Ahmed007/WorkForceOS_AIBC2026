"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";

import { useSession } from "@/components/session-provider";
import { Button, Card, PageHeader, inputClass } from "@/components/ui";
import { ApiError, apiPost } from "@/lib/api";

export default function AccountPage() {
  const { session, logout } = useSession();
  const router = useRouter();
  const [current, setCurrent] = useState("");
  const [next, setNext] = useState("");
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState<{ ok: boolean; text: string } | null>(null);

  const change = async (e: React.FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setMessage(null);
    try {
      await apiPost("/api/auth/password", { current_password: current, new_password: next });
      setCurrent("");
      setNext("");
      setMessage({ ok: true, text: "Password changed. You were logged out everywhere else." });
    } catch (err) {
      setMessage({ ok: false, text: err instanceof ApiError ? err.message : String(err) });
    } finally {
      setBusy(false);
    }
  };

  if (!session) return null;
  return (
    <div className="mx-auto max-w-xl space-y-6">
      <PageHeader title="Your account" subtitle="Your login is shared by every workspace you belong to." />
      <Card title="Profile">
        <dl className="grid grid-cols-3 gap-2 text-sm">
          <dt className="text-slate-500">Name</dt><dd className="col-span-2 font-medium text-slate-800">{session.account.name}</dd>
          <dt className="text-slate-500">Email</dt><dd className="col-span-2 font-medium text-slate-800">{session.account.email}</dd>
          <dt className="text-slate-500">Workspaces</dt>
          <dd className="col-span-2 text-slate-800">{session.workspaces.map((w) => w.name).join(", ") || "None yet"}</dd>
        </dl>
      </Card>
      <Card title="Change password">
        <form onSubmit={change}>
          <label className="block text-sm font-medium text-slate-700">
            Current password
            <input type="password" required autoComplete="current-password" value={current} onChange={(e) => setCurrent(e.target.value)} className={inputClass} />
          </label>
          <label className="mt-3 block text-sm font-medium text-slate-700">
            New password
            <input type="password" required minLength={8} maxLength={128} autoComplete="new-password" value={next} onChange={(e) => setNext(e.target.value)} className={inputClass} />
          </label>
          {message && (
            <p role="status" className={`mt-3 rounded-lg px-3 py-2 text-sm ${message.ok ? "bg-emerald-50 text-emerald-800" : "bg-rose-50 text-rose-800"}`}>
              {message.text}
            </p>
          )}
          <Button type="submit" disabled={busy} className="mt-4">{busy ? "Saving…" : "Change password"}</Button>
        </form>
      </Card>
      <Button variant="secondary" onClick={async () => { await logout(); router.replace("/login"); }}>Log out</Button>
    </div>
  );
}
