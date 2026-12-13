"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";

import { KeyIcon, LogOutIcon, UserIcon } from "@/components/icons";
import { useSession } from "@/components/session-provider";
import { useToast } from "@/components/toaster";
import { Avatar, Badge, Button, Card, Field, Notice, Page, PageHeader, inputClass } from "@/components/ui";
import { ApiError, apiPost } from "@/lib/api";

export default function AccountPage() {
  const { session, logout, workspaceId } = useSession();
  const router = useRouter();
  const toast = useToast();
  const [current, setCurrent] = useState("");
  const [next, setNext] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const change = async (e: React.FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await apiPost("/api/auth/password", { current_password: current, new_password: next });
      setCurrent("");
      setNext("");
      toast({ title: "Password changed", description: "You were logged out everywhere else." });
    } catch (err) {
      setError(err instanceof ApiError ? err.message : String(err));
    } finally {
      setBusy(false);
    }
  };

  if (!session) return null;
  return (
    <Page width="max-w-2xl">
      <PageHeader title="Your account" subtitle="Your login is shared by every workspace you belong to." />
      <div className="space-y-6">
        <Card title="Profile" icon={<UserIcon />}>
          <div className="flex items-center gap-4">
            <Avatar name={session.account.name} size="xl" />
            <div className="min-w-0">
              <p className="truncate text-lg font-semibold text-fg">{session.account.name}</p>
              <p className="truncate text-sm text-fg-3">{session.account.email}</p>
            </div>
          </div>
          <div className="mt-5 border-t border-line pt-4">
            <p className="text-xs font-medium text-fg-3">Workspaces</p>
            <div className="mt-2 flex flex-wrap gap-2">
              {session.workspaces.length === 0 && <span className="text-sm text-fg-3">None yet</span>}
              {session.workspaces.map((w) => (
                <span key={w.id} className="inline-flex items-center gap-2 rounded-xl border border-line bg-surface-2 py-1 pl-1 pr-2.5 text-sm text-fg">
                  <Avatar name={w.name} size="sm" shape="square" className="rounded-lg" />
                  {w.name}
                  {w.is_owner && <Badge tone="violet">Owner</Badge>}
                  {w.id === workspaceId && <Badge tone="brand">Open now</Badge>}
                </span>
              ))}
            </div>
          </div>
        </Card>

        <Card title="Change password" icon={<KeyIcon />} description="Changing it logs you out on every other device.">
          <form onSubmit={change} className="space-y-4">
            <Field label="Current password">
              <input type="password" required autoComplete="current-password" value={current} onChange={(e) => setCurrent(e.target.value)} className={inputClass} />
            </Field>
            <Field label="New password" hint="At least 8 characters.">
              <input type="password" required minLength={8} maxLength={128} autoComplete="new-password" value={next} onChange={(e) => setNext(e.target.value)} className={inputClass} />
            </Field>
            {error && <Notice tone="bad">{error}</Notice>}
            <Button type="submit" loading={busy}>{busy ? "Saving…" : "Change password"}</Button>
          </form>
        </Card>

        <Button variant="secondary" icon={<LogOutIcon />} onClick={async () => { await logout(); router.replace("/login"); }}>
          Log out
        </Button>
      </div>
    </Page>
  );
}
