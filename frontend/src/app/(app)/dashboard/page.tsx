"use client";

import Link from "next/link";

import {
  ActivityIcon, BoardIcon, CheckCircleIcon, CheckIcon, ChevronRightIcon, ClockIcon, FolderIcon, GaugeIcon, PlusIcon,
  TargetIcon, UsersIcon,
} from "@/components/icons";
import { useSession } from "@/components/session-provider";
import {
  Avatar, Badge, Card, EmptyState, ErrorState, LoadingState, Page, PageHeader, StatTile, WorkloadBar, buttonClass, cx,
} from "@/components/ui";
import { apiDate, timeAgo } from "@/lib/dates";
import { internalHref } from "@/lib/links";
import type { Dashboard } from "@/lib/types";
import { useApi } from "@/lib/use-api";

function greeting(now = new Date()) {
  const h = now.getHours();
  return h < 12 ? "Good morning" : h < 17 ? "Good afternoon" : "Good evening";
}

export default function DashboardPage() {
  const { me, can } = useSession();
  const { data, error, loading } = useApi<Dashboard>("/api/dashboard");

  if (error) return <Page><ErrorState error={error} /></Page>;
  if (loading && !data) return <Page><LoadingState /></Page>;
  if (!data) return null;

  const k = data.kpis;
  const isReviewer = can("tasks.review");
  const canAudit = can("audit.view");
  const firstName = me?.user.name.split(" ")[0];

  return (
    <Page>
      <PageHeader
        eyebrow={new Date().toLocaleDateString(undefined, { weekday: "long", day: "numeric", month: "long" })}
        title={firstName ? `${greeting()}, ${firstName}` : "Home"}
        subtitle="Here is how your team is doing today."
      >
        {can("projects.manage") && (
          <Link href="/projects?new=1" className={buttonClass()}>
            <PlusIcon /> New project
          </Link>
        )}
      </PageHeader>

      <GettingStarted dashboard={data} />

      <div className="grid grid-cols-2 gap-4 md:grid-cols-3 xl:grid-cols-6">
        <StatTile index={0} label="People" value={k.employees} icon={<UsersIcon />} hint={`${k.employees_available} available`} />
        <StatTile index={1} label="Active projects" value={k.active_projects} icon={<FolderIcon />} tone="info" />
        <StatTile index={2} label="Open tasks" value={k.open_tasks} icon={<BoardIcon />} tone="info" />
        <StatTile index={3} label="Unassigned" value={k.unassigned_tasks} icon={<TargetIcon />} tone={k.unassigned_tasks ? "warn" : "ok"}
          hint={k.unassigned_tasks ? "need a person" : "all staffed"} />
        <StatTile index={4} label="In review" value={k.in_review} icon={<ClockIcon />} tone={k.in_review ? "warn" : "ok"}
          hint={k.in_review ? "waiting for a reviewer" : "all clear"} />
        <StatTile index={5} label="Avg. workload" value={k.avg_workload} format="percent" icon={<GaugeIcon />}
          tone={k.avg_workload >= 0.8 ? "bad" : k.avg_workload >= 0.5 ? "warn" : "ok"} hint="of available people" />
      </div>

      <div className="mt-6 grid gap-6 lg:grid-cols-2">
        <Card title="Workload by department" icon={<GaugeIcon />} description="Green has room, amber is busy, red is full.">
          {data.departments.length === 0 ? (
            <EmptyState>No departments yet.</EmptyState>
          ) : (
            <ul className="aa-stagger space-y-3.5">
              {data.departments.map((d, i) => (
                <li key={d.id} style={{ "--i": i } as React.CSSProperties} className="flex items-center justify-between gap-4">
                  <div className="min-w-0">
                    <p className="truncate text-sm font-medium text-fg">{d.name}</p>
                    <p className="text-xs text-fg-3">{d.headcount} {d.headcount === 1 ? "person" : "people"}</p>
                  </div>
                  <WorkloadBar ratio={d.avg_workload} />
                </li>
              ))}
            </ul>
          )}
        </Card>

        <Card title="Waiting for review" icon={<CheckCircleIcon />}
          action={k.in_review > 0 ? <Badge tone="amber">{k.in_review}</Badge> : undefined}>
          {!isReviewer ? (
            <EmptyState icon={<CheckIcon />}>
              {k.in_review === 0 ? "Nothing is waiting for review." : `${k.in_review} task${k.in_review === 1 ? " is" : "s are"} waiting for a reviewer.`}
            </EmptyState>
          ) : data.review_queue.length === 0 ? (
            <EmptyState icon={<CheckIcon />} title="All clear">Nothing is waiting for review.</EmptyState>
          ) : (
            <ul className="aa-stagger -mx-2 space-y-1">
              {data.review_queue.map((r, i) => (
                <li key={r.task_id} style={{ "--i": i } as React.CSSProperties}>
                  <Link
                    href={`/projects/${r.project_id}`}
                    transitionTypes={["nav-forward"]}
                    className="group flex items-center gap-3 rounded-xl px-2 py-2 transition-colors hover:bg-surface-2"
                  >
                    <Avatar name={r.assignee_name ?? "?"} size="md" />
                    <span className="min-w-0 flex-1">
                      <span className="block truncate text-sm font-medium text-fg">{r.title}</span>
                      <span className="block truncate text-xs text-fg-3">
                        {r.project_title}{r.assignee_name ? ` · by ${r.assignee_name}` : ""}
                      </span>
                    </span>
                    <Badge tone="amber" dot>Review</Badge>
                    <ChevronRightIcon className="h-4 w-4 text-fg-3 transition-transform group-hover:translate-x-0.5" />
                  </Link>
                </li>
              ))}
            </ul>
          )}
        </Card>

        <Card
          title="Recent activity"
          icon={<ActivityIcon />}
          className="lg:col-span-2"
          action={canAudit ? <Link href="/audit" className="text-xs font-medium text-brand-ink hover:underline">Full audit log</Link> : undefined}
        >
          {data.recent_activity.length === 0 ? (
            <EmptyState icon={<ActivityIcon />}>No activity yet. Things people do in this workspace appear here.</EmptyState>
          ) : (
            <ol className="aa-stagger relative space-y-4 before:absolute before:bottom-2 before:left-[7px] before:top-2 before:w-px before:bg-line">
              {data.recent_activity.map((a, i) => {
                const href = internalHref(a.link);
                return (
                  <li key={a.id} style={{ "--i": i } as React.CSSProperties} className="relative flex gap-3">
                    <span className={cx(
                      "relative z-10 mt-1 h-[15px] w-[15px] shrink-0 rounded-full border-[3px] border-surface",
                      a.actor_type === "user" ? "bg-brand" : "bg-fg-3",
                    )} aria-hidden="true" />
                    <div className="min-w-0 flex-1">
                      {href ? (
                        <Link href={href} className="text-sm text-fg hover:text-brand-ink hover:underline">{a.description}</Link>
                      ) : (
                        <p className="text-sm text-fg">{a.description}</p>
                      )}
                      <p className="mt-0.5 text-xs text-fg-3">
                        <time dateTime={a.created_at} title={apiDate(a.created_at).toLocaleString()}>{timeAgo(a.created_at)}</time>
                        {" · "}{a.actor_type === "user" ? "a person" : "the system"}
                      </p>
                    </div>
                  </li>
                );
              })}
            </ol>
          )}
        </Card>
      </div>
    </Page>
  );
}

/** A short checklist for a brand-new workspace. It disappears once every step is done. */
function GettingStarted({ dashboard }: { dashboard: Dashboard }) {
  const { can } = useSession();
  const k = dashboard.kpis;
  const steps = [
    { done: k.active_projects > 0, title: "Create your first project", text: "A client job with a deadline.",
      href: "/projects?new=1", show: can("projects.manage") },
    { done: k.open_tasks > 0 || k.in_review > 0, title: "Add tasks and assign the best fit",
      text: "AgentAxis suggests who has the skills and the time.", href: "/projects", show: true },
    { done: k.employees > 1, title: "Invite your team", text: "Send a one-time key; it sets their position and roles.",
      href: "/settings/members", show: can("members.invite") },
  ].filter((s) => s.show);
  const done = steps.filter((s) => s.done).length;
  if (steps.length === 0 || done === steps.length || k.active_projects > 1) return null;

  return (
    <section className="aa-rise relative mb-6 overflow-hidden rounded-2xl border border-brand-line bg-surface p-5 shadow-card">
      <div className="pointer-events-none absolute -right-20 -top-24 h-64 w-64 rounded-full bg-brand/10 blur-3xl" aria-hidden="true" />
      <div className="relative flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-sm font-semibold text-fg">Get your workspace going</h2>
          <p className="mt-0.5 text-xs text-fg-3">{done} of {steps.length} done</p>
        </div>
        <div className="h-1.5 w-40 overflow-hidden rounded-full bg-surface-3" aria-hidden="true">
          <div className="aa-grow h-full rounded-full bg-brand" style={{ width: `${(done / steps.length) * 100}%` }} />
        </div>
      </div>
      <ol className="relative mt-4 grid gap-3 md:grid-cols-3">
        {steps.map((s, i) => (
          <li key={s.title}>
            <Link
              href={s.href}
              className={cx(
                "group flex h-full items-start gap-3 rounded-xl border p-3.5 transition duration-200",
                s.done ? "border-ok-line bg-ok-soft" : "border-line bg-surface-2 hover:-translate-y-0.5 hover:border-brand-line hover:shadow-lift",
              )}
            >
              <span className={cx(
                "flex h-7 w-7 shrink-0 items-center justify-center rounded-full text-xs font-semibold",
                s.done ? "bg-ok text-white" : "bg-surface text-fg-2 ring-1 ring-line-strong",
              )}>
                {s.done ? <CheckIcon className="h-4 w-4" /> : i + 1}
              </span>
              <span className="min-w-0">
                <span className={cx("block text-sm font-medium", s.done ? "text-ok-ink line-through decoration-ok/50" : "text-fg")}>{s.title}</span>
                <span className="mt-0.5 block text-xs text-fg-3">{s.text}</span>
              </span>
              {!s.done && <ChevronRightIcon className="ml-auto mt-1 h-4 w-4 shrink-0 text-fg-3 transition-transform group-hover:translate-x-0.5" />}
            </Link>
          </li>
        ))}
      </ol>
    </section>
  );
}
