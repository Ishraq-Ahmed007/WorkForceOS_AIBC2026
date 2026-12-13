"use client";

import { useState } from "react";

import { useSession } from "@/components/session-provider";
import { SettingsNav } from "@/components/settings-nav";
import { Badge, Button, Card, ErrorState, LoadingState, PageHeader, cx, inputClass } from "@/components/ui";
import { ApiError, apiDelete, apiPatch, apiPost } from "@/lib/api";
import { useApi } from "@/lib/use-api";
import type { PermissionInfo, RoleInfo } from "@/lib/types";

type Draft = { id: number | null; name: string; color: string; permissions: string[] };

export default function RolesPage() {
  const { can, me } = useSession();
  const mayEdit = can("roles.manage");
  const customRoles = !!me?.plan.features.custom_roles;
  const roles = useApi<RoleInfo[]>("/api/roles");
  const catalog = useApi<PermissionInfo[]>("/api/permissions");
  const [draft, setDraft] = useState<Draft | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const mine = new Set(me?.user.permissions ?? []);
  const mayToggle = (p: string) => !!me?.user.is_owner || mine.has(p);

  const save = async () => {
    if (!draft) return;
    setBusy(true);
    setError(null);
    try {
      const body = { name: draft.name, color: draft.color, permissions: draft.permissions };
      if (draft.id === null) await apiPost("/api/roles", body);
      else await apiPatch(`/api/roles/${draft.id}`, body);
      setDraft(null);
      roles.reload();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : String(err));
    } finally {
      setBusy(false);
    }
  };

  const remove = async (r: RoleInfo) => {
    if (!window.confirm(`Delete the role “${r.name}”? ${r.member_count} member(s) lose its permissions.`)) return;
    setError(null);
    try {
      await apiDelete(`/api/roles/${r.id}`);
      roles.reload();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : String(err));
    }
  };

  return (
    <div className="max-w-5xl">
      <PageHeader title="Settings" subtitle="Roles bundle permissions. A member's permissions are those of all their roles." />
      <SettingsNav />
      {error && <p role="alert" className="mb-4 rounded-lg bg-rose-50 px-3 py-2 text-sm text-rose-800">{error}</p>}
      {mayEdit && !customRoles && (
        <p className="mb-4 rounded-lg bg-amber-50 px-3 py-2 text-sm text-amber-900">
          The {me?.plan.name} plan uses the three standard roles. You can rename them; creating, deleting or changing
          the permissions of roles needs a paid plan (Settings → Plan).
        </p>
      )}

      {draft && catalog.data && (
        <Card title={draft.id === null ? "New role" : `Edit “${draft.name}”`} className="mb-6">
          <div className="grid gap-4 md:grid-cols-[1fr_auto]">
            <label className="text-sm font-medium text-slate-700">
              Name
              <input value={draft.name} maxLength={50} onChange={(e) => setDraft({ ...draft, name: e.target.value })} className={inputClass} />
            </label>
            <label className="text-sm font-medium text-slate-700">
              Colour
              <input type="color" value={draft.color} onChange={(e) => setDraft({ ...draft, color: e.target.value })}
                className="mt-1 block h-10 w-16 rounded-lg border border-slate-300" />
            </label>
          </div>
          <fieldset className="mt-4" disabled={!customRoles}>
            <legend className="text-sm font-medium text-slate-700">Permissions</legend>
            <div className="mt-2 grid gap-2 md:grid-cols-2">
              {catalog.data.map((p) => (
                <label key={p.name} className={cx("flex items-start gap-2 rounded-lg border border-slate-200 p-2 text-sm",
                  !mayToggle(p.name) && "opacity-50")} title={mayToggle(p.name) ? undefined : "You don't have this permission yourself"}>
                  <input type="checkbox" className="mt-0.5" disabled={!mayToggle(p.name)} checked={draft.permissions.includes(p.name)}
                    onChange={(e) => setDraft({ ...draft, permissions: e.target.checked
                      ? [...draft.permissions, p.name] : draft.permissions.filter((x) => x !== p.name) })} />
                  <span>
                    <span className="block text-slate-800">{p.description}</span>
                    <span className="font-mono text-xs text-slate-400">{p.name}</span>
                  </span>
                </label>
              ))}
            </div>
          </fieldset>
          <div className="mt-4 flex gap-2">
            <Button onClick={save} disabled={busy || !draft.name.trim()}>{busy ? "Saving…" : "Save role"}</Button>
            <Button variant="secondary" onClick={() => setDraft(null)}>Cancel</Button>
          </div>
        </Card>
      )}

      <Card title="Roles" action={mayEdit && customRoles && !draft ? (
        <Button onClick={() => setDraft({ id: null, name: "", color: "#0f766e", permissions: [] })}>New role</Button>
      ) : undefined}>
        {roles.loading && <LoadingState />}
        {roles.error && <ErrorState error={roles.error} />}
        <ul className="divide-y divide-slate-100">
          {roles.data?.map((r) => (
            <li key={r.id} className="flex items-start justify-between gap-3 py-3">
              <div className="min-w-0 flex-1">
                <p className="flex items-center gap-2 font-medium text-slate-800">
                  <span className="h-3 w-3 rounded-full" style={{ backgroundColor: r.color }} />
                  {r.name}
                  {r.is_default && <Badge>given to people who join</Badge>}
                  <span className="text-xs font-normal text-slate-500">{r.member_count} member(s)</span>
                </p>
                <p className="mt-1 text-xs text-slate-500">
                  {r.permissions.length ? r.permissions.join(" · ") : "Basic member access only"}
                </p>
              </div>
              {mayEdit && !draft && (
                <div className="flex shrink-0 gap-2">
                  <Button variant="secondary" onClick={() => setDraft({ id: r.id, name: r.name, color: r.color, permissions: r.permissions })}>Edit</Button>
                  {!r.is_default && customRoles && <Button variant="danger" onClick={() => remove(r)}>Delete</Button>}
                </div>
              )}
            </li>
          ))}
        </ul>
        <p className="mt-4 text-xs text-slate-500">
          Everyone can see the workspace, its people and projects, work on their own tasks, see the reviews of their
          own work and record their own leave. The owner always has every permission.
        </p>
      </Card>
    </div>
  );
}
