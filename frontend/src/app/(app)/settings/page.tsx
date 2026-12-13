"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";

import { useConfirm } from "@/components/confirm";
import { GearIcon, LogOutIcon } from "@/components/icons";
import { useSession } from "@/components/session-provider";
import { useToast } from "@/components/toaster";
import { Avatar, Badge, Button, Card, ErrorState, Field, LoadingState, Notice, Page, inputClass } from "@/components/ui";
import { ApiError, apiPatch, apiPost } from "@/lib/api";
import { apiDate } from "@/lib/dates";
import { useApi } from "@/lib/use-api";
import type { WorkspaceInfo } from "@/lib/types";

export default function WorkspaceSettingsPage() {
  const { can, refresh, me } = useSession();
  const router = useRouter();
  const toast = useToast();
  const confirm = useConfirm();
  const ws = useApi<WorkspaceInfo>("/api/workspace");
  const [name, setName] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const save = async (e: React.FormEvent) => {
    e.preventDefault();
    if (name === null) return;
    setBusy(true);
    setError(null);
    try {
      await apiPatch("/api/workspace", { name });
      setName(null);
      ws.reload();
      await refresh();
      toast({ title: "Workspace renamed", description: `It is now called ${name}.` });
    } catch (err) {
      setError(err instanceof ApiError ? err.message : String(err));
    } finally {
      setBusy(false);
    }
  };

  const leave = async () => {
    const ok = await confirm({
      title: "Leave this workspace?",
      body: "You lose access straight away and need a new invite key to come back. Your past work stays in the workspace.",
      confirmLabel: "Leave workspace",
    });
    if (!ok) return;
    try {
      await apiPost("/api/workspace/leave");
      await refresh();
      router.replace("/welcome");
    } catch (err) {
      setError(err instanceof ApiError ? err.message : String(err));
    }
  };

  return (
    <Page>
      {ws.loading && !ws.data && <LoadingState rows={1} />}
      {ws.error && <ErrorState error={ws.error} />}
      {ws.data && (
        <div className="space-y-6">
          <Card title="Workspace" icon={<GearIcon />}>
            <div className="flex flex-wrap items-start gap-5">
              <Avatar name={name ?? ws.data.name} size="xl" shape="custom" className="rounded-2xl" />
              <form onSubmit={save} className="min-w-0 flex-1 basis-64">
                <Field label="Name">
                  <input
                    value={name ?? ws.data.name}
                    onChange={(e) => setName(e.target.value)}
                    disabled={!can("workspace.manage")}
                    minLength={2}
                    maxLength={100}
                    className={inputClass}
                  />
                </Field>
                {can("workspace.manage") && (
                  <Button type="submit" loading={busy} disabled={name === null || name === ws.data.name} className="mt-3">
                    {busy ? "Saving…" : "Save name"}
                  </Button>
                )}
              </form>
            </div>
            <dl className="mt-6 grid gap-x-6 gap-y-3 border-t border-line pt-5 text-sm sm:grid-cols-[10rem_1fr]">
              <dt className="text-fg-3">Owner</dt><dd className="font-medium text-fg">{ws.data.owner_name}</dd>
              <dt className="text-fg-3">Members</dt><dd className="font-medium tabular-nums text-fg">{ws.data.member_count}</dd>
              <dt className="text-fg-3">Created</dt>
              <dd className="text-fg">{apiDate(ws.data.created_at).toLocaleDateString(undefined, { day: "numeric", month: "long", year: "numeric" })}</dd>
              <dt className="text-fg-3">Your permissions</dt>
              <dd>
                {ws.data.you.is_owner ? (
                  <Badge tone="violet">All (you are the owner)</Badge>
                ) : ws.data.you.permissions.length ? (
                  <span className="flex flex-wrap gap-1">
                    {ws.data.you.permissions.map((p) => <Badge key={p}><code className="font-mono text-[11px]">{p}</code></Badge>)}
                  </span>
                ) : (
                  <span className="text-fg-2">Basic member access</span>
                )}
              </dd>
            </dl>
          </Card>
          {error && <Notice tone="bad">{error}</Notice>}
          {!me?.user.is_owner && (
            <Card title="Leave workspace" icon={<LogOutIcon />} className="border-bad-line">
              <p className="text-sm text-fg-2">You lose access straight away. Your past work stays in the workspace.</p>
              <Button variant="danger" onClick={leave} className="mt-4">Leave workspace</Button>
            </Card>
          )}
        </div>
      )}
    </Page>
  );
}
