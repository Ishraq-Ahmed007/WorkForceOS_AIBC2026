"use client";

// Task board: every task of the organization in four columns, with the
// workflow buttons the current user may use.

import Link from "next/link";
import { useState } from "react";

import { useSession } from "@/components/session-provider";
import { TaskActions, type TaskActionHandlers } from "@/components/task-actions";
import { Badge, EmptyState, ErrorState, LoadingState, PageHeader, cx } from "@/components/ui";
import { ApiError, apiPost } from "@/lib/api";
import type { TaskBoardItem } from "@/lib/types";
import { useApi } from "@/lib/use-api";

const COLUMNS = [
  { status: "todo", label: "To do" },
  { status: "in_progress", label: "In progress" },
  { status: "review", label: "In review" },
  { status: "done", label: "Done" },
];

export default function TasksPage() {
  const { me, demoUser } = useSession();
  const isManager = me?.user.role === "manager";
  // Employees start on their own tasks, managers on everything. null = not chosen yet.
  const [mineChoice, setMineChoice] = useState<boolean | null>(null);
  const mine = mineChoice ?? (me ? !isManager : false);
  const tasks = useApi<TaskBoardItem[]>(me ? `/api/tasks${mine ? "?mine=true" : ""}` : null);
  const [busy, setBusy] = useState(false);
  const [actionError, setActionError] = useState<string | null>(null);

  async function run(action: () => Promise<unknown>) {
    if (busy) return; // guards against double clicks; the backend also rejects duplicates
    setBusy(true);
    setActionError(null);
    try {
      await action();
    } catch (err) {
      setActionError(err instanceof ApiError ? err.message : String(err));
    } finally {
      setBusy(false);
      tasks.reload();
    }
  }

  const handlers: TaskActionHandlers = {
    onStart: (taskId) => run(() => apiPost(`/api/tasks/${taskId}/start`, demoUser)),
    onSubmit: (taskId, note) => run(() => apiPost(`/api/tasks/${taskId}/submit`, demoUser, note ? { note } : {})),
    onReview: (taskId, review) =>
      run(() =>
        apiPost(`/api/tasks/${taskId}/review`, demoUser, {
          rating: review.rating,
          outcome: review.outcome,
          ...(review.comment ? { comment: review.comment } : {}),
        }),
      ),
  };

  return (
    <>
      <PageHeader title="Tasks" subtitle="Follow work from To do to Done. Finished work is reviewed by a manager.">
        <div className="inline-flex overflow-hidden rounded-lg border border-slate-300 text-sm" role="group" aria-label="Which tasks to show">
          {[
            { value: false, label: "All tasks" },
            { value: true, label: "My tasks" },
          ].map((option) => (
            <button
              key={option.label}
              type="button"
              onClick={() => setMineChoice(option.value)}
              aria-pressed={mine === option.value}
              className={cx("px-3 py-1.5 font-medium", mine === option.value ? "bg-slate-900 text-white" : "bg-white text-slate-700 hover:bg-slate-50")}
            >
              {option.label}
            </button>
          ))}
        </div>
      </PageHeader>

      {actionError && (
        <p role="alert" className="mb-4 rounded-lg border border-rose-200 bg-rose-50 px-3 py-2 text-sm text-rose-800">
          {actionError}
        </p>
      )}

      {tasks.error ? (
        <ErrorState error={tasks.error} />
      ) : !tasks.data ? (
        <LoadingState />
      ) : tasks.data.length === 0 ? (
        <EmptyState>{mine ? "No tasks are assigned to you." : "No tasks yet."}</EmptyState>
      ) : (
        <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-4">
          {COLUMNS.map((column) => {
            const items = tasks.data!.filter((t) => t.status === column.status);
            return (
              <section key={column.status} className="rounded-xl border border-slate-200 bg-slate-100/60 p-3" aria-label={column.label}>
                <h2 className="flex items-center justify-between px-1 pb-2 text-sm font-semibold text-slate-700">
                  {column.label}
                  <span className="rounded-full bg-white px-2 py-0.5 text-xs tabular-nums text-slate-600 ring-1 ring-slate-200">
                    {items.length}
                  </span>
                </h2>
                <div className="space-y-3">
                  {items.length === 0 && <p className="px-1 py-4 text-center text-xs text-slate-400">Nothing here</p>}
                  {items.map((t) => (
                    <TaskCard key={t.id} task={t} me={me} isManager={!!isManager} busy={busy} handlers={handlers} />
                  ))}
                </div>
              </section>
            );
          })}
        </div>
      )}
    </>
  );
}

function TaskCard({ task: t, me, isManager, busy, handlers }: {
  task: TaskBoardItem;
  me: ReturnType<typeof useSession>["me"];
  isManager: boolean;
  busy: boolean;
  handlers: TaskActionHandlers;
}) {
  const isAgent = t.assignee_type === "agent";
  const canWork = t.project_stage === "execute";
  return (
    <article className="rounded-lg border border-slate-200 bg-white p-3 shadow-sm">
      <Link href={`/projects/${t.project_id}`} className="text-sm font-medium text-indigo-700 hover:underline">
        {t.title}
      </Link>
      <p className="mt-0.5 truncate text-xs text-slate-500">{t.project_title}</p>
      <div className="mt-2 flex flex-wrap gap-1">
        <Badge tone={isAgent ? "violet" : t.assignee_name ? "slate" : "amber"}>
          {t.assignee_name ?? "Unassigned"}
          {isAgent ? " (AI agent)" : ""}
        </Badge>
        <Badge tone={t.priority === "high" ? "red" : "slate"}>{t.priority}</Badge>
        <Badge>{t.estimated_hours} h</Badge>
        {t.rework_count > 0 && <Badge tone="amber">Sent back {t.rework_count}×</Badge>}
      </div>
      <div className="mt-3 empty:hidden">
        <TaskActions task={t} me={me} canWork={canWork} busy={busy} handlers={handlers} />
        {isAgent && isManager && canWork && t.status === "todo" && (
          <Link href={`/projects/${t.project_id}`} className="text-xs text-indigo-700 hover:underline">
            Run the AI agent from the project page
          </Link>
        )}
      </div>
    </article>
  );
}
