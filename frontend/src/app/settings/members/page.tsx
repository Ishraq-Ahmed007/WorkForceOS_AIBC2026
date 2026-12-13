"use client";

import { useMemo, useState } from "react";

import { useSession } from "@/components/session-provider";
import { SettingsNav } from "@/components/settings-nav";
import { Badge, Button, Card, EmptyState, ErrorState, LoadingState, PageHeader, cx, inputClass } from "@/components/ui";
import { ApiError, apiPost } from "@/lib/api";
import { apiDate } from "@/lib/dates";
import { useApi } from "@/lib/use-api";
import type { Department, EmployeeSummary, InviteInfo, MemberInfo, RoleInfo } from "@/lib/types";

function RoleBadge({ role }: { role: Pick<RoleInfo, "name" | "color"> }) {
  return (
    <span className="inline-flex items-center gap-1 rounded-full bg-slate-100 px-2 py-0.5 text-xs font-medium text-slate-700">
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
        return (
          <label key={r.id} title={allowed ? undefined : "This role has permissions you don't have"}
            className={cx("inline-flex items-center gap-1.5 rounded-lg border px-2 py-1 text-sm", allowed ? "border-slate-300" : "border-slate-200 opacity-50")}>
            <input type="checkbox" disabled={!allowed} checked={selected.includes(r.id)}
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

  const run = async (fn: () => Promise<unknown>) => {
    setBusy(true);
    setError(null);
    try {
      await fn();
      members.reload();
      invites.reload();
      roles.reload();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : String(err));
    } finally {
      setBusy(false);
    }
  };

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
    });
  };

  const copy = async (code: string) => {
    try {
      await navigator.clipboard.writeText(code);
      setCopied(true);
    } catch {
      setCopied(false);
    }
  };

  return (
    <div className="max-w-5xl">
      <PageHeader title="Settings" subtitle="Invite people with a unique key, then give them roles for their position." />
      <SettingsNav />
      {error && <p role="alert" className="mb-4 rounded-lg bg-rose-50 px-3 py-2 text-sm text-rose-800">{error}</p>}

      {mayInvite && (
        <Card title="Invite someone" className="mb-6">
          {created?.code && (
            <div className="mb-5 rounded-xl border border-emerald-200 bg-emerald-50 p-4" role="status">
              <p className="text-sm font-medium text-emerald-900">
                Invite key created{created.note ? ` (${created.note})` : ""}. Copy it now: it is shown only once.
              </p>
              <div className="mt-2 flex flex-wrap items-center gap-2">
                <code className="rounded-lg bg-white px-3 py-2 font-mono text-base tracking-wider text-slate-900 ring-1 ring-emerald-200">{created.code}</code>
                <Button variant="secondary" onClick={() => copy(created.code!)}>{copied ? "Copied" : "Copy"}</Button>
              </div>
              <p className="mt-2 text-xs text-emerald-800">
                They sign up at AgentAxis, choose “Join with a key” and paste it. Valid until {apiDate(created.expires_at).toLocaleDateString()},
                {created.max_uses === 1 ? " for one person." : ` for up to ${created.max_uses} people.`}
              </p>
            </div>
          )}
          <form onSubmit={createInvite} className="grid gap-4 md:grid-cols-2">
            <label className="text-sm font-medium text-slate-700">
              Who is it for? <span className="font-normal text-slate-400">(a note for you)</span>
              <input value={form.note} maxLength={120} onChange={(e) => setForm({ ...form, note: e.target.value })}
                placeholder="e.g. Rafi, video editor" className={inputClass} />
            </label>
            <label className="text-sm font-medium text-slate-700">
              Existing work profile <span className="font-normal text-slate-400">(optional)</span>
              <select value={form.employee_id} onChange={(e) => setForm({ ...form, employee_id: e.target.value })} className={inputClass}>
                <option value="">A new profile</option>
                {freeProfiles.map((e) => <option key={e.id} value={e.id}>{e.name} ({e.title})</option>)}
              </select>
            </label>
            {!form.employee_id && (
              <>
                <label className="text-sm font-medium text-slate-700">
                  Position
                  <input value={form.title} maxLength={100} onChange={(e) => setForm({ ...form, title: e.target.value })}
                    placeholder="e.g. Video Editor" className={inputClass} />
                </label>
                <label className="text-sm font-medium text-slate-700">
                  Department
                  <select value={form.department_id} onChange={(e) => setForm({ ...form, department_id: e.target.value })} className={inputClass}>
                    <option value="">None</option>
                    {departments.data?.map((d) => <option key={d.id} value={d.id}>{d.name}</option>)}
                  </select>
                </label>
              </>
            )}
            <div className="md:col-span-2">
              <p className="text-sm font-medium text-slate-700">Roles on joining <span className="font-normal text-slate-400">(none = the default role)</span></p>
              <div className="mt-2">
                {roles.data && <RolePicker roles={roles.data} selected={form.role_ids} mayGrant={mayGrant}
                  onChange={(ids) => setForm({ ...form, role_ids: ids })} />}
              </div>
            </div>
            <label className="text-sm font-medium text-slate-700">
              Can be used by
              <select value={form.employee_id ? 1 : form.max_uses} disabled={!!form.employee_id}
                onChange={(e) => setForm({ ...form, max_uses: Number(e.target.value) })} className={inputClass}>
                {[1, 5, 10, 25].map((n) => <option key={n} value={n}>{n === 1 ? "One person" : `Up to ${n} people`}</option>)}
              </select>
            </label>
            <label className="text-sm font-medium text-slate-700">
              Expires after
              <select value={form.expires_in_days} onChange={(e) => setForm({ ...form, expires_in_days: Number(e.target.value) })} className={inputClass}>
                {[1, 3, 7, 14, 30].map((n) => <option key={n} value={n}>{n} day{n > 1 ? "s" : ""}</option>)}
              </select>
            </label>
            <div className="md:col-span-2">
              <Button type="submit" disabled={busy}>Create invite key</Button>
            </div>
          </form>
        </Card>
      )}

      <Card title={`Members${members.data ? ` (${members.data.length})` : ""}`} className="mb-6">
        {members.loading && <LoadingState />}
        {members.error && <ErrorState error={members.error} />}
        {members.data && (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead className="text-xs uppercase tracking-wide text-slate-500">
                <tr><th className="py-2 pr-4">Name</th><th className="py-2 pr-4">Position</th><th className="py-2 pr-4">Roles</th>
                  <th className="py-2 pr-4">Joined</th>{mayManage && <th className="py-2" />}</tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {members.data.map((m) => (
                  <tr key={m.id} className="align-top">
                    <td className="py-3 pr-4">
                      <p className="font-medium text-slate-800">{m.name}</p>
                      {m.email && <p className="text-xs text-slate-500">{m.email}</p>}
                    </td>
                    <td className="py-3 pr-4 text-slate-600">{m.title ?? "–"}{m.department && <span className="text-slate-400"> · {m.department}</span>}</td>
                    <td className="py-3 pr-4">
                      {editing?.id === m.id && roles.data ? (
                        <div className="space-y-2">
                          <RolePicker roles={roles.data} selected={editing.role_ids} mayGrant={mayGrant}
                            onChange={(ids) => setEditing({ id: m.id, role_ids: ids })} />
                          <div className="flex gap-2">
                            <Button disabled={busy} onClick={() => run(async () => {
                              await apiPost(`/api/members/${m.id}/roles`, { role_ids: editing.role_ids });
                              setEditing(null);
                            })}>Save roles</Button>
                            <Button variant="secondary" onClick={() => setEditing(null)}>Cancel</Button>
                          </div>
                        </div>
                      ) : (
                        <div className="flex flex-wrap gap-1">
                          {m.is_owner && <Badge tone="violet">Owner</Badge>}
                          {m.roles.map((r) => <RoleBadge key={r.id} role={r} />)}
                        </div>
                      )}
                    </td>
                    <td className="py-3 pr-4 text-slate-500">{apiDate(m.joined_at).toLocaleDateString()}</td>
                    {mayManage && (
                      <td className="py-3 text-right">
                        {!m.is_owner && m.id !== me?.user.id && editing?.id !== m.id && (
                          <div className="flex justify-end gap-2">
                            <Button variant="secondary" onClick={() => setEditing({ id: m.id, role_ids: m.roles.map((r) => r.id) })}>Roles</Button>
                            <Button variant="danger" disabled={busy} onClick={() => {
                              if (window.confirm(`Remove ${m.name} from the workspace? They lose access immediately.`)) {
                                void run(() => apiPost(`/api/members/${m.id}/remove`));
                              }
                            }}>Remove</Button>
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
        <Card title="Invite keys">
          {invites.data && invites.data.length === 0 && <EmptyState>No invite keys yet.</EmptyState>}
          {invites.data && invites.data.length > 0 && (
            <div className="overflow-x-auto">
              <table className="w-full text-left text-sm">
                <thead className="text-xs uppercase tracking-wide text-slate-500">
                  <tr><th className="py-2 pr-4">Key</th><th className="py-2 pr-4">For</th><th className="py-2 pr-4">Roles</th>
                    <th className="py-2 pr-4">Used</th><th className="py-2 pr-4">Expires</th><th className="py-2 pr-4">State</th><th /></tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {invites.data.map((i) => (
                    <tr key={i.id}>
                      <td className="py-2 pr-4 font-mono text-slate-700">…{i.hint}</td>
                      <td className="py-2 pr-4 text-slate-700">{i.employee_name ?? i.note ?? "–"}{i.title && <span className="text-slate-400"> · {i.title}</span>}</td>
                      <td className="py-2 pr-4 text-slate-600">{i.roles.join(", ") || "Default"}</td>
                      <td className="py-2 pr-4 tabular-nums text-slate-600">{i.uses}/{i.max_uses}</td>
                      <td className="py-2 pr-4 text-slate-600">{apiDate(i.expires_at).toLocaleDateString()}</td>
                      <td className="py-2 pr-4"><Badge tone={STATE_TONE[i.state]}>{i.state}</Badge></td>
                      <td className="py-2 text-right">
                        {i.state === "active" && (
                          <Button variant="danger" disabled={busy} onClick={() => run(() => apiPost(`/api/invites/${i.id}/revoke`))}>Revoke</Button>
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
    </div>
  );
}
