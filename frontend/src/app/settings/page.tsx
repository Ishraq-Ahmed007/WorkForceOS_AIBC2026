"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";

import { useSession } from "@/components/session-provider";
import { SettingsNav } from "@/components/settings-nav";
import { Button, Card, ErrorState, LoadingState, PageHeader, inputClass } from "@/components/ui";
import { ApiError, apiPatch, apiPost } from "@/lib/api";
import { apiDate } from "@/lib/dates";
import { useApi } from "@/lib/use-api";
import type { WorkspaceInfo } from "@/lib/types";

export default function WorkspaceSettingsPage() {
  const { can, refresh, me } = useSession();
  const router = useRouter();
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
    } catch (err) {
      setError(err instanceof ApiError ? err.message : String(err));
    } finally {
      setBusy(false);
    }
  };

  const leave = async () => {
    if (!window.confirm("Leave this workspace? You'll need a new invite key to come back.")) return;
    try {
      await apiPost("/api/workspace/leave");
      await refresh();
      router.replace("/welcome");
    } catch (err) {
      setError(err instanceof ApiError ? err.message : String(err));
    }
  };

  return (
    <div className="max-w-3xl">
      <PageHeader title="Settings" subtitle="Manage this workspace, its members, roles and plan." />
      <SettingsNav />
      {ws.loading && <LoadingState />}
      {ws.error && <ErrorState error={ws.error} />}
      {ws.data && (
        <div className="space-y-6">
          <Card title="Workspace">
            <form onSubmit={save}>
              <label className="block text-sm font-medium text-slate-700">
                Name
                <input
                  value={name ?? ws.data.name}
                  onChange={(e) => setName(e.target.value)}
                  disabled={!can("workspace.manage")}
                  minLength={2}
                  maxLength={100}
                  className={inputClass}
                />
              </label>
              {can("workspace.manage") && (
                <Button type="submit" disabled={busy || name === null || name === ws.data.name} className="mt-3">
                  {busy ? "Saving…" : "Save name"}
                </Button>
              )}
            </form>
            <dl className="mt-5 grid grid-cols-3 gap-2 text-sm">
              <dt className="text-slate-500">Owner</dt><dd className="col-span-2 text-slate-800">{ws.data.owner_name}</dd>
              <dt className="text-slate-500">Members</dt><dd className="col-span-2 text-slate-800">{ws.data.member_count}</dd>
              <dt className="text-slate-500">Created</dt>
              <dd className="col-span-2 text-slate-800">{apiDate(ws.data.created_at).toLocaleDateString()}</dd>
              <dt className="text-slate-500">Your permissions</dt>
              <dd className="col-span-2 text-slate-800">
                {ws.data.you.is_owner ? "All (you are the owner)" : ws.data.you.permissions.join(", ") || "Basic member access"}
              </dd>
            </dl>
          </Card>
          {error && <p role="alert" className="rounded-lg bg-rose-50 px-3 py-2 text-sm text-rose-800">{error}</p>}
          {!me?.user.is_owner && (
            <Card title="Leave workspace">
              <p className="text-sm text-slate-600">You lose access straight away. Your past work stays in the workspace.</p>
              <Button variant="danger" onClick={leave} className="mt-3">Leave workspace</Button>
            </Card>
          )}
        </div>
      )}
    </div>
  );
}
