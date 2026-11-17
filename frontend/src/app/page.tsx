"use client";

import Link from "next/link";

import { useSession } from "@/components/session-provider";
import { Badge, Card, EmptyState, ErrorState, LoadingState, PageHeader, StatTile, WorkloadBar, pct } from "@/components/ui";
import { apiDate } from "@/lib/dates";
import { internalHref } from "@/lib/links";
import type { Dashboard } from "@/lib/types";
import { useApi } from "@/lib/use-api";

function formatAction(action: string) {
  return action.replace(/[._]/g, " ").replace(/^\w/, (c) => c.toUpperCase());
}

export default function DashboardPage() {
  const { me } = useSession();
  const { data, error, loading } = useApi<Dashboard>("/api/dashboard");

  if (error) return <ErrorState error={error} />;
  if (loading || !data) return <LoadingState />;

  const k = data.kpis;
  const isManager = me?.user.role === "manager";

  return (
    <>
      <PageHeader
        title="Dashboard"
        subtitle={me ? `Welcome back, ${me.user.name}. Here is how your human and AI workforce is doing.` : undefined}
      />

      <div className="grid grid-cols-2 gap-4 lg:grid-cols-3 xl:grid-cols-6">
        <StatTile label="Employees" value={k.employees} hint={`${k.employees_available} available`} />
        <StatTile label="AI agents" value={k.agents_active} hint="active" />
        <StatTile label="Active projects" value={k.active_projects} />
        <StatTile label="Open tasks" value={k.open_tasks} />
        <StatTile label="Pending approvals" value={k.pending_approvals} hint={k.pending_approvals ? "needs a manager" : "all clear"} />
        <StatTile label="Avg. workload" value={pct(k.avg_workload)} hint="of available employees" />
      </div>

      <div className="mt-6 grid gap-6 lg:grid-cols-2">
        <Card title="Workload by department">
          <ul className="space-y-4">
            {data.departments.map((d) => (
              <li key={d.id} className="flex items-center justify-between gap-4">
                <div className="min-w-0">
                  <p className="truncate text-sm font-medium text-slate-800">{d.name}</p>
                  <p className="text-xs text-slate-500">{d.headcount} people</p>
                </div>
                <WorkloadBar ratio={d.avg_workload} />
              </li>
            ))}
          </ul>
        </Card>

        <Card title="Pending approvals">
          {!isManager ? (
            <EmptyState>Only managers review approvals. There are {k.pending_approvals} pending.</EmptyState>
          ) : data.pending_approvals.length === 0 ? (
            <EmptyState>Nothing waiting for approval.</EmptyState>
          ) : (
            <ul className="divide-y divide-slate-100">
              {data.pending_approvals.map((a) => (
                <li key={a.id} className="flex items-center justify-between gap-3 py-2 text-sm">
                  {a.project_id ? (
                    <Link href={`/projects/${a.project_id}`} className="min-w-0 truncate font-medium text-indigo-700 hover:underline">
                      {a.ref_type === "project" ? `Review assignments: ${a.title ?? `project #${a.ref_id}`}` : a.title}
                    </Link>
                  ) : (
                    <span>{a.title ?? `${formatAction(a.kind)} · ${a.ref_type} #${a.ref_id}`}</span>
                  )}
                  <Badge tone="amber">pending</Badge>
                </li>
              ))}
            </ul>
          )}
        </Card>

        <Card
          title="Recent activity"
          className="lg:col-span-2"
          action={isManager ? <Link href="/audit" className="text-xs text-indigo-700 hover:underline">Full audit log</Link> : undefined}
        >
          {data.recent_activity.length === 0 ? (
            <EmptyState>No activity yet.</EmptyState>
          ) : (
            <ul className="divide-y divide-slate-100">
              {data.recent_activity.map((a) => (
                <li key={a.id} className="flex flex-wrap items-center justify-between gap-2 py-2 text-sm">
                  <span className="flex min-w-0 items-center gap-2">
                    <Badge tone={a.actor_type === "agent" ? "violet" : a.actor_type === "user" ? "blue" : "slate"}>
                      {a.actor_type === "agent" ? "AI agent" : a.actor_type === "user" ? "person" : "system"}
                    </Badge>
                    {internalHref(a.link) ? (
                      <Link href={internalHref(a.link)!} className="min-w-0 text-slate-800 hover:text-indigo-700 hover:underline">{a.description}</Link>
                    ) : (
                      <span className="min-w-0 text-slate-800">{a.description}</span>
                    )}
                  </span>
                  <time className="text-xs tabular-nums text-slate-500" dateTime={a.created_at}>
                    {apiDate(a.created_at).toLocaleString()}
                  </time>
                </li>
              ))}
            </ul>
          )}
        </Card>
      </div>
    </>
  );
}
