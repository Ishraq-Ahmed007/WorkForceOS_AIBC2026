"use client";

import Link from "next/link";
import { useState } from "react";

import { Icon, type IconName } from "@/components/icon";
import { useSession } from "@/components/session-provider";
import { Badge, EmptyState, ErrorState, LoadingState, cx, pct } from "@/components/ui";
import { apiDate } from "@/lib/dates";
import { internalHref } from "@/lib/links";
import type { Dashboard } from "@/lib/types";
import { useApi } from "@/lib/use-api";

type Metric = {
  label: string;
  value: number;
  hint: string;
  href: string;
  icon: IconName;
  tone: "blue" | "violet" | "green" | "amber";
};

function MetricCard({ metric }: { metric: Metric }) {
  const content = (
    <>
      <span className="metric-icon" aria-hidden="true"><Icon name={metric.icon} /></span>
      <span className="metric-arrow"><Icon name="arrow" size={15} /></span>
      <span className="metric-label">{metric.label}</span>
      <strong>{metric.value}</strong>
      <small>{metric.hint}</small>
    </>
  );
  const className = `dashboard-metric tone-${metric.tone}`;
  return <Link href={metric.href} className={className}>{content}</Link>;
}

function Overview({ data, manager }: { data: Dashboard | null; manager: boolean }) {
  const projects = data?.kpis.active_projects;
  const departments = data?.departments.length;
  return (
    <section className="overview-banner" aria-labelledby="overview-title">
      <div className="overview-copy">
        <h1 id="overview-title">Workforce<br className="overview-break" /> overview</h1>
        {projects !== undefined && departments !== undefined && (
          <p className="overview-summary">
            {projects} active {projects === 1 ? "project" : "projects"} across {departments} {departments === 1 ? "department" : "departments"}.
          </p>
        )}
        <div className="overview-actions">
          {manager && <Link href="/projects/new" className="app-button overview-primary"><Icon name="plus" size={17} /> New project</Link>}
          <Link href="/projects" className="app-button overview-secondary">View projects <Icon name="arrow" size={15} /></Link>
        </div>
      </div>
      <div className="overview-graphic">
        <div className="orbit orbit-outer" aria-hidden="true"><i /></div>
        <div className="orbit orbit-inner" aria-hidden="true"><i /></div>
        <span className="orbit-connector" aria-hidden="true" />
        <Link href="/tasks" className="orbit-core" aria-label="Open task board">
          <Icon name="tasks" size={33} />
        </Link>
        <Link href="/employees" className="orbit-label orbit-people"><Icon name="people" size={17} /> Employees</Link>
        <Link href="/agents" className="orbit-label orbit-agents"><Icon name="agent" size={17} /> AI agents</Link>
      </div>
    </section>
  );
}

function DepartmentWorkload({ departments, average }: { departments: Dashboard["departments"]; average: number }) {
  const [selected, setSelected] = useState<number | null>(null);
  const current = departments.find((item) => item.id === selected);
  return (
    <section className="dashboard-panel" aria-labelledby="department-workload-title">
      <header className="dashboard-panel-head">
        <span className="panel-glyph tone-violet"><Icon name="evaluation" /></span>
        <div><h2 id="department-workload-title">Workload by department</h2><p>Average capacity in use</p></div>
        <strong className="panel-value">{pct(average)} <small>overall</small></strong>
      </header>
      {departments.length === 0 ? <EmptyState>No departments yet.</EmptyState> : (
        <div className="workload-chart">
          <div className="workload-scale" aria-hidden="true"><span>0%</span><span>25%</span><span>50%</span><span>75%</span><span>100%</span></div>
          <ul>
            {departments.map((item) => (
              <li key={item.id}>
                <button
                  type="button"
                  className="workload-row"
                  aria-pressed={item.id === selected}
                  aria-label={`${item.name}, ${pct(item.avg_workload)} average workload`}
                  onClick={() => setSelected((id) => id === item.id ? null : item.id)}
                >
                  <span className="workload-label">{item.name}</span>
                  <span className="workload-track" aria-hidden="true">
                    <i style={{ width: pct(Math.min(Math.max(item.avg_workload, 0), 1)) }} />
                  </span>
                  <strong>{pct(item.avg_workload)}</strong>
                </button>
              </li>
            ))}
          </ul>
          {current && (
            <p className="workload-detail">
              <strong>{current.name}</strong><span>{current.headcount} team members · {pct(current.avg_workload)} average workload</span>
            </p>
          )}
        </div>
      )}
    </section>
  );
}

export default function DashboardPage() {
  const { me } = useSession();
  const { data, error, loading } = useApi<Dashboard>("/api/dashboard");
  const manager = me?.user.role === "manager";

  const k = data?.kpis;
  const metrics: Metric[] = k ? [
    { label: "Employees", value: k.employees, hint: `${k.employees_available} available`, href: "/employees", icon: "people", tone: "blue" },
    { label: "AI agents", value: k.agents_active, hint: "Active agents", href: "/agents", icon: "agent", tone: "violet" },
    { label: "Open tasks", value: k.open_tasks, hint: "Across all projects", href: "/tasks", icon: "tasks", tone: "green" },
    { label: "Pending approvals", value: k.pending_approvals, hint: k.pending_approvals ? "Needs a manager" : "Queue clear", href: "#approvals", icon: "approval", tone: "amber" },
  ] : [];

  return (
    <div className="dashboard">
      <Overview data={data} manager={manager} />
      {error && <ErrorState error={error} />}
      {!error && loading && !data && <LoadingState />}
      {data && k && (
        <>
          <div className="dashboard-metrics" aria-label="Workspace indicators">
            {metrics.map((metric) => <MetricCard key={metric.label} metric={metric} />)}
          </div>

          <div className="dashboard-panels">
            <DepartmentWorkload departments={data.departments} average={k.avg_workload} />
            <section className="dashboard-panel" id="approvals" aria-labelledby="pending-approvals-title">
              <header className="dashboard-panel-head">
                <span className="panel-glyph tone-amber"><Icon name="approval" /></span>
                <div><h2 id="pending-approvals-title">Pending approvals</h2><p>Manager decisions</p></div>
                <Badge tone={k.pending_approvals ? "amber" : "green"}>{k.pending_approvals} pending</Badge>
              </header>
              {!manager ? (
                <EmptyState>Managers can review approval requests.</EmptyState>
              ) : data.pending_approvals.length === 0 ? (
                <div className="approval-empty">
                  <span className="empty-ring" aria-hidden="true"><Icon name="check" size={21} /></span>
                  <strong>Queue clear</strong>
                  <p>Assignment and agent requests will appear here.</p>
                </div>
              ) : (
                <ul className="dashboard-feed">
                  {data.pending_approvals.map((approval) => {
                    const label = approval.title ?? (approval.ref_type === "project" ? "Review assignments" : "Review agent request");
                    const caption = approval.ref_type === "project" ? "Assignment review" : "Agent request";
                    return (
                      <li className="feed-row" key={approval.id}>
                        <span className="feed-icon tone-amber"><Icon name="approval" size={16} /></span>
                        <span className="feed-copy">
                          {approval.project_id !== null ? (
                            <Link href={`/projects/${approval.project_id}#approval-${approval.id}`}>{label}</Link>
                          ) : <strong>{label}</strong>}
                          <small>{caption}</small>
                        </span>
                      </li>
                    );
                  })}
                </ul>
              )}
            </section>
          </div>

          <section className="dashboard-panel" aria-labelledby="recent-activity-title">
            <header className="dashboard-panel-head">
              <span className="panel-glyph tone-blue"><Icon name="activity" /></span>
              <div><h2 id="recent-activity-title">Recent activity</h2><p>Latest workspace events</p></div>
              {manager && <Link href="/audit" className="panel-action">Open audit log <Icon name="arrow" size={15} /></Link>}
            </header>
            {data.recent_activity.length === 0 ? <EmptyState>No activity yet.</EmptyState> : (
              <ul className="dashboard-feed">
                {data.recent_activity.map((activity) => {
                  const href = internalHref(activity.link);
                  const agent = activity.actor_type === "agent";
                  const person = activity.actor_type === "user";
                  return (
                    <li className="feed-row" key={activity.id}>
                      <span className={cx("feed-icon", agent ? "tone-violet" : "tone-blue")}>
                        <Icon name={agent ? "agent" : person ? "people" : "activity"} size={16} />
                      </span>
                      <span className="feed-copy">{href ? <Link href={href}>{activity.description}</Link> : <strong>{activity.description}</strong>}</span>
                      <time dateTime={activity.created_at}>{apiDate(activity.created_at).toLocaleString()}</time>
                    </li>
                  );
                })}
              </ul>
            )}
          </section>
        </>
      )}
    </div>
  );
}
