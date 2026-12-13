"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { Suspense, useState } from "react";

import { useSession } from "@/components/session-provider";
import { TaskActions, reviewBody, type TaskActionHandlers } from "@/components/task-actions";
import { Badge, Button, Card, ErrorState, LoadingState, PageHeader, ScoreBar, cx, inputClass, pct, type Tone } from "@/components/ui";
import { ApiError, apiPost } from "@/lib/api";
import { apiDate } from "@/lib/dates";
import type {
  EmployeeSummary,
  Organization,
  ProjectDetail,
  ProjectProposals,
  ProjectTask,
  Proposal,
  TaskProposals,
} from "@/lib/types";
import { useApi } from "@/lib/use-api";

// useParams() suspends while this dynamic route is prerendered, so the content sits in Suspense.
export default function ProjectPage() {
  return (
    <Suspense fallback={<LoadingState />}>
      <ProjectContent />
    </Suspense>
  );
}

const TASK_STATUS: Record<string, { label: string; tone: Tone }> = {
  todo: { label: "To do", tone: "slate" },
  in_progress: { label: "In progress", tone: "blue" },
  review: { label: "In review", tone: "amber" },
  done: { label: "Done", tone: "green" },
};

const PROPOSAL_STATUS: Record<string, { label: string; tone: Tone } | undefined> = {
  approved: { label: "Chosen", tone: "green" },
  overridden: { label: "Someone else was chosen", tone: "amber" },
  rejected: { label: "Not chosen", tone: "slate" },
};

function ProjectContent() {
  const { id } = useParams<{ id: string }>();
  const { me, can } = useSession();
  const project = useApi<ProjectDetail>(`/api/projects/${id}`);
  const recs = useApi<ProjectProposals>(`/api/projects/${id}/proposals`);
  const isManager = can("projects.manage");
  const active = project.data?.status === "active";
  // Everyone in the workspace (for "assign someone else") and the workspace's skills (for new tasks).
  const employees = useApi<EmployeeSummary[]>(isManager && active ? "/api/employees" : null);
  const org = useApi<Organization>(isManager && active ? "/api/organization" : null);

  const [busy, setBusy] = useState(false);
  const [actionError, setActionError] = useState<string | null>(null);
  const [adding, setAdding] = useState(false);

  if (project.error) return <ErrorState error={project.error} />;
  if (recs.error) return <ErrorState error={recs.error} />;
  if (!project.data || !recs.data) return <LoadingState />;

  const p = project.data;
  const recByTask = new Map(recs.data.tasks.map((t) => [t.task_id, t]));

  async function run(action: () => Promise<unknown>): Promise<boolean> {
    if (busy) return false; // guards against double clicks; the backend also rejects duplicates
    setBusy(true);
    setActionError(null);
    try {
      await action();
      return true;
    } catch (err) {
      setActionError(err instanceof ApiError ? err.message : String(err));
      return false;
    } finally {
      setBusy(false);
      project.reload();
      recs.reload();
      employees.reload();
    }
  }

  // Adding a task refreshes the suggestions for every unassigned task (they are balanced together).
  const addTask = (body: NewTask) =>
    run(async () => {
      await apiPost(`/api/projects/${id}/tasks`, body);
      await apiPost(`/api/projects/${id}/allocate`);
    });
  const refreshSuggestions = () => run(() => apiPost(`/api/projects/${id}/allocate`));
  const assign = (taskId: number, employeeId: number, reason?: string) =>
    run(() => apiPost(`/api/tasks/${taskId}/assign`, { employee_id: employeeId, ...(reason ? { reason } : {}) }));

  const taskHandlers: TaskActionHandlers = {
    onStart: (taskId) => run(() => apiPost(`/api/tasks/${taskId}/start`)),
    onSubmit: (taskId, note) => run(() => apiPost(`/api/tasks/${taskId}/submit`, note ? { note } : {})),
    onReview: (taskId, review) => run(() => apiPost(`/api/tasks/${taskId}/review`, reviewBody(review))),
  };

  return (
    <>
      <Link href="/projects" className="text-sm text-indigo-700 hover:underline">
        ← All projects
      </Link>
      <div className="mt-2">
        <PageHeader
          title={p.title}
          subtitle={`${p.task_count} tasks · ${p.open_task_count} open · ${p.unassigned_task_count} unassigned`
            + (p.deadline ? ` · due ${apiDate(p.deadline).toLocaleDateString()}` : "")}
        >
          <div className="flex items-center gap-2">
            {p.status === "completed" ? <Badge tone="green">Completed</Badge> : <Badge tone="blue">Active</Badge>}
            {isManager && active && !adding && <Button onClick={() => setAdding(true)}>Add task</Button>}
          </div>
        </PageHeader>
      </div>

      <div className="grid gap-6 lg:grid-cols-3">
        <Card title="About this project" className="lg:col-span-2">
          {p.description ? (
            <p className="whitespace-pre-line text-sm text-slate-800">{p.description}</p>
          ) : (
            <p className="text-sm text-slate-500">No description.</p>
          )}
        </Card>
        <Card title="How people are suggested">
          <div className="space-y-2 text-xs text-slate-600">
            <p className="font-mono text-[11px] text-slate-800">
              score = 0.55 × skill match + 0.25 × capacity left after the task + 0.20 × availability
            </p>
            <p>Suggestions never assign anyone: a person who manages projects chooses.</p>
            <p>Past reviews and personal details are never used.</p>
            {isManager && active && p.unassigned_task_count > 0 && (
              <Button variant="secondary" onClick={refreshSuggestions} disabled={busy}>
                Refresh suggestions
              </Button>
            )}
          </div>
        </Card>
      </div>

      {adding && (
        <AddTaskForm
          skills={org.data?.skills ?? null}
          busy={busy}
          onCancel={() => setAdding(false)}
          onAdd={async (body) => {
            if (await addTask(body)) setAdding(false);
          }}
        />
      )}

      {actionError && (
        <p role="alert" className="mt-4 rounded-lg border border-rose-200 bg-rose-50 px-3 py-2 text-sm text-rose-800">
          {actionError}
        </p>
      )}

      <div className="mt-6 space-y-4">
        {p.tasks.length === 0 && (
          <Card>
            <p className="py-4 text-center text-sm text-slate-500">
              No tasks yet.{isManager && active ? " Add the first task to see who fits it." : ""}
            </p>
          </Card>
        )}
        {p.tasks.map((t) => (
          <TaskCard
            key={t.id}
            task={t}
            rec={recByTask.get(t.id)}
            canAssign={isManager && active && t.assignee_id === null}
            employees={employees.data ?? []}
            busy={busy}
            onAssign={(employeeId, reason) => assign(t.id, employeeId, reason)}
            onCreateLesson={can("memory.manage") ? () => run(() => apiPost(`/api/tasks/${t.id}/lesson`)) : undefined}
            actions={<TaskActions task={t} me={me} canWork={active} busy={busy} handlers={taskHandlers} />}
          />
        ))}
      </div>
    </>
  );
}

// ------------------------------------------------------------------ add task
interface NewTask {
  title: string;
  description: string;
  required_skills: string[];
  estimated_hours: number;
  priority: "low" | "medium" | "high";
  due_date?: string;
}

function AddTaskForm({ skills, busy, onAdd, onCancel }: {
  skills: string[] | null; // null while loading
  busy: boolean;
  onAdd: (body: NewTask) => void;
  onCancel: () => void;
}) {
  const [title, setTitle] = useState("");
  const [description, setDescription] = useState("");
  const [chosen, setChosen] = useState<string[]>([]);
  const [hours, setHours] = useState("4");
  const [priority, setPriority] = useState<NewTask["priority"]>("medium");
  const [due, setDue] = useState("");
  const toggle = (s: string) => setChosen((c) => (c.includes(s) ? c.filter((x) => x !== s) : [...c, s]));
  const valid = title.trim().length >= 2 && Number(hours) > 0;

  return (
    <Card title="Add a task" className="mt-6">
      <form
        className="grid gap-4 sm:grid-cols-4"
        onSubmit={(e) => {
          e.preventDefault();
          if (!valid) return;
          onAdd({ title, description, required_skills: chosen, estimated_hours: Number(hours), priority, ...(due ? { due_date: due } : {}) });
        }}
      >
        <label className="text-sm font-medium text-slate-700 sm:col-span-4">
          Task
          <input className={inputClass} value={title} onChange={(e) => setTitle(e.target.value)} maxLength={200}
                 placeholder="e.g. Edit the training video" autoFocus required />
        </label>
        <label className="text-sm font-medium text-slate-700 sm:col-span-4">
          Details <span className="font-normal text-slate-400">(optional)</span>
          <textarea className={inputClass} rows={2} maxLength={5000} value={description} onChange={(e) => setDescription(e.target.value)} />
        </label>
        <label className="text-sm font-medium text-slate-700">
          Hours
          <input type="number" min={0.5} max={500} step={0.5} className={inputClass} value={hours} onChange={(e) => setHours(e.target.value)} />
        </label>
        <label className="text-sm font-medium text-slate-700">
          Priority
          <select className={inputClass} value={priority} onChange={(e) => setPriority(e.target.value as NewTask["priority"])}>
            <option value="high">High</option>
            <option value="medium">Medium</option>
            <option value="low">Low</option>
          </select>
        </label>
        <label className="text-sm font-medium text-slate-700 sm:col-span-2">
          Due <span className="font-normal text-slate-400">(optional, else the project deadline)</span>
          <input type="date" className={inputClass} value={due} onChange={(e) => setDue(e.target.value)} />
        </label>
        <fieldset className="sm:col-span-4">
          <legend className="text-sm font-medium text-slate-700">Skills needed</legend>
          {!skills || skills.length === 0 ? (
            <p className="mt-1 text-xs text-slate-500">{skills ? "No skills in this workspace yet." : "Loading skills…"}</p>
          ) : (
            <div className="mt-2 flex flex-wrap gap-1.5">
              {skills.map((s) => (
                <button
                  key={s}
                  type="button"
                  aria-pressed={chosen.includes(s)}
                  onClick={() => toggle(s)}
                  className={cx(
                    "rounded-full px-2.5 py-1 text-xs font-medium ring-1 ring-inset",
                    chosen.includes(s) ? "bg-indigo-600 text-white ring-indigo-600" : "bg-white text-slate-700 ring-slate-300 hover:bg-slate-50",
                  )}
                >
                  {s}
                </button>
              ))}
            </div>
          )}
        </fieldset>
        <div className="flex gap-2 sm:col-span-4">
          <Button type="submit" disabled={busy || !valid}>{busy ? "Adding…" : "Add task"}</Button>
          <Button variant="secondary" onClick={onCancel} disabled={busy}>Cancel</Button>
        </div>
      </form>
    </Card>
  );
}

// ----------------------------------------------------------------- task card
function TaskCard(props: {
  task: ProjectTask;
  rec: TaskProposals | undefined;
  canAssign: boolean;
  employees: EmployeeSummary[];
  busy: boolean;
  onAssign: (employeeId: number, reason?: string) => void;
  onCreateLesson?: () => void;
  actions: React.ReactNode;
}) {
  const { task, rec, canAssign, busy } = props;
  const status = TASK_STATUS[task.status] ?? { label: task.status, tone: "slate" as Tone };
  const proposals = rec?.proposals ?? [];
  const excluded = Object.entries(rec?.excluded ?? {});

  return (
    <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="min-w-0">
          <h3 className="font-semibold text-slate-900">{task.title}</h3>
          {task.description && <p className="mt-0.5 text-sm text-slate-600">{task.description}</p>}
          <div className="mt-2 flex flex-wrap items-center gap-1">
            {task.required_skills.map((s) => (
              <Badge key={s} tone="blue">{s}</Badge>
            ))}
            <Badge>{task.estimated_hours} h</Badge>
            <Badge tone={task.priority === "high" ? "red" : "slate"}>{task.priority} priority</Badge>
            {task.due_date && <Badge>due {apiDate(task.due_date).toLocaleDateString()}</Badge>}
          </div>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          {task.assignee_name ? <Badge tone="green">{task.assignee_name}</Badge> : <Badge tone="amber">Unassigned</Badge>}
          {task.assignee_id !== null && <Badge tone={status.tone}>{status.label}</Badge>}
          {task.rework_count > 0 && <Badge tone="amber">Sent back {task.rework_count}×</Badge>}
        </div>
      </div>

      {/* Suggestions: shown in full while the task is unassigned, folded away afterwards. */}
      {proposals.length > 0 &&
        (task.assignee_id !== null ? (
          <details className="mt-4 rounded-lg border border-slate-200">
            <summary className="cursor-pointer px-3 py-2 text-sm text-slate-700">
              Who else was suggested? ({proposals.length} compared)
            </summary>
            <ol className="divide-y divide-slate-100 border-t border-slate-200 px-3">
              {proposals.map((p) => (
                <ProposalRow key={p.id} proposal={p} />
              ))}
            </ol>
          </details>
        ) : (
          <ol className="mt-4 divide-y divide-slate-100 border-t border-slate-100">
            {proposals.map((p) => (
              <ProposalRow
                key={p.id}
                proposal={p}
                action={canAssign && (
                  <Button variant={p.rank === 1 ? "primary" : "secondary"} onClick={() => props.onAssign(p.candidate_id)} disabled={busy}>
                    Assign
                  </Button>
                )}
              />
            ))}
          </ol>
        ))}

      {task.assignee_id === null && rec?.needs_manual_assignment && (
        <p className="mt-4 rounded-lg border border-amber-200 bg-amber-50 px-3 py-2 text-sm text-amber-900">
          Nobody in the workspace has these skills and time. Choose someone below.
        </p>
      )}
      {task.assignee_id === null && rec?.eligible_count != null && (
        <p className="mt-3 text-xs text-slate-500">
          {rec.eligible_count} eligible {rec.eligible_count === 1 ? "person" : "people"} considered.
          {excluded.length > 0 && ` Left out: ${excluded.map(([why, n]) => `${n} ${why}`).join(", ")}.`}
        </p>
      )}

      {canAssign && (
        <AssignSomeoneElse
          taskTitle={task.title}
          employees={props.employees.filter((e) => !proposals.some((p) => p.candidate_id === e.id))}
          busy={busy}
          onAssign={props.onAssign}
        />
      )}

      {task.assignee_id !== null && <TaskWork task={task} actions={props.actions} busy={busy} onCreateLesson={props.onCreateLesson} />}
    </section>
  );
}

function AssignSomeoneElse({ taskTitle, employees, busy, onAssign }: {
  taskTitle: string;
  employees: EmployeeSummary[];
  busy: boolean;
  onAssign: (employeeId: number, reason?: string) => void;
}) {
  const [personId, setPersonId] = useState("");
  const [reason, setReason] = useState("");
  const selectId = `assign-${taskTitle}`;
  if (employees.length === 0) return null;
  return (
    <div className="mt-4 flex flex-wrap items-center gap-2 border-t border-slate-100 pt-4">
      <label htmlFor={selectId} className="text-sm font-medium text-slate-700">
        Or assign someone else
      </label>
      <select
        id={selectId}
        value={personId}
        onChange={(e) => setPersonId(e.target.value)}
        className="max-w-full rounded-lg border border-slate-300 bg-white px-2 py-1.5 text-sm"
      >
        <option value="">Choose a person…</option>
        {employees.map((e) => (
          <option key={e.id} value={e.id} disabled={e.availability_label === "unavailable"}>
            {e.name} · {e.title} · {pct(e.workload_ratio)} load{e.availability_label === "unavailable" ? " · unavailable" : ""}
          </option>
        ))}
      </select>
      {personId && (
        <>
          <input
            value={reason}
            onChange={(e) => setReason(e.target.value)}
            placeholder="Why this person? (optional)"
            maxLength={1000}
            aria-label={`Reason for choosing this person for ${taskTitle}`}
            className="min-w-0 flex-1 basis-48 rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-sm"
          />
          <Button onClick={() => onAssign(Number(personId), reason.trim() || undefined)} disabled={busy}>
            Assign
          </Button>
        </>
      )}
    </div>
  );
}

function ProposalRow({ proposal: p, action }: { proposal: Proposal; action?: React.ReactNode }) {
  const status = PROPOSAL_STATUS[p.status];
  const b = p.breakdown;
  return (
    <li className="py-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex flex-wrap items-center gap-2">
          <span className={cx("text-xs font-semibold uppercase tracking-wide", p.rank === 1 ? "text-indigo-700" : "text-slate-500")}>
            {p.rank === 1 ? "Best fit" : `Option ${p.rank}`}
          </span>
          <span className="text-sm font-medium text-slate-900">{p.candidate_name}</span>
          {b.over_capacity && <Badge tone="red">Over capacity</Badge>}
          {status && <Badge tone={status.tone}>{status.label}</Badge>}
        </div>
        <div className="flex items-center gap-3">
          <ScoreBar score={p.score} />
          {action}
        </div>
      </div>
      <p className="mt-1 text-sm text-slate-600">{p.explanation}</p>
      <p className="mt-1 text-xs tabular-nums text-slate-500">
        Skill match {pct(b.skill_match)} · Capacity left {pct(b.capacity_after)} · Availability {pct(b.availability)}
      </p>
    </li>
  );
}

// ------------------------------------------------------------- work on a task
function TaskWork({ task, actions, busy, onCreateLesson }: {
  task: ProjectTask;
  actions: React.ReactNode;
  busy: boolean;
  onCreateLesson?: () => void;
}) {
  return (
    <div className="mt-4 space-y-3 border-t border-slate-100 pt-4">
      {actions}

      {task.reviews.length > 0 && (
        <ul className="space-y-1">
          {task.reviews.map((r) => (
            <li key={r.id} className="flex flex-wrap items-center gap-2 rounded-lg border border-slate-200 px-3 py-2 text-sm">
              <Badge tone={r.outcome === "accepted" ? "green" : "amber"}>
                {r.outcome === "accepted" ? "Accepted" : "Sent back for rework"}
              </Badge>
              {r.details_visible ? (
                <span className="text-slate-800">
                  Rating {r.rating}/5{r.comment ? ` · “${r.comment}”` : ""}
                </span>
              ) : (
                <span className="text-slate-500">Rating and comment are visible only to reviewers and the assignee.</span>
              )}
              <span className="text-xs text-slate-500">
                by {r.reviewer_name ?? "a reviewer"} · {apiDate(r.created_at).toLocaleString()}
              </span>
            </li>
          ))}
        </ul>
      )}

      {task.lesson_id ? (
        <p className="text-sm text-slate-700">
          <strong>Organizational memory:</strong>{" "}
          <Link href={`/memory?lesson=${task.lesson_id}`} className="text-indigo-700 hover:underline">
            lesson saved from this work
          </Link>
          {task.lesson_archived && " (archived)"}
        </p>
      ) : (
        task.status === "done" && onCreateLesson && (
          <Button variant="secondary" onClick={onCreateLesson} disabled={busy}>
            Save lesson to memory
          </Button>
        )
      )}

      {task.artifacts.map((a) => (
        <details key={a.id} className="rounded-lg border border-slate-200 bg-slate-50">
          <summary className="cursor-pointer px-3 py-2 text-sm font-medium text-slate-800">
            Document: {a.title}
            <span className="ml-2 font-normal text-slate-500">
              by {a.produced_by_name ?? "unknown"} · {apiDate(a.created_at).toLocaleString()}
            </span>
          </summary>
          <pre className="max-h-96 overflow-auto whitespace-pre-wrap border-t border-slate-200 bg-white px-3 py-3 text-xs leading-relaxed text-slate-800">
            {a.content}
          </pre>
        </details>
      ))}
    </div>
  );
}
