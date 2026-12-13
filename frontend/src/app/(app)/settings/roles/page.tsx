"use client";

import { useState } from "react";

import { useConfirm } from "@/components/confirm";
import { KeyIcon, PlusIcon } from "@/components/icons";
import { useSession } from "@/components/session-provider";
import { useToast } from "@/components/toaster";
import { Badge, Button, Card, ErrorState, Field, LoadingState, Notice, Page, cx, inputClass } from "@/components/ui";
import { ApiError, apiDelete, apiPatch, apiPost } from "@/lib/api";
import { useApi } from "@/lib/use-api";
import type { PermissionInfo, RoleInfo } from "@/lib/types";

type Draft = { id: number | null; name: string; color: string; permissions: string[] };

export default function RolesPage() {
  const { can, me } = useSession();
  const toast = useToast();
  const confirm = useConfirm();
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
      toast({ title: draft.id === null ? `Role “${draft.name}” created` : `Role “${draft.name}” saved` });
      setDraft(null);
      roles.reload();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : String(err));
    } finally {
      setBusy(false);
    }
  };

  const remove = async (r: RoleInfo) => {
    const ok = await confirm({
      title: `Delete the role “${r.name}”?`,
      body: `${r.member_count} member${r.member_count === 1 ? "" : "s"} lose${r.member_count === 1 ? "s" : ""} its permissions. This can't be undone.`,
      confirmLabel: "Delete role",
    });
    if (!ok) return;
    setError(null);
    try {
      await apiDelete(`/api/roles/${r.id}`);
      toast({ title: `Role “${r.name}” deleted`, tone: "info" });
      roles.reload();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : String(err));
    }
  };

  return (
    <Page>
      {error && <Notice tone="bad" className="mb-5">{error}</Notice>}
      {mayEdit && !customRoles && (
        <Notice tone="warn" className="mb-5">
          The {me?.plan.name} plan uses the three standard roles. You can rename them; creating, deleting or changing
          the permissions of roles needs a paid plan (Settings → Plan).
        </Notice>
      )}

      {draft && catalog.data && (
        <Card title={draft.id === null ? "New role" : `Edit “${draft.name}”`} icon={<KeyIcon />} className="aa-pop mb-6">
          <div className="grid gap-4 md:grid-cols-[1fr_auto]">
            <Field label="Name">
              <input value={draft.name} maxLength={50} onChange={(e) => setDraft({ ...draft, name: e.target.value })} className={inputClass} />
            </Field>
            <Field label="Colour">
              <input type="color" value={draft.color} onChange={(e) => setDraft({ ...draft, color: e.target.value })}
                className="mt-1.5 block h-[38px] w-16 cursor-pointer rounded-lg border border-line-strong bg-surface p-1" />
            </Field>
          </div>
          <fieldset className="mt-5" disabled={!customRoles}>
            <legend className="text-sm font-medium text-fg-2">Permissions</legend>
            <div className="mt-2 grid gap-2 md:grid-cols-2">
              {catalog.data.map((p) => {
                const on = draft.permissions.includes(p.name);
                return (
                  <label key={p.name} title={mayToggle(p.name) ? undefined : "You don't have this permission yourself"}
                    className={cx(
                      "flex cursor-pointer items-start gap-2.5 rounded-xl border p-3 text-sm transition-colors",
                      on ? "border-brand-line bg-brand-soft" : "border-line hover:bg-surface-2",
                      !mayToggle(p.name) && "cursor-not-allowed opacity-50",
                    )}>
                    <input type="checkbox" className="mt-0.5 h-4 w-4 accent-[var(--aa-brand)]" disabled={!mayToggle(p.name)} checked={on}
                      onChange={(e) => setDraft({ ...draft, permissions: e.target.checked
                        ? [...draft.permissions, p.name] : draft.permissions.filter((x) => x !== p.name) })} />
                    <span>
                      <span className="block text-fg">{p.description}</span>
                      <span className="font-mono text-xs text-fg-3">{p.name}</span>
                    </span>
                  </label>
                );
              })}
            </div>
          </fieldset>
          <div className="mt-5 flex gap-2">
            <Button onClick={save} loading={busy} disabled={!draft.name.trim()}>{busy ? "Saving…" : "Save role"}</Button>
            <Button variant="ghost" onClick={() => setDraft(null)}>Cancel</Button>
          </div>
        </Card>
      )}

      <Card title="Roles" icon={<KeyIcon />} action={mayEdit && customRoles && !draft ? (
        <Button size="sm" icon={<PlusIcon />} onClick={() => setDraft({ id: null, name: "", color: "#0f766e", permissions: [] })}>New role</Button>
      ) : undefined}>
        {roles.loading && !roles.data && <LoadingState rows={1} />}
        {roles.error && <ErrorState error={roles.error} />}
        <ul className="aa-stagger divide-y divide-line">
          {roles.data?.map((r, i) => (
            <li key={r.id} style={{ "--i": i } as React.CSSProperties} className="flex items-start justify-between gap-3 py-3.5 first:pt-0 last:pb-0">
              <div className="min-w-0 flex-1">
                <p className="flex flex-wrap items-center gap-2 font-medium text-fg">
                  <span className="h-3 w-3 rounded-full ring-2 ring-surface" style={{ backgroundColor: r.color }} />
                  {r.name}
                  {r.is_default && <Badge tone="brand">given to people who join</Badge>}
                  <span className="text-xs font-normal text-fg-3">{r.member_count} member{r.member_count === 1 ? "" : "s"}</span>
                </p>
                <div className="mt-2 flex flex-wrap gap-1">
                  {r.permissions.length
                    ? r.permissions.map((p) => <Badge key={p}><code className="font-mono text-[11px]">{p}</code></Badge>)
                    : <span className="text-xs text-fg-3">Basic member access only</span>}
                </div>
              </div>
              {mayEdit && !draft && (
                <div className="flex shrink-0 gap-2">
                  <Button size="sm" variant="secondary" onClick={() => setDraft({ id: r.id, name: r.name, color: r.color, permissions: r.permissions })}>Edit</Button>
                  {!r.is_default && customRoles && <Button size="sm" variant="danger" onClick={() => void remove(r)}>Delete</Button>}
                </div>
              )}
            </li>
          ))}
        </ul>
        <p className="mt-5 border-t border-line pt-4 text-xs leading-relaxed text-fg-3">
          Everyone can see the workspace, its people and projects, work on their own tasks, see the reviews of their
          own work and record their own leave. The owner always has every permission.
        </p>
      </Card>
    </Page>
  );
}
