"use client";

// Task board: every task of the workspace in four columns, with the workflow buttons the
// current user may use. Moving a task is optimistic: its card glides to the next column at
// once (a shared view transition) and glides back if the server refuses.

import Link from "next/link";
import { ViewTransition, useOptimistic, useState, useTransition } from "react";

import { BoardIcon, ClockIcon, FlagIcon } from "@/components/icons";
import { useSession } from "@/components/session-provider";
import { TaskActions, reviewBody, type ReviewInput, type TaskActionHandlers } from "@/components/task-actions";
import { useToast, type ToastInput } from "@/components/toaster";
import { Avatar, Badge, Card, EmptyState, ErrorState, LoadingState, Page, PageHeader, Segmented, cx } from "@/components/ui";
import { ApiError, apiGet, apiPost } from "@/lib/api";
import { dueText } from "@/lib/dates";
import type { TaskBoardItem } from "@/lib/types";
import { useApi } from "@/lib/use-api";

const COLUMNS = [
  { status: "todo", label: "To do", dot: "bg-fg-3" },
  { status: "in_progress", label: "In progress", dot: "bg-info" },
  { status: "review", label: "In review", dot: "bg-warn" },
  { status: "done", label: "Done", dot: "bg-ok" },
];

type Move = { id: number; status: string };

export default function TasksPage() {
  const { me, can } = useSession();
  const toast = useToast();
  const isManager = can("tasks.review");
  // Employees start on their own tasks, managers on everything. null = not chosen yet.
  const [mineChoice, setMineChoice] = useState<boolean | null>(null);
  const mine = mineChoice ?? (me ? !isManager : false);
  const path = me ? `/api/tasks${mine ? "?mine=true" : ""}` : null;
  const tasks = useApi<TaskBoardItem[]>(path);
  const [pending, startTransition] = useTransition();
  const [board, moveCard] = useOptimistic(tasks.data, (state: TaskBoardItem[] | null, move: Move) =>
    state?.map((t) => (t.id === move.id ? { ...t, status: move.status } : t)) ?? state);

  /** Move the card now, then ask the server; the fresh board replaces the guess in the same transition. */
  function act(move: Move, call: () => Promise<unknown>, success: ToastInput) {
    startTransition(async () => {
      moveCard(move);
      try {
        await call();
        const fresh = path ? await apiGet<TaskBoardItem[]>(path) : null;
        startTransition(() => {
          if (fresh) tasks.mutate(fresh);
        });
        toast(success);
      } catch (err) {
        toast({ tone: "bad", title: "That didn't work", description: err instanceof ApiError ? err.message : String(err) });
        startTransition(() => tasks.reload());
      }
    });
  }

  const handlers: TaskActionHandlers = {
    onStart: (taskId) => act({ id: taskId, status: "in_progress" }, () => apiPost(`/api/tasks/${taskId}/start`), { title: "Work started" }),
    onSubmit: (taskId, note) => act({ id: taskId, status: "review" },
      () => apiPost(`/api/tasks/${taskId}/submit`, note ? { note } : {}),
      { title: "Submitted for review", description: "A reviewer will accept it or send it back." }),
    onReview: (taskId, review: ReviewInput) => act(
      { id: taskId, status: review.outcome === "accepted" ? "done" : "in_progress" },
      () => apiPost(`/api/tasks/${taskId}/review`, reviewBody(review)),
      review.outcome === "accepted"
        ? { title: "Work accepted", description: review.lesson ? "The lesson was saved to memory." : undefined }
        : { title: "Sent back for rework", description: "The assignee sees your comment." },
    ),
  };

  return (
    <Page>
      <PageHeader title="Tasks" subtitle="Follow work from To do to Done. Finished work is reviewed by someone else.">
        <Segmented<boolean>
          label="Which tasks to show"
          value={mine}
          onChange={setMineChoice}
          options={[
            { value: false, label: "All tasks" },
            { value: true, label: "My tasks" },
          ]}
        />
      </PageHeader>

      {tasks.error ? (
        <ErrorState error={tasks.error} />
      ) : !board ? (
        <LoadingState rows={1} />
      ) : board.length === 0 ? (
        <Card>
          <EmptyState icon={<BoardIcon />} title={mine ? "Nothing on your plate" : "No tasks yet"}>
            {mine ? "No tasks are assigned to you." : "Tasks appear here once a project has some."}
          </EmptyState>
        </Card>
      ) : (
        <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-4">
          {COLUMNS.map((column) => {
            const items = board.filter((t) => t.status === column.status);
            return (
              <section key={column.status} className="flex flex-col rounded-2xl border border-line bg-surface-2/70 p-2.5" aria-label={column.label}>
                <h2 className="flex items-center justify-between px-1.5 pb-2.5 pt-1 text-sm font-semibold text-fg">
                  <span className="flex items-center gap-2">
                    <span className={cx("h-2 w-2 rounded-full", column.dot)} aria-hidden="true" />
                    {column.label}
                  </span>
                  <span className="rounded-full bg-surface px-2 py-0.5 text-xs tabular-nums text-fg-3 ring-1 ring-line">{items.length}</span>
                </h2>
                <div className="flex-1 space-y-2.5">
                  {items.length === 0 && (
                    <p className="rounded-xl border border-dashed border-line-strong px-1 py-6 text-center text-xs text-fg-3">Nothing here</p>
                  )}
                  {items.map((t) => (
                    <ViewTransition key={t.id} name={`task-card-${t.id}`} share="morph" default="none">
                      <TaskCard task={t} me={me} busy={pending} handlers={handlers} />
                    </ViewTransition>
                  ))}
                </div>
              </section>
            );
          })}
        </div>
      )}
    </Page>
  );
}

function TaskCard({ task: t, me, busy, handlers }: {
  task: TaskBoardItem;
  me: ReturnType<typeof useSession>["me"];
  busy: boolean;
  handlers: TaskActionHandlers;
}) {
  const canWork = t.status !== "done"; // the server refuses work in completed projects
  const late = t.status !== "done" && t.due_date && dueText(t.due_date).endsWith("late");
  return (
    <article className="rounded-xl border border-line bg-surface p-3 shadow-card transition-shadow hover:shadow-lift">
      <Link href={`/projects/${t.project_id}`} transitionTypes={["nav-forward"]} className="text-sm font-medium text-fg hover:text-brand-ink hover:underline">
        {t.title}
      </Link>
      <p className="mt-0.5 truncate text-xs text-fg-3">{t.project_title}</p>
      <div className="mt-2.5 flex flex-wrap items-center gap-1.5">
        {t.assignee_name ? (
          <span className="inline-flex items-center gap-1.5 text-xs text-fg-2">
            <Avatar name={t.assignee_name} size="xs" />
            {t.assignee_name}
          </span>
        ) : (
          <Badge tone="amber" dot>Unassigned</Badge>
        )}
        <span className="ml-auto flex items-center gap-1.5">
          {t.priority === "high" && <Badge tone="red"><FlagIcon className="h-3 w-3" />High</Badge>}
          <Badge><ClockIcon className="h-3 w-3" />{t.estimated_hours} h</Badge>
        </span>
      </div>
      {(t.rework_count > 0 || late) && (
        <div className="mt-2 flex flex-wrap gap-1.5">
          {t.rework_count > 0 && <Badge tone="amber">Sent back {t.rework_count}×</Badge>}
          {late && t.due_date && <Badge tone="red">{dueText(t.due_date)}</Badge>}
        </div>
      )}
      <div className="mt-3 empty:hidden">
        <TaskActions task={t} me={me} canWork={canWork} busy={busy} handlers={handlers} compact />
      </div>
    </article>
  );
}
