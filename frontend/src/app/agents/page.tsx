"use client";

import { Badge, Card, EmptyState, ErrorState, LoadingState, PageHeader, pct } from "@/components/ui";
import type { AgentSummary } from "@/lib/types";
import { useApi } from "@/lib/use-api";

// Tools that never run directly: they create a request for human approval.
const SENSITIVE_TOOLS = new Set(["request_deployment"]);

export default function AgentsPage() {
  const { data, error, loading } = useApi<AgentSummary[]>("/api/agents");

  if (error) return <ErrorState error={error} />;
  if (loading || !data) return <LoadingState />;

  return (
    <>
      <PageHeader
        title="AI Agents"
        subtitle="AI workers act only through permission-checked backend tools. Sensitive tools always need human approval."
      />
      {data.length === 0 ? (
        <EmptyState>No AI agents registered.</EmptyState>
      ) : (
        <div className="grid gap-6 md:grid-cols-2">
          {data.map((a) => (
            <Card key={a.id}>
              <div className="flex items-start justify-between gap-3">
                <div>
                  <h2 className="font-semibold text-slate-900">{a.name}</h2>
                  <p className="mt-1 text-sm text-slate-600">{a.description}</p>
                </div>
                <Badge tone={a.status === "active" ? "green" : "slate"}>{a.status}</Badge>
              </div>

              <p className="mt-4 text-xs font-medium uppercase tracking-wide text-slate-500">Capabilities</p>
              <div className="mt-1 flex flex-wrap gap-1">
                {a.capabilities.map((c) => (
                  <Badge key={c} tone="blue">{c}</Badge>
                ))}
              </div>

              <p className="mt-4 text-xs font-medium uppercase tracking-wide text-slate-500">Allowed tools</p>
              <div className="mt-1 flex flex-wrap gap-1">
                {a.allowed_tools.map((t) =>
                  SENSITIVE_TOOLS.has(t) ? (
                    <Badge key={t} tone="amber" title="Creates an approval request instead of running">
                      {t} · needs approval
                    </Badge>
                  ) : (
                    <Badge key={t}>{t}</Badge>
                  ),
                )}
              </div>

              <dl className="mt-4 grid grid-cols-3 gap-2 border-t border-slate-100 pt-4 text-center text-sm">
                <div>
                  <dt className="text-xs text-slate-500">Runs</dt>
                  <dd className="font-semibold tabular-nums">{a.stats.runs_total}</dd>
                </div>
                <div>
                  <dt className="text-xs text-slate-500">Success rate</dt>
                  <dd className="font-semibold tabular-nums">{a.stats.success_rate === null ? "n/a" : pct(a.stats.success_rate)}</dd>
                </div>
                <div>
                  <dt className="text-xs text-slate-500">Open tasks</dt>
                  <dd className="font-semibold tabular-nums">{a.stats.open_tasks}</dd>
                </div>
              </dl>
            </Card>
          ))}
        </div>
      )}
    </>
  );
}
