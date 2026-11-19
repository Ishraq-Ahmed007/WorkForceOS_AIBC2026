"use client";

import Link from "next/link";
import { useLayoutEffect, useRef, useState } from "react";

import { Icon } from "@/components/icon";
import { useSession } from "@/components/session-provider";
import { TaskActions, reviewBody, type TaskActionHandlers } from "@/components/task-actions";
import { TaskWork } from "@/components/task-work";
import { Badge, EmptyState, ErrorState, LoadingState, PageHeader, cx } from "@/components/ui";
import { ApiError, apiPost } from "@/lib/api";
import { apiDate } from "@/lib/dates";
import { useMotionMode } from "@/lib/motion";
import type { ProjectDetail, TaskBoardItem } from "@/lib/types";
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
  // Employees start on their own tasks, managers on everything.
  const [mineChoice, setMineChoice] = useState<boolean | null>(null);
  const mine = mineChoice ?? (me ? !isManager : false);
  const tasks = useApi<TaskBoardItem[]>(me ? `/api/tasks${mine ? "?mine=true" : ""}` : null);
  const [projectFilter, setProjectFilter] = useState("");
  const [statusFilter, setStatusFilter] = useState("");
  const [ownerFilter, setOwnerFilter] = useState("");
  const [selected, setSelected] = useState<TaskBoardItem | null>(null);
  const project = useApi<ProjectDetail>(selected ? `/api/projects/${selected.project_id}` : null);
  const dialog = useRef<HTMLDialogElement>(null);
  const [busy, setBusy] = useState(false);
  const [actionError, setActionError] = useState<string | null>(null);

  const projects = new Map(tasks.data?.map((task) => [task.project_id, task.project_title]));
  const visibleTasks = tasks.data?.filter((task) =>
    (!projectFilter || task.project_id === Number(projectFilter)) &&
    (!statusFilter || task.status === statusFilter) &&
    (!ownerFilter || (task.assignee_type ?? "unassigned") === ownerFilter),
  );
  const columns = statusFilter ? COLUMNS.filter((column) => column.status === statusFilter) : COLUMNS;
  const selection = project.data?.tasks.find((task) => task.id === selected?.id);
  const projectExecuting = project.data?.pipeline_stage === "execute";

  const board = useRef<HTMLDivElement>(null);
  const motion = useMotionMode();
  const scope = [demoUser, mine, projectFilter, statusFilter, ownerFilter].join("/");
  const previousCard = useRef<{
    id: number; status: string | undefined; left: number; top: number; width: number;
    data: TaskBoardItem[] | null; scope: string; hadFocus: boolean;
  } | null>(null);

  // A successful action moves the same task into its new column. Both positions
  // are relative to the board so scrolling during the request adds no motion.
  useLayoutEffect(() => {
    const previous = previousCard.current;
    if (!previous) return;
    if (previous.scope !== scope || motion !== "full") {
      previousCard.current = null;
      return;
    }
    if (tasks.data === previous.data) return;
    previousCard.current = null;
    const root = board.current;
    const card = root?.querySelector<HTMLElement>(`[data-task-id="${previous.id}"]`);
    if (!root || !card || card.dataset.status === previous.status) return;
    if (previous.hadFocus && document.activeElement === document.body) {
      card.querySelector<HTMLButtonElement>(".board-item-title")?.focus({ preventScroll: true });
    }
    const bounds = root.getBoundingClientRect();
    if (Math.abs(bounds.width - previous.width) > 1 || !card.animate) return;
    const rect = card.getBoundingClientRect();
    const dx = previous.left - (rect.left - bounds.left);
    const dy = previous.top - (rect.top - bounds.top);
    const move = card.animate([
      { transform: `translate(${dx}px, ${dy}px)`, zIndex: "2" },
      { transform: "translate(0, 0)", zIndex: "2" },
    ], { duration: 460, easing: "cubic-bezier(.2,.76,.24,1)" });
    return () => move.cancel();
  }, [tasks.data, scope, motion]);

  async function run(action: () => Promise<unknown>, taskId?: number) {
    if (busy) return;
    const root = board.current;
    const card = taskId && root?.querySelector<HTMLElement>(`[data-task-id="${taskId}"]`);
    if (motion === "full" && root && card) {
      const bounds = root.getBoundingClientRect();
      const rect = card.getBoundingClientRect();
      previousCard.current = {
        id: taskId, status: card.dataset.status, left: rect.left - bounds.left, top: rect.top - bounds.top,
        width: bounds.width, data: tasks.data, scope, hadFocus: card.contains(document.activeElement),
      };
    }
    setBusy(true);
    setActionError(null);
    try {
      await action();
    } catch (err) {
      previousCard.current = null;
      setActionError(err instanceof ApiError ? err.message : String(err));
    } finally {
      setBusy(false);
      tasks.reload();
      if (selected) project.reload();
    }
  }

  function showTask(task: TaskBoardItem) {
    setActionError(null);
    setSelected(task);
    dialog.current?.showModal();
  }

  const handlers: TaskActionHandlers = {
    onStart: (taskId) => run(() => apiPost(`/api/tasks/${taskId}/start`, demoUser), taskId),
    onSubmit: (taskId, note) => run(() => apiPost(`/api/tasks/${taskId}/submit`, demoUser, note ? { note } : {}), taskId),
    onReview: (taskId, review) => run(() => apiPost(`/api/tasks/${taskId}/review`, demoUser, reviewBody(review)), taskId),
  };

  const actionAlert = actionError && (
    <p role="alert" className="mb-4 rounded-lg border border-rose-200 bg-rose-50 px-3 py-2 text-sm text-rose-800">{actionError}</p>
  );

  return (
    <>
      <PageHeader title="Task board" subtitle="Track assignments, submissions, and reviews.">
        <div className="inline-flex overflow-hidden rounded-lg border border-slate-300 text-sm" role="group" aria-label="Which tasks to show">
          {[
            { value: false, label: "All tasks" },
            { value: true, label: "My tasks" },
          ].map((option) => (
            <button
              key={option.label}
              type="button"
              onClick={() => {
                setMineChoice(option.value);
                setProjectFilter("");
                setOwnerFilter("");
              }}
              aria-pressed={mine === option.value}
              className={cx("px-3 py-1.5 font-medium", mine === option.value ? "bg-indigo-600 text-white" : "bg-white text-slate-700 hover:bg-slate-50")}
            >
              {option.label}
            </button>
          ))}
        </div>
      </PageHeader>

      {!selected && actionAlert}
      {tasks.error ? (
        <ErrorState error={tasks.error} />
      ) : !tasks.data ? (
        <LoadingState />
      ) : tasks.data.length === 0 ? (
        <EmptyState>{mine ? "No tasks are assigned to you." : "No tasks yet."}</EmptyState>
      ) : (
        <>
          <div className="task-filters" aria-label="Task filters">
            <label>
              Project
              <select value={projectFilter} onChange={(event) => setProjectFilter(event.target.value)}>
                <option value="">All projects</option>
                {Array.from(projects, ([id, title]) => <option key={id} value={id}>{title}</option>)}
              </select>
            </label>
            <label>
              Status
              <select value={statusFilter} onChange={(event) => setStatusFilter(event.target.value)}>
                <option value="">All statuses</option>
                {COLUMNS.map(({ status, label }) => <option value={status} key={status}>{label}</option>)}
              </select>
            </label>
            <label>
              Owner
              <select value={ownerFilter} onChange={(event) => setOwnerFilter(event.target.value)}>
                <option value="">All owners</option>
                <option value="human">Employee</option>
                <option value="agent">AI agent</option>
                <option value="unassigned">Unassigned</option>
              </select>
            </label>
          </div>
          {!visibleTasks?.length ? <EmptyState>No tasks match these filters.</EmptyState> : (
            <div ref={board} className={cx("grid gap-4", !statusFilter && "md:grid-cols-2 xl:grid-cols-4")}>
              {columns.map((column) => {
                const items = visibleTasks.filter((task) => task.status === column.status);
                return (
                  <section key={column.status} data-state={column.status} className="board-column rounded-xl border border-slate-200 bg-slate-100/60 p-3" aria-label={column.label}>
                    <h2 className="flex items-center justify-between px-1 pb-2 text-sm font-semibold text-slate-700">
                      {column.label}
                      <span className="rounded-full bg-white px-2 py-0.5 text-xs tabular-nums text-slate-600 ring-1 ring-slate-200">
                        {items.length}
                      </span>
                    </h2>
                    <div className="space-y-3">
                      {items.length === 0 && <p className="px-1 py-4 text-center text-xs text-slate-500">No tasks</p>}
                      {items.map((task) => (
                        <TaskCard key={task.id} task={task} me={me} busy={busy} handlers={handlers} onOpen={() => showTask(task)} />
                      ))}
                    </div>
                  </section>
                );
              })}
            </div>
          )}
        </>
      )}

      <dialog
        ref={dialog}
        className="task-drawer"
        aria-label="Task details"
        onClose={() => setSelected(null)}
      >
        <header>
          <h2>Task details</h2>
          <button type="button" className="shell-icon-button" aria-label="Close task details" onClick={() => dialog.current?.close()}>
            <Icon name="close" />
          </button>
        </header>
        {selected && (
          <div className="task-drawer-content">
            {actionAlert}
            <h3 className="text-lg font-semibold text-slate-900">{selected.title}</h3>
            <Link href={`/projects/${selected.project_id}#task-${selected.id}`} className="text-sm text-indigo-700 hover:underline">
              {selected.project_title}
            </Link>
            {project.error ? <ErrorState error={project.error} /> : !project.data ? <LoadingState /> : selection ? (
              <>
                {selection.description && <p className="mt-3 text-sm text-slate-600">{selection.description}</p>}
                {selection.assignee_type ? (
                  <TaskWork
                    task={selection}
                    canRunAgent={!!isManager && projectExecuting}
                    canDecide={!!isManager}
                    busy={busy}
                    actions={<TaskActions task={selection} me={me} canWork={projectExecuting} busy={busy} handlers={handlers} />}
                    onRunAgent={() => run(() => apiPost(`/api/tasks/${selection.id}/run-agent`, demoUser), selection.id)}
                    onDecide={(approvalId, decision, reason) => run(() => apiPost(
                      `/api/approvals/${approvalId}/decide`,
                      demoUser,
                      { decision, ...(reason ? { reason } : {}) },
                    ))}
                  />
                ) : <p className="mt-3 text-sm text-slate-600">Awaiting assignment.</p>}
              </>
            ) : <EmptyState>This task is no longer in the project.</EmptyState>}
          </div>
        )}
      </dialog>
    </>
  );
}

function TaskCard({ task, me, busy, handlers, onOpen }: {
  task: TaskBoardItem;
  me: ReturnType<typeof useSession>["me"];
  busy: boolean;
  handlers: TaskActionHandlers;
  onOpen: () => void;
}) {
  const isAgent = task.assignee_type === "agent";
  return (
    <article data-task-id={task.id} data-status={task.status} className="board-item rounded-lg border border-slate-200 bg-white p-3 shadow-sm">
      <button type="button" className="board-item-title text-sm font-semibold text-indigo-700" onClick={onOpen} aria-haspopup="dialog">
        {task.title}
      </button>
      <p className="mt-0.5 truncate text-xs text-slate-500">{task.project_title}</p>
      {task.due_date && (
        <p className="mt-1 text-xs text-slate-500">
          Due <time dateTime={task.due_date}>{apiDate(task.due_date).toLocaleDateString(undefined, { timeZone: "UTC" })}</time>
        </p>
      )}
      <div className="mt-2 flex flex-wrap gap-1">
        <Badge tone={isAgent ? "violet" : task.assignee_name ? "slate" : "amber"}>
          {task.assignee_name ?? "Unassigned"}
          {isAgent ? " (AI agent)" : ""}
        </Badge>
        <Badge tone={task.priority === "high" ? "red" : "slate"}>{task.priority}</Badge>
        <Badge>{task.estimated_hours} h</Badge>
        {task.rework_count > 0 && <Badge tone="amber">Sent back {task.rework_count}×</Badge>}
      </div>
      <div className="mt-3 empty:hidden">
        <TaskActions task={task} me={me} canWork={task.project_stage === "execute"} busy={busy} handlers={handlers} />
      </div>
    </article>
  );
}
