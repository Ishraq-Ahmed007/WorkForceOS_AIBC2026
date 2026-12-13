"use client";

import { useState } from "react";

import { useSession } from "@/components/session-provider";
import { SettingsNav } from "@/components/settings-nav";
import { Badge, Button, Card, ErrorState, LoadingState, PageHeader, cx, inputClass } from "@/components/ui";
import { ApiError, apiPost } from "@/lib/api";
import { apiDate } from "@/lib/dates";
import { useApi } from "@/lib/use-api";
import type { PlanStatus } from "@/lib/types";

function limitText(value: number | null | undefined, key: string) {
  if (value === null || value === undefined) return "Unlimited";
  if (key === "storage_mb") return value >= 1024 ? `${+(value / 1024).toFixed(1)} GB` : `${value} MB`;
  return value.toLocaleString();
}

export default function PlanPage() {
  const { can, refresh } = useSession();
  const plan = useApi<PlanStatus>("/api/plan");
  const [code, setCode] = useState("");
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState<{ ok: boolean; text: string } | null>(null);

  const redeem = async (e: React.FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setMessage(null);
    try {
      const res = await apiPost<PlanStatus>("/api/plan/redeem", { code });
      setCode("");
      setMessage({ ok: true, text: `Done: this workspace is on the ${res.plan.name} plan until ${apiDate(res.period_end!).toLocaleDateString()}.` });
      plan.reload();
      await refresh();
    } catch (err) {
      setMessage({ ok: false, text: err instanceof ApiError ? err.message : String(err) });
    } finally {
      setBusy(false);
    }
  };

  const p = plan.data;
  return (
    <div className="max-w-5xl">
      <PageHeader title="Settings" subtitle="Your plan, what this workspace uses, and upgrades." />
      <SettingsNav />
      {plan.loading && <LoadingState />}
      {plan.error && <ErrorState error={plan.error} />}
      {p && (
        <div className="space-y-6">
          <Card title="Current plan">
            <div className="flex flex-wrap items-baseline gap-3">
              <p className="text-2xl font-semibold text-slate-900">{p.plan.name}</p>
              {p.expired && <Badge tone="amber">Your {p.subscribed_plan} plan expired: Free limits apply</Badge>}
              {p.period_end && !p.expired && <p className="text-sm text-slate-500">until {apiDate(p.period_end).toLocaleDateString()}</p>}
            </div>
            <div className="mt-5 grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
              {p.usage.map((u) => {
                const ratio = u.limit ? Math.min(u.used / u.limit, 1) : 0;
                return (
                  <div key={u.key} className="rounded-lg border border-slate-200 p-3">
                    <p className="text-xs font-medium uppercase tracking-wide text-slate-500">{u.label}</p>
                    <p className="mt-1 text-lg font-semibold tabular-nums text-slate-900">
                      {u.key === "storage_mb" ? limitText(u.used, u.key) : u.used.toLocaleString()} <span className="text-sm font-normal text-slate-500">/ {limitText(u.limit, u.key)}</span>
                    </p>
                    {u.limit !== null && (
                      <div className="mt-2 h-1.5 overflow-hidden rounded-full bg-slate-100" role="meter" aria-label={u.label}
                        aria-valuenow={u.used} aria-valuemin={0} aria-valuemax={u.limit}>
                        <div className={cx("h-full rounded-full", ratio >= 1 ? "bg-rose-500" : ratio >= 0.8 ? "bg-amber-500" : "bg-indigo-500")}
                          style={{ width: `${ratio * 100}%` }} />
                      </div>
                    )}
                  </div>
                );
              })}
            </div>
            <p className="mt-3 text-xs text-slate-500">Monthly allowances start again on the 1st of each month.</p>
          </Card>

          <div className="grid gap-4 lg:grid-cols-3">
            {p.catalog.map((c) => (
              <div key={c.key} className={cx("rounded-xl border bg-white p-5 shadow-sm", c.key === p.plan.key ? "border-indigo-400 ring-2 ring-indigo-100" : "border-slate-200")}>
                <p className="flex items-center justify-between text-lg font-semibold text-slate-900">
                  {c.name}
                  {c.key === p.plan.key && <Badge tone="blue">Current</Badge>}
                </p>
                <p className="mt-1 text-sm text-slate-500">{c.summary}</p>
                <p className="mt-3 text-2xl font-semibold text-slate-900">
                  ৳{c.price_bdt_month.toLocaleString()}
                  <span className="text-sm font-normal text-slate-500"> / month</span>
                </p>
                <ul className="mt-4 space-y-1 text-sm text-slate-700">
                  {Object.entries(p.limit_labels).map(([k, label]) => (
                    <li key={k} className="flex justify-between gap-2"><span className="text-slate-500">{label}</span><span className="font-medium">{limitText(c.limits[k], k)}</span></li>
                  ))}
                  {Object.entries(p.feature_labels).map(([k, label]) => (
                    <li key={k} className={cx("flex gap-2", !c.features[k] && "text-slate-400 line-through")}>
                      <span aria-hidden>{c.features[k] ? "✓" : "–"}</span>{label}
                    </li>
                  ))}
                </ul>
              </div>
            ))}
          </div>

          <Card title="Upgrade with a licence code">
            <p className="text-sm text-slate-600">
              Online payment isn&apos;t available yet. To upgrade, contact AgentAxis to buy a plan; you&apos;ll receive a licence
              code (LIC-…) to enter here. Codes for the plan you&apos;re on add time to it.
            </p>
            {can("billing.manage") ? (
              <form onSubmit={redeem} className="mt-4 flex flex-wrap items-end gap-3">
                <label className="text-sm font-medium text-slate-700">
                  Licence code
                  <input required value={code} onChange={(e) => setCode(e.target.value)} placeholder="LIC-XXXX-XXXX-XXXX-XXXX"
                    spellCheck={false} autoComplete="off" className={cx(inputClass, "w-72 font-mono uppercase")} />
                </label>
                <Button type="submit" disabled={busy}>{busy ? "Checking…" : "Apply code"}</Button>
              </form>
            ) : (
              <p className="mt-3 text-sm text-slate-500">Only the owner (or someone with the billing permission) can apply a code.</p>
            )}
            {message && (
              <p role="status" className={cx("mt-3 rounded-lg px-3 py-2 text-sm", message.ok ? "bg-emerald-50 text-emerald-800" : "bg-rose-50 text-rose-800")}>
                {message.text}
              </p>
            )}
          </Card>
        </div>
      )}
    </div>
  );
}
