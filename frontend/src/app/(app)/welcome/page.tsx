"use client";

// Create a workspace (you become its owner) or join one with an invite key.
// Also reachable from the "+" in the workspace rail when you already have one.

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";

import { AuthCard } from "@/components/app-shell";
import { ChevronLeftIcon, KeyIcon, PlusIcon } from "@/components/icons";
import { useSession } from "@/components/session-provider";
import { useToast } from "@/components/toaster";
import { Button, Field, Notice, Page, Segmented, cx, inputClass } from "@/components/ui";
import { ApiError, apiPost } from "@/lib/api";

export default function WelcomePage() {
  const { session, status, refresh, logout } = useSession();
  const router = useRouter();
  const toast = useToast();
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
      toast({ title: mode === "join" ? "You joined the workspace" : `${name} is ready`, description: "Welcome aboard." });
      router.replace("/dashboard");
    } catch (err) {
      setError(err instanceof ApiError ? err.message : String(err));
      setBusy(false);
    }
  };

  // In the workspace frame (the "+" in the rail) the card is centred like on the log-in screen.
  return (
    <Page width="max-w-md">
      <AuthCard
        title={session ? `Welcome, ${session.account.name.split(" ")[0]}` : "Welcome"}
        subtitle="Join your team's workspace, or create a new one for your organization."
      >
        <Segmented
          label="Join or create"
          className="w-full"
          value={mode}
          onChange={(m) => { setMode(m); setError(null); }}
          options={[
            { value: "join", label: <span className="inline-flex items-center gap-1.5"><KeyIcon className="h-4 w-4" />Join with a key</span> },
            { value: "create", label: <span className="inline-flex items-center gap-1.5"><PlusIcon className="h-4 w-4" />Create a workspace</span> },
          ]}
        />

        <form onSubmit={act} className="mt-5 space-y-4">
          {mode === "join" ? (
            <Field label="Invite key" hint="Your manager creates this key in Settings → Members.">
              <input required value={code} onChange={(e) => setCode(e.target.value)} placeholder="AXS-XXXX-XXXX-XXXX-XXXX"
                autoComplete="off" spellCheck={false} className={cx(inputClass, "font-mono uppercase tracking-wide")} />
            </Field>
          ) : (
            <>
              <Field label="Workspace name">
                <input required minLength={2} maxLength={100} value={name} onChange={(e) => setName(e.target.value)}
                  placeholder="e.g. Dhaka Pixel Studio" className={inputClass} />
              </Field>
              <Field label="Your position" optional>
                <input maxLength={100} value={title} onChange={(e) => setTitle(e.target.value)} placeholder="e.g. Founder" className={inputClass} />
              </Field>
              <p className="text-xs leading-relaxed text-fg-3">
                You become the owner. New workspaces start on the Free plan (up to 5 members and 2 active projects).
              </p>
            </>
          )}
          {error && <Notice tone="bad">{error}</Notice>}
          <Button type="submit" loading={busy} className="h-10 w-full">
            {busy ? "Please wait…" : mode === "join" ? "Join workspace" : "Create workspace"}
          </Button>
        </form>

        <div className="mt-6 flex items-center justify-between text-sm">
          {status === "ready" ? (
            <Link href="/dashboard" className="inline-flex items-center gap-1 font-medium text-brand-ink hover:underline">
              <ChevronLeftIcon /> Back to your workspace
            </Link>
          ) : <span />}
          <button type="button" onClick={async () => { await logout(); router.replace("/login"); }} className="text-fg-3 hover:text-fg">
            Log out
          </button>
        </div>
      </AuthCard>
    </Page>
  );
}
