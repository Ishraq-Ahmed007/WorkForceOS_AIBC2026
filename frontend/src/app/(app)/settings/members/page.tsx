"use client";

import { useMemo, useState } from "react";

import { useConfirm } from "@/components/confirm";
import { CheckIcon, CopyIcon, KeyIcon, UsersIcon } from "@/components/icons";
import { useSession } from "@/components/session-provider";
import { useToast } from "@/components/toaster";
import {
  Avatar, Badge, Button, Card, EmptyState, ErrorState, Field, LoadingState, Notice, Page, cx, inputClass, rowClass, tableClass,
  tbodyClass, theadClass,
} from "@/components/ui";
import { ApiError, apiPost } from "@/lib/api";
import { apiDate, shortDate } from "@/lib/dates";
import { useApi } from "@/lib/use-api";
import type { Department, EmployeeSummary, InviteInfo, MemberInfo, RoleInfo } from "@/lib/types";

function RoleBadge({ role }: { role: Pick<RoleInfo, "name" | "color"> }) {
  return (
    <span className="inline-flex items-center gap-1.5 rounded-full border border-line bg-surface-2 px-2 py-0.5 text-xs font-medium text-fg-2">
      <span className="h-2 w-2 rounded-full" style={{ backgroundColor: role.color }} />
      {role.name}
    </span>
  );
}

const STATE_TONE = { active: "green", used: "slate", expired: "amber", revoked: "red" } as const;

function RolePicker({ roles, selected, onChange, mayGrant }: {
  roles: RoleInfo[];
  selected: number[];
  onChange: (ids: number[]) => void;
  mayGrant: (r: RoleInfo) => boolean;
}) {
  return (
    <div className="flex flex-wrap gap-2">
      {roles.map((r) => {
        const allowed = mayGrant(r);
        const on = selected.includes(r.id);
        return (
          <label key={r.id} title={allowed ? undefined : "This role has permissions you don't have"}
            className={cx(
              "inline-flex cursor-pointer items-center gap-2 rounded-lg border px-2.5 py-1.5 text-sm transition-colors",
              on ? "border-brand-line bg-brand-soft text-fg" : "border-line-strong bg-surface text-fg-2 hover:bg-surface-2",
              !allowed && "cursor-not-allowed opacity-50",
            )}>
            <input type="checkbox" className="h-3.5 w-3.5 accent-[var(--aa-brand)]" disabled={!allowed} checked={on}
              onChange={(e) => onChange(e.target.checked ? [...selected, r.id] : selected.filter((i) => i !== r.id))} />
            <span className="h-2 w-2 rounded-full" style={{ backgroundColor: r.color }} />
            {r.name}
          </label>
        );
      })}
    </div>
  );
}

export default function MembersPage() {
  const { can, me } = useSession();
  const toast = useToast();
  const confirm = useConfirm();
  const mayInvite = can("members.invite");
  const mayManage = can("members.manage");
  const members = useApi<MemberInfo[]>("/api/members");
  const roles = useApi<RoleInfo[]>("/api/roles");
  const invites = useApi<InviteInfo[]>(mayInvite ? "/api/invites" : null);
  const departments = useApi<Department[]>(mayInvite ? "/api/departments" : null);
  const employees = useApi<EmployeeSummary[]>(mayInvite ? "/api/employees" : null);

  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [created, setCreated] = useState<InviteInfo | null>(null);
  const [copied, setCopied] = useState(false);
  const [form, setForm] = useState({ note: "", title: "", department_id: "", employee_id: "", role_ids: [] as number[],
                                     max_uses: 1, expires_in_days: 7 });
  const [editing, setEditing] = useState<{ id: number; role_ids: number[] } | null>(null);

  const myPerms = useMemo(() => new Set(me?.user.permissions ?? []), [me]);
  const mayGrant = (r: RoleInfo) => !!me?.user.is_owner || r.permissions.every((p) => myPerms.has(p));
  // work profiles that don't belong to a member yet (people added before they had an account)
  const freeProfiles = useMemo(() => {
    const taken = new Set((members.data ?? []).map((m) => m.employee_id));
    return (employees.data ?? []).filter((e) => !taken.has(e.id));
  }, [members.data, employees.data]);

  const run = async (fn: () => Promise<unknown>, success?: Parameters<typeof toast>[0]) => {
    setBusy(true);
    setError(null);
    try {
      await fn();
      if (success) toast(success);
      members.reload();
      invites.reload();
      roles.reload();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : String(err));
    } finally {
      setBusy(false);
    }
  };

  const revoke = (id: number, undo = false) =>
    run(() => apiPost(`/api/invites/${id}/revoke`), { title: undo ? "Invite key cancelled" : "Invite key revoked", tone: "info" });

  const createInvite = (e: React.FormEvent) => {
    e.preventDefault();
    void run(async () => {
      const inv = await apiPost<InviteInfo>("/api/invites", {
        note: form.note, title: form.title || null, role_ids: form.role_ids,
        department_id: form.department_id ? Number(form.department_id) : null,
        employee_id: form.employee_id ? Number(form.employee_id) : null,
        max_uses: form.employee_id ? 1 : form.max_uses, expires_in_days: form.expires_in_days,
      });
      setCreated(inv);
      setCopied(false);
      setForm({ ...form, note: "", title: "", employee_id: "" });
      toast({
        title: "Invite key created",
        description: "Copy it now: it is shown only once.",
        action: { label: "Undo", onClick: () => { setCreated(null); void revoke(inv.id, true); } },
      });
    });
  };

  const copy = async (code: string) => {
    try {
      await navigator.clipboard.writeText(code);
      setCopied(true);
      toast({ title: "Key copied", description: "Send it to the person you're inviting.", tone: "info" });
    } catch {
      setCopied(false);
      toast({ title: "Couldn't copy", description: "Select the key and copy it by hand.", tone: "bad" });
    }
  };

  const remove = async (m: MemberInfo) => {
    const ok = await confirm({
      title: `Remove ${m.name}?`,
      body: "They lose access to this workspace immediately. Their past work stays.",
      confirmLabel: "Remove member",
    });
    if (ok) void run(() => apiPost(`/api/members/${m.id}/remove`), { title: `${m.name} was removed`, tone: "info" });
  };

  return (
    <Page>
      {error && <Notice tone="bad" className="mb-5">{error}</Notice>}

      {mayInvite && (
        <Card title="Invite someone" icon={<KeyIcon />} description="Each key is unique and sets the person's position and roles." className="mb-6">
          {created?.code && (
            <div className="aa-pop mb-6 rounded-xl border border-ok-line bg-ok-soft p-4" role="status">
              <p className="text-sm font-semibold text-ok-ink">
                Invite key created{created.note ? ` (${created.note})` : ""}. Copy it now: it is shown only once.
              </p>
              <div className="mt-3 flex flex-wrap items-center gap-2">
                <code className="rounded-lg border border-ok-line bg-surface px-3.5 py-2 font-mono text-base tracking-wider text-fg">{created.code}</code>
                <Button variant="secondary" icon={copied ? <CheckIcon /> : <CopyIcon />} onClick={() => copy(created.code!)}>
                  {copied ? "Copied" : "Copy"}
                </Button>
              </div>
              <p className="mt-2.5 text-xs text-ok-ink">
                They sign up at AgentAxis, choose “Join with a key” and paste it. Valid until {apiDate(created.expires_at).toLocaleDateString()},
                {created.max_uses === 1 ? " for one person." : ` for up to ${created.max_uses} people.`}
              </p>
            </div>
          )}
          <form onSubmit={createInvite} className="grid gap-4 md:grid-cols-2">
            <Field label="Who is it for?" optional="a note for you">
              <input value={form.note} maxLength={120} onChange={(e) => setForm({ ...form, note: e.target.value })}
                placeholder="e.g. Rafi, video editor" className={inputClass} />
            </Field>
            <Field label="Existing work profile" optional>
              <select value={form.employee_id} onChange={(e) => setForm({ ...form, employee_id: e.target.value })} className={inputClass}>
                <option value="">A new profile</option>
                {freeProfiles.map((e) => <option key={e.id} value={e.id}>{e.name} ({e.title})</option>)}
              </select>
            </Field>
            {!form.employee_id && (
              <>
                <Field label="Position">
                  <input value={form.title} maxLength={100} onChange={(e) => setForm({ ...form, title: e.target.value })}
                    placeholder="e.g. Video Editor" className={inputClass} />
                </Field>
                <Field label="Department">
                  <select value={form.department_id} onChange={(e) => setForm({ ...form, department_id: e.target.value })} className={inputClass}>
                    <option value="">None</option>
                    {departments.data?.map((d) => <option key={d.id} value={d.id}>{d.name}</option>)}
                  </select>
                </Field>
              </>
            )}
            <div className="md:col-span-2">
              <p className="text-sm font-medium text-fg-2">Roles on joining <span className="font-normal text-fg-3">(none = the default role)</span></p>
              <div className="mt-2">
                {roles.data && <RolePicker roles={roles.data} selected={form.role_ids} mayGrant={mayGrant}
                  onChange={(ids) => setForm({ ...form, role_ids: ids })} />}
              </div>
            </div>
            <Field label="Can be used by">
              <select value={form.employee_id ? 1 : form.max_uses} disabled={!!form.employee_id}
                onChange={(e) => setForm({ ...form, max_uses: Number(e.target.value) })} className={inputClass}>
                {[1, 5, 10, 25].map((n) => <option key={n} value={n}>{n === 1 ? "One person" : `Up to ${n} people`}</option>)}
              </select>
            </Field>
            <Field label="Expires after">
              <select value={form.expires_in_days} onChange={(e) => setForm({ ...form, expires_in_days: Number(e.target.value) })} className={inputClass}>
                {[1, 3, 7, 14, 30].map((n) => <option key={n} value={n}>{n} day{n > 1 ? "s" : ""}</option>)}
              </select>
            </Field>
            <div className="md:col-span-2">
              <Button type="submit" icon={<KeyIcon />} loading={busy}>Create invite key</Button>
            </div>
          </form>
        </Card>
      )}

      <Card title={`Members${members.data ? ` · ${members.data.length}` : ""}`} icon={<UsersIcon />} className="mb-6" flush>
        {members.loading && !members.data && <div className="p-5"><LoadingState rows={1} /></div>}
        {members.error && <div className="p-5"><ErrorState error={members.error} /></div>}
        {members.data && (
          <div className="overflow-x-auto">
            <table className={tableClass}>
              <thead className={theadClass}>
                <tr><th className="px-5 py-2.5 font-medium">Name</th><th className="px-5 py-2.5 font-medium">Position</th>
                  <th className="px-5 py-2.5 font-medium">Roles</th><th className="px-5 py-2.5 font-medium">Joined</th>
                  {mayManage && <th className="px-5 py-2.5" />}</tr>
              </thead>
              <tbody className={tbodyClass}>
                {members.data.map((m) => (
                  <tr key={m.id} className={cx(rowClass, "align-top")}>
                    <td className="px-5 py-3">
                      <span className="flex items-center gap-3">
                        <Avatar name={m.name} size="md" />
                        <span className="min-w-0">
                          <span className="block font-medium text-fg">{m.name}</span>
                          {m.email && <span className="block text-xs text-fg-3">{m.email}</span>}
                        </span>
                      </span>
                    </td>
                    <td className="px-5 py-3 text-fg-2">{m.title ?? "–"}{m.department && <span className="text-fg-3"> · {m.department}</span>}</td>
                    <td className="px-5 py-3">
                      {editing?.id === m.id && roles.data ? (
                        <div className="aa-pop space-y-2">
                          <RolePicker roles={roles.data} selected={editing.role_ids} mayGrant={mayGrant}
                            onChange={(ids) => setEditing({ id: m.id, role_ids: ids })} />
                          <div className="flex gap-2">
                            <Button size="sm" disabled={busy} onClick={() => run(async () => {
                              await apiPost(`/api/members/${m.id}/roles`, { role_ids: editing.role_ids });
                              setEditing(null);
                            }, { title: `Roles saved for ${m.name}` })}>Save roles</Button>
                            <Button size="sm" variant="ghost" onClick={() => setEditing(null)}>Cancel</Button>
                          </div>
                        </div>
                      ) : (
                        <div className="flex flex-wrap gap-1">
                          {m.is_owner && <Badge tone="violet">Owner</Badge>}
                          {m.roles.map((r) => <RoleBadge key={r.id} role={r} />)}
                        </div>
                      )}
                    </td>
                    <td className="whitespace-nowrap px-5 py-3 text-fg-3">{shortDate(m.joined_at)}</td>
                    {mayManage && (
                      <td className="px-5 py-3 text-right">
                        {!m.is_owner && m.id !== me?.user.id && editing?.id !== m.id && (
                          <div className="flex justify-end gap-2">
                            <Button size="sm" variant="secondary" onClick={() => setEditing({ id: m.id, role_ids: m.roles.map((r) => r.id) })}>Roles</Button>
                            <Button size="sm" variant="danger" disabled={busy} onClick={() => void remove(m)}>Remove</Button>
                          </div>
                        )}
                      </td>
                    )}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>

      {mayInvite && (
        <Card title="Invite keys" icon={<KeyIcon />} flush>
          {invites.data && invites.data.length === 0 && <EmptyState icon={<KeyIcon />}>No invite keys yet.</EmptyState>}
          {invites.data && invites.data.length > 0 && (
            <div className="overflow-x-auto">
              <table className={tableClass}>
                <thead className={theadClass}>
                  <tr><th className="px-5 py-2.5 font-medium">Key</th><th className="px-5 py-2.5 font-medium">For</th>
                    <th className="px-5 py-2.5 font-medium">Roles</th><th className="px-5 py-2.5 font-medium">Used</th>
                    <th className="px-5 py-2.5 font-medium">Expires</th><th className="px-5 py-2.5 font-medium">State</th><th /></tr>
                </thead>
                <tbody className={tbodyClass}>
                  {invites.data.map((i) => (
                    <tr key={i.id} className={rowClass}>
                      <td className="px-5 py-2.5 font-mono text-fg-2">…{i.hint}</td>
                      <td className="px-5 py-2.5 text-fg">{i.employee_name ?? i.note ?? "–"}{i.title && <span className="text-fg-3"> · {i.title}</span>}</td>
                      <td className="px-5 py-2.5 text-fg-2">{i.roles.join(", ") || "Default"}</td>
                      <td className="px-5 py-2.5 tabular-nums text-fg-2">{i.uses}/{i.max_uses}</td>
                      <td className="whitespace-nowrap px-5 py-2.5 text-fg-2">{shortDate(i.expires_at)}</td>
                      <td className="px-5 py-2.5"><Badge tone={STATE_TONE[i.state]} dot>{i.state}</Badge></td>
                      <td className="px-5 py-2.5 text-right">
                        {i.state === "active" && (
                          <Button size="sm" variant="danger" disabled={busy} onClick={() => void revoke(i.id)}>Revoke</Button>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </Card>
      )}
    </Page>
  );
}
