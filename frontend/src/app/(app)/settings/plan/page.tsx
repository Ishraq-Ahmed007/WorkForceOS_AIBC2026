"use client";

import { useState } from "react";

import { CheckIcon, GaugeIcon, KeyIcon } from "@/components/icons";
import { useSession } from "@/components/session-provider";
import { useToast } from "@/components/toaster";
import { Badge, Button, Card, ErrorState, Field, LoadingState, Meter, Notice, Page, cx, inputClass } from "@/components/ui";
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
  const toast = useToast();
  const plan = useApi<PlanStatus>("/api/plan");
  const [code, setCode] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const redeem = async (e: React.FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const res = await apiPost<PlanStatus>("/api/plan/redeem", { code });
      setCode("");
      toast({ title: `You're on the ${res.plan.name} plan`, description: `Until ${apiDate(res.period_end!).toLocaleDateString()}.` });
      plan.reload();
      await refresh();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : String(err));
    } finally {
      setBusy(false);
    }
  };

  const p = plan.data;
  return (
    <Page>
      {plan.loading && !p && <LoadingState rows={1} />}
      {plan.error && <ErrorState error={plan.error} />}
      {p && (
        <div className="space-y-6">
          <Card title="Current plan" icon={<GaugeIcon />}>
            <div className="flex flex-wrap items-baseline gap-3">
              <p className="text-2xl font-semibold tracking-tight text-fg">{p.plan.name}</p>
              {p.expired && <Badge tone="amber">Your {p.subscribed_plan} plan expired: Free limits apply</Badge>}
              {p.period_end && !p.expired && <p className="text-sm text-fg-3">until {apiDate(p.period_end).toLocaleDateString()}</p>}
            </div>
            <div className="aa-stagger mt-5 grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
              {p.usage.map((u, i) => {
                const ratio = u.limit ? Math.min(u.used / u.limit, 1) : 0;
                return (
                  <div key={u.key} style={{ "--i": i } as React.CSSProperties} className="rounded-xl border border-line bg-surface-2 p-3.5">
                    <p className="text-xs font-medium text-fg-3">{u.label}</p>
                    <p className="mt-1 text-lg font-semibold tabular-nums text-fg">
                      {u.key === "storage_mb" ? limitText(u.used, u.key) : u.used.toLocaleString()}{" "}
                      <span className="text-sm font-normal text-fg-3">/ {limitText(u.limit, u.key)}</span>
                    </p>
                    {u.limit !== null && (
                      <Meter ratio={ratio} label={u.label} className="mt-2.5"
                        tone={ratio >= 1 ? "bad" : ratio >= 0.8 ? "warn" : "brand"} />
                    )}
                  </div>
                );
              })}
            </div>
            <p className="mt-3 text-xs text-fg-3">Monthly allowances start again on the 1st of each month.</p>
          </Card>

          <div className="aa-stagger grid gap-4 lg:grid-cols-3">
            {p.catalog.map((c, i) => {
              const current = c.key === p.plan.key;
              return (
                <div key={c.key} style={{ "--i": i } as React.CSSProperties}
                  className={cx(
                    "relative overflow-hidden rounded-2xl border bg-surface p-5 shadow-card transition duration-200 hover:-translate-y-0.5 hover:shadow-lift motion-reduce:hover:translate-y-0",
                    current ? "border-brand-line ring-4 ring-brand/10" : "border-line",
                  )}>
                  {current && <div className="absolute inset-x-0 top-0 h-1 bg-linear-to-r from-indigo-500 via-violet-500 to-cyan-400" aria-hidden="true" />}
                  <p className="flex items-center justify-between text-lg font-semibold text-fg">
                    {c.name}
                    {current && <Badge tone="brand">Current</Badge>}
                  </p>
                  <p className="mt-1 text-sm text-fg-3">{c.summary}</p>
                  <p className="mt-4 text-3xl font-semibold tracking-tight text-fg">
                    ৳{c.price_bdt_month.toLocaleString()}
                    <span className="text-sm font-normal text-fg-3"> / month</span>
                  </p>
                  <ul className="mt-5 space-y-2 border-t border-line pt-4 text-sm">
                    {Object.entries(p.limit_labels).map(([k, label]) => (
                      <li key={k} className="flex justify-between gap-2">
                        <span className="text-fg-3">{label}</span>
                        <span className="font-medium tabular-nums text-fg">{limitText(c.limits[k], k)}</span>
                      </li>
                    ))}
                    {Object.entries(p.feature_labels).map(([k, label]) => (
                      <li key={k} className={cx("flex gap-2", c.features[k] ? "text-fg-2" : "text-fg-3 line-through")}>
                        {c.features[k] ? <CheckIcon className="mt-0.5 h-4 w-4 shrink-0 text-ok" /> : <span className="w-4 text-center" aria-hidden="true">–</span>}
                        <span>{label}<span className="sr-only">{c.features[k] ? " (included)" : " (not included)"}</span></span>
                      </li>
                    ))}
                  </ul>
                </div>
              );
            })}
          </div>

          <Card title="Upgrade with a licence code" icon={<KeyIcon />}>
            <p className="text-sm leading-relaxed text-fg-2">
              Online payment isn&apos;t available yet. To upgrade, contact AgentAxis to buy a plan; you&apos;ll receive a licence
              code (LIC-…) to enter here. Codes for the plan you&apos;re on add time to it.
            </p>
            {can("billing.manage") ? (
              <form onSubmit={redeem} className="mt-4 flex flex-wrap items-end gap-3">
                <Field label="Licence code">
                  <input required value={code} onChange={(e) => setCode(e.target.value)} placeholder="LIC-XXXX-XXXX-XXXX-XXXX"
                    spellCheck={false} autoComplete="off" className={cx(inputClass, "w-72 font-mono uppercase")} />
                </Field>
                <Button type="submit" loading={busy}>{busy ? "Checking…" : "Apply code"}</Button>
              </form>
            ) : (
              <p className="mt-3 text-sm text-fg-3">Only the owner (or someone with the billing permission) can apply a code.</p>
            )}
            {error && <Notice tone="bad" className="mt-4">{error}</Notice>}
          </Card>
        </div>
      )}
    </Page>
  );
}
