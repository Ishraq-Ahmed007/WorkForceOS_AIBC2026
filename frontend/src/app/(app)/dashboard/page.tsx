"use client";

import Link from "next/link";

import { useSession } from "@/components/session-provider";
import { Badge, Card, EmptyState, ErrorState, LoadingState, PageHeader, StatTile, WorkloadBar, pct } from "@/components/ui";
import { apiDate } from "@/lib/dates";
import { internalHref } from "@/lib/links";
import type { Dashboard } from "@/lib/types";
import { useApi } from "@/lib/use-api";

export default function DashboardPage() {
  const { me, can } = useSession();
  const { data, error, loading } = useApi<Dashboard>("/api/dashboard");

  if (error) return <ErrorState error={error} />;
  if (loading || !data) return <LoadingState />;

  const k = data.kpis;
  const isReviewer = can("tasks.review");
  const canAudit = can("audit.view");

  return (
    <>
      <PageHeader
        title="Dashboard"
        subtitle={me ? `Welcome back, ${me.user.name}. Here is how your team is doing.` : undefined}
      />

      <div className="grid grid-cols-2 gap-4 lg:grid-cols-3 xl:grid-cols-6">
        <StatTile label="Employees" value={k.employees} hint={`${k.employees_available} available`} />
        <StatTile label="Active projects" value={k.active_projects} />
        <StatTile label="Open tasks" value={k.open_tasks} />
        <StatTile label="Unassigned" value={k.unassigned_tasks} hint={k.unassigned_tasks ? "need a person" : "all staffed"} />
        <StatTile label="In review" value={k.in_review} hint={k.in_review ? "waiting for a reviewer" : "all clear"} />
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

        <Card title="Waiting for review">
          {!isReviewer ? (
            <EmptyState>
              {k.in_review === 0 ? "Nothing is waiting for review." : `${k.in_review} task${k.in_review === 1 ? " is" : "s are"} waiting for a reviewer.`}
            </EmptyState>
          ) : data.review_queue.length === 0 ? (
            <EmptyState>Nothing is waiting for review.</EmptyState>
          ) : (
            <ul className="divide-y divide-slate-100">
              {data.review_queue.map((r) => (
                <li key={r.task_id} className="flex items-center justify-between gap-3 py-2 text-sm">
                  <Link href={`/projects/${r.project_id}`} className="min-w-0 truncate font-medium text-indigo-700 hover:underline">
                    {r.title}
                    <span className="font-normal text-slate-500"> · {r.project_title}</span>
                  </Link>
                  <Badge tone="amber">{r.assignee_name ?? "review"}</Badge>
                </li>
              ))}
            </ul>
          )}
        </Card>

        <Card
          title="Recent activity"
          className="lg:col-span-2"
          action={canAudit ? <Link href="/audit" className="text-xs text-indigo-700 hover:underline">Full audit log</Link> : undefined}
        >
          {data.recent_activity.length === 0 ? (
            <EmptyState>No activity yet.</EmptyState>
          ) : (
            <ul className="divide-y divide-slate-100">
              {data.recent_activity.map((a) => (
                <li key={a.id} className="flex flex-wrap items-center justify-between gap-2 py-2 text-sm">
                  <span className="flex min-w-0 items-center gap-2">
                    <Badge tone={a.actor_type === "user" ? "blue" : "slate"}>{a.actor_type === "user" ? "person" : "system"}</Badge>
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
