"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { Suspense, useState } from "react";

import {
  BoardIcon, CalendarIcon, ChevronDownIcon, ClockIcon, DocIcon, FlagIcon, InfoIcon, MemoryIcon, PlusIcon, TargetIcon,
} from "@/components/icons";
import { DecisionStory } from "@/components/decision-story";
import { useSession } from "@/components/session-provider";
import { TaskActions, reviewBody, type TaskActionHandlers } from "@/components/task-actions";
import { useToast, type ToastInput } from "@/components/toaster";
import {
  Avatar, Badge, Button, Card, EmptyState, ErrorState, Field, LoadingState, Notice, Page, PageHeader, ProgressRing,
  ScoreBar, controlClass, cx, inputClass, pct, type Tone,
} from "@/components/ui";
import { ApiError, apiPost } from "@/lib/api";
import { apiDate, dueText, shortDate, timeAgo } from "@/lib/dates";
import { knownName } from "@/lib/hints";
import type {
  Decision,
  DecisionList,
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
    <Suspense fallback={<Page><LoadingState /></Page>}>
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

const BACK = { href: "/projects", label: "All projects" };

function ProjectContent() {
  const { id } = useParams<{ id: string }>();
  const { me, can } = useSession();
  const toast = useToast();
  const project = useApi<ProjectDetail>(`/api/projects/${id}`);
  const recs = useApi<ProjectProposals>(`/api/projects/${id}/proposals`);
  const isManager = can("projects.manage");
  const active = project.data?.status === "active";
  // Everyone in the workspace (for "assign someone else") and the workspace's skills (for new tasks).
  const employees = useApi<EmployeeSummary[]>(isManager && active ? "/api/employees" : null);
  const org = useApi<Organization>(isManager && active ? "/api/organization" : null);

  // "Why this date?" for tasks that came from a client message
  const decisions = useApi<DecisionList>(can("promises.manage") ? `/api/memory/decisions?project_id=${id}` : null);

  const [busy, setBusy] = useState(false);
  const [adding, setAdding] = useState(false);

  // The name is known from the list we came from, so the title is drawn at once (and glides in).
  const titleName = `project-title-${id}`;
  if (project.error) return <Page><PageHeader title="Project" back={BACK} /><ErrorState error={project.error} /></Page>;
  if (recs.error) return <Page><PageHeader title="Project" back={BACK} /><ErrorState error={recs.error} /></Page>;
  if (!project.data || !recs.data) {
    const hinted = knownName(`project:${id}`);
    return (
      <Page>
        <PageHeader title={hinted ?? "Loading project…"} back={BACK} titleName={hinted ? titleName : undefined} />
        <LoadingState rows={2} />
      </Page>
    );
  }

  const p = project.data;
  const recByTask = new Map(recs.data.tasks.map((t) => [t.task_id, t]));
  const done = p.task_count - p.open_task_count;
  const inReview = p.tasks.filter((t) => t.status === "review").length;

  /** Run an action; on success show `success`, on failure the server's reason. Always refresh. */
  async function run(action: () => Promise<unknown>, success?: ToastInput): Promise<boolean> {
    if (busy) return false; // guards against double clicks; the backend also rejects duplicates
    setBusy(true);
    try {
      await action();
      if (success) toast(success);
      return true;
    } catch (err) {
      toast({ tone: "bad", title: "That didn't work", description: err instanceof ApiError ? err.message : String(err) });
      return false;
    } finally {
      setBusy(false);
      project.reload();
      recs.reload();
      employees.reload();
      decisions.reload();
    }
  }

  // Adding a task refreshes the suggestions for every unassigned task (they are balanced together).
  const addTask = (body: NewTask) =>
    run(async () => {
      await apiPost(`/api/projects/${id}/tasks`, body);
      await apiPost(`/api/projects/${id}/allocate`);
    }, {
      title: "Task added",
      description: body.required_skills.length
        ? "The best-fitting people are suggested below it."
        : "No skills were picked, so choose who does it below.",
    });
  const refreshSuggestions = () => run(() => apiPost(`/api/projects/${id}/allocate`), { title: "Suggestions refreshed", tone: "info" });
  const assign = (task: ProjectTask, employeeId: number, name: string, reason?: string) =>
    run(() => apiPost(`/api/tasks/${task.id}/assign`, { employee_id: employeeId, ...(reason ? { reason } : {}) }),
      { title: `Assigned to ${name}`, description: task.title });

  const taskHandlers: TaskActionHandlers = {
    onStart: (taskId) => run(() => apiPost(`/api/tasks/${taskId}/start`), { title: "Work started" }),
    onSubmit: (taskId, note) => run(() => apiPost(`/api/tasks/${taskId}/submit`, note ? { note } : {}),
      { title: "Submitted for review", description: "A reviewer will accept it or send it back." }),
    onReview: (taskId, review) => run(() => apiPost(`/api/tasks/${taskId}/review`, reviewBody(review)),
      review.outcome === "accepted"
        ? { title: "Work accepted", description: review.lesson ? "The lesson was saved to memory." : undefined }
        : { title: "Sent back for rework", description: "The assignee sees your comment." }),
  };

  return (
    <Page>
      <PageHeader
        title={p.title}
        titleName={titleName}
        back={BACK}
        subtitle={p.deadline ? `Due ${shortDate(p.deadline)} · ${p.status === "active" ? dueText(p.deadline) : "completed"}` : "No deadline"}
      >
        {p.status === "completed" ? <Badge tone="green" dot>Completed</Badge> : <Badge tone="blue" dot>Active</Badge>}
        {isManager && active && !adding && <Button icon={<PlusIcon />} onClick={() => setAdding(true)}>Add task</Button>}
      </PageHeader>

      <div className="grid gap-6 lg:grid-cols-3">
        <Card title="About this project" icon={<InfoIcon />} className="lg:col-span-2">
          {p.description ? (
            <p className="whitespace-pre-line text-sm leading-relaxed text-fg">{p.description}</p>
          ) : (
            <p className="text-sm text-fg-3">No description.</p>
          )}
          <details className="group mt-5 rounded-xl border border-line bg-surface-2 text-sm">
            <summary className="flex cursor-pointer list-none items-center justify-between gap-2 px-3.5 py-2.5 font-medium text-fg-2">
              How people are suggested
              <ChevronDownIcon className="h-4 w-4 transition-transform group-open:rotate-180" />
            </summary>
            <div className="space-y-2 border-t border-line px-3.5 py-3 text-xs text-fg-2">
              <p className="font-mono text-[11px] text-fg">
                score = 0.55 × skill match + 0.25 × capacity left after the task + 0.20 × availability
              </p>
              <p>Suggestions never assign anyone: a person who manages projects chooses.</p>
              <p>Past reviews and personal details are never used. Similar past work is shown for you to read, but doesn&apos;t change the score.</p>
            </div>
          </details>
        </Card>

        <Card title="Progress" icon={<TargetIcon />}>
          <div className="flex items-center gap-5">
            <ProgressRing ratio={p.task_count ? done / p.task_count : 0} tone={p.status === "completed" ? "ok" : "brand"} label="Tasks done" />
            <dl className="grid flex-1 grid-cols-2 gap-x-4 gap-y-2 text-sm">
              <dt className="text-fg-3">Tasks</dt><dd className="text-right font-semibold tabular-nums text-fg">{p.task_count}</dd>
              <dt className="text-fg-3">Open</dt><dd className="text-right font-semibold tabular-nums text-fg">{p.open_task_count}</dd>
              <dt className="text-fg-3">Unassigned</dt>
              <dd className={cx("text-right font-semibold tabular-nums", p.unassigned_task_count ? "text-warn-ink" : "text-fg")}>{p.unassigned_task_count}</dd>
              <dt className="text-fg-3">In review</dt><dd className="text-right font-semibold tabular-nums text-fg">{inReview}</dd>
            </dl>
          </div>
          {isManager && active && p.unassigned_task_count > 0 && (
            <Button variant="secondary" size="sm" onClick={refreshSuggestions} disabled={busy} className="mt-4 w-full">
              Refresh suggestions
            </Button>
          )}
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

      <div className="mb-3 mt-8 flex items-center justify-between">
        <h2 className="flex items-center gap-2 text-sm font-semibold text-fg">
          <BoardIcon className="h-4 w-4 text-fg-3" /> Tasks <span className="font-normal text-fg-3">{p.tasks.length}</span>
        </h2>
      </div>
      <div className="aa-stagger space-y-4">
        {p.tasks.length === 0 && (
          <Card>
            <EmptyState
              icon={<BoardIcon />}
              title="No tasks yet"
              action={isManager && active && !adding ? <Button icon={<PlusIcon />} onClick={() => setAdding(true)}>Add the first task</Button> : undefined}
            >
              {isManager && active ? "Add the first task to see who fits it." : "A manager adds the tasks."}
            </EmptyState>
          </Card>
        )}
        {p.tasks.map((t, i) => (
          <TaskCard
            key={t.id}
            index={i}
            task={t}
            rec={recByTask.get(t.id)}
            decision={decisions.data?.results.find((d) => d.task_id === t.id)}
            canAssign={isManager && active && t.assignee_id === null}
            employees={employees.data ?? []}
            busy={busy}
            onAssign={(employeeId, name, reason) => assign(t, employeeId, name, reason)}
            onCreateLesson={can("memory.manage")
              ? () => run(() => apiPost(`/api/tasks/${t.id}/lesson`), { title: "Lesson saved to memory" })
              : undefined}
            actions={<TaskActions task={t} me={me} canWork={active} busy={busy} handlers={taskHandlers} />}
          />
        ))}
      </div>
    </Page>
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
    <Card title="Add a task" icon={<PlusIcon />} className="aa-pop mt-6">
      <form
        className="grid gap-4 sm:grid-cols-4"
        onSubmit={(e) => {
          e.preventDefault();
          if (!valid) return;
          onAdd({ title, description, required_skills: chosen, estimated_hours: Number(hours), priority, ...(due ? { due_date: due } : {}) });
        }}
      >
        <Field label="Task" className="sm:col-span-4">
          <input className={inputClass} value={title} onChange={(e) => setTitle(e.target.value)} maxLength={200}
                 placeholder="e.g. Edit the training video" autoFocus required />
        </Field>
        <Field label="Details" optional className="sm:col-span-4">
          <textarea className={inputClass} rows={2} maxLength={5000} value={description} onChange={(e) => setDescription(e.target.value)} />
        </Field>
        <Field label="Hours">
          <input type="number" min={0.5} max={500} step={0.5} className={inputClass} value={hours} onChange={(e) => setHours(e.target.value)} />
        </Field>
        <Field label="Priority">
          <select className={inputClass} value={priority} onChange={(e) => setPriority(e.target.value as NewTask["priority"])}>
            <option value="high">High</option>
            <option value="medium">Medium</option>
            <option value="low">Low</option>
          </select>
        </Field>
        <Field label="Due" optional="else the project deadline" className="sm:col-span-2">
          <input type="date" className={inputClass} value={due} onChange={(e) => setDue(e.target.value)} />
        </Field>
        <fieldset className="sm:col-span-4">
          <legend className="text-sm font-medium text-fg-2">Skills needed</legend>
          <p className="mt-0.5 text-xs text-fg-3">People are suggested by how well they match these skills.</p>
          {!skills || skills.length === 0 ? (
            <p className="mt-1 text-xs text-fg-3">{skills ? "No skills in this workspace yet. Add them on someone's page under People." : "Loading skills…"}</p>
          ) : (
            <div className="mt-2 flex flex-wrap gap-1.5">
              {skills.map((s) => {
                const on = chosen.includes(s);
                return (
                  <button
                    key={s}
                    type="button"
                    aria-pressed={on}
                    onClick={() => toggle(s)}
                    className={cx(
                      "rounded-full px-3 py-1 text-xs font-medium ring-1 ring-inset transition-all duration-150 active:scale-95",
                      "focus-visible:outline-2 focus-visible:outline-brand",
                      on ? "bg-brand text-white ring-brand" : "bg-surface text-fg-2 ring-line-strong hover:bg-surface-2 hover:text-fg",
                    )}
                  >
                    {s}
                  </button>
                );
              })}
            </div>
          )}
        </fieldset>
        <div className="flex gap-2 sm:col-span-4">
          <Button type="submit" loading={busy} disabled={!valid}>{busy ? "Adding…" : "Add task"}</Button>
          <Button variant="ghost" onClick={onCancel} disabled={busy}>Cancel</Button>
        </div>
      </form>
    </Card>
  );
}

// ----------------------------------------------------------------- task card
function TaskCard(props: {
  index: number;
  task: ProjectTask;
  rec: TaskProposals | undefined;
  decision: Decision | undefined;
  canAssign: boolean;
  employees: EmployeeSummary[];
  busy: boolean;
  onAssign: (employeeId: number, name: string, reason?: string) => void;
  onCreateLesson?: () => void;
  actions: React.ReactNode;
}) {
  const { task, rec, canAssign, busy } = props;
  const status = TASK_STATUS[task.status] ?? { label: task.status, tone: "slate" as Tone };
  const proposals = rec?.proposals ?? [];
  const excluded = Object.entries(rec?.excluded ?? {});

  return (
    <section
      style={{ "--i": props.index } as React.CSSProperties}
      className={cx(
        "rounded-2xl border bg-surface p-5 shadow-card transition-colors",
        task.assignee_id === null ? "border-warn-line" : "border-line",
      )}
    >
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="min-w-0 flex-1">
          <h3 className="font-semibold text-fg">{task.title}</h3>
          {task.description && <p className="mt-1 text-sm text-fg-2">{task.description}</p>}
          <div className="mt-2.5 flex flex-wrap items-center gap-1.5">
            {task.required_skills.map((s) => (
              <Badge key={s} tone="blue">{s}</Badge>
            ))}
            <Badge><ClockIcon className="h-3 w-3" />{task.estimated_hours} h</Badge>
            {task.priority === "high" ? <Badge tone="red"><FlagIcon className="h-3 w-3" />High priority</Badge> : <Badge>{task.priority} priority</Badge>}
            {task.due_date && <Badge><CalendarIcon className="h-3 w-3" />due {shortDate(task.due_date)}</Badge>}
          </div>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          {task.assignee_name ? (
            <span className="inline-flex items-center gap-2 rounded-full border border-line bg-surface-2 py-0.5 pl-0.5 pr-2.5 text-xs font-medium text-fg">
              <Avatar name={task.assignee_name} size="sm" />
              {task.assignee_name}
            </span>
          ) : (
            <Badge tone="amber" dot>Unassigned</Badge>
          )}
          {task.assignee_id !== null && <Badge tone={status.tone} dot>{status.label}</Badge>}
          {task.rework_count > 0 && <Badge tone="amber">Sent back {task.rework_count}×</Badge>}
        </div>
      </div>

      {props.decision && (
        <details className="group mt-4 rounded-xl border border-line">
          <summary className="flex cursor-pointer list-none items-center justify-between rounded-xl px-3.5 py-2.5 text-sm font-medium text-fg-2 focus-visible:outline-2 focus-visible:outline-brand">
            Why this date?
            <ChevronDownIcon className="h-4 w-4 transition-transform group-open:rotate-180" />
          </summary>
          <div className="border-t border-line px-3.5 py-3.5"><DecisionStory decision={props.decision} /></div>
        </details>
      )}

      {(rec?.lessons ?? []).length > 0 && (
        <div className="mt-4 rounded-xl bg-ok-soft px-3.5 py-3 text-sm">
          <p className="flex items-center gap-1.5 text-xs font-medium text-ok-ink"><MemoryIcon className="h-3.5 w-3.5" /> Learned from similar work</p>
          <ul className="mt-1.5 space-y-1.5">
            {rec!.lessons.map((l) => (
              <li key={l.id} className="text-fg">
                {l.takeaway}{" "}
                <Link href={`/memory?lesson=${l.id}`} className="whitespace-nowrap rounded text-xs font-medium text-ok-ink underline-offset-2 hover:underline focus-visible:outline-2 focus-visible:outline-brand">
                  From “{l.task_title}”
                </Link>
              </li>
            ))}
          </ul>
        </div>
      )}

      {/* Suggestions: shown in full while the task is unassigned, folded away afterwards. */}
      {proposals.length > 0 &&
        (task.assignee_id !== null ? (
          <details className="group mt-4 rounded-xl border border-line">
            <summary className="flex cursor-pointer list-none items-center justify-between px-3.5 py-2.5 text-sm text-fg-2">
              Who else was suggested? ({proposals.length} compared)
              <ChevronDownIcon className="h-4 w-4 transition-transform group-open:rotate-180" />
            </summary>
            <ol className="divide-y divide-line border-t border-line px-3.5">
              {proposals.map((p) => (
                <ProposalRow key={p.id} proposal={p} />
              ))}
            </ol>
          </details>
        ) : (
          <div className="mt-4">
            <p className="mb-1 text-xs font-medium text-fg-3">Suggested people</p>
            <ol className="space-y-2">
              {proposals.map((p) => (
                <ProposalRow
                  key={p.id}
                  proposal={p}
                  boxed
                  action={canAssign && (
                    <Button size="sm" variant={p.rank === 1 ? "primary" : "secondary"} onClick={() => props.onAssign(p.candidate_id, p.candidate_name)} disabled={busy}>
                      Assign
                    </Button>
                  )}
                />
              ))}
            </ol>
          </div>
        ))}

      {task.assignee_id === null && rec?.needs_manual_assignment && (
        <Notice tone="warn" className="mt-4">
          {task.required_skills.length
            ? "Nobody in the workspace has these skills and time. Choose someone below."
            : "No skills were picked for this task, so nobody can be suggested. Choose someone below."}
        </Notice>
      )}
      {task.assignee_id === null && rec?.eligible_count != null && (
        <p className="mt-3 text-xs text-fg-3">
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
  onAssign: (employeeId: number, name: string, reason?: string) => void;
}) {
  const [personId, setPersonId] = useState("");
  const [reason, setReason] = useState("");
  const selectId = `assign-${taskTitle}`;
  if (employees.length === 0) return null;
  const person = employees.find((e) => String(e.id) === personId);
  return (
    <div className="mt-4 flex flex-wrap items-center gap-2 border-t border-line pt-4">
      <label htmlFor={selectId} className="text-sm font-medium text-fg-2">
        Or assign someone else
      </label>
      <select id={selectId} value={personId} onChange={(e) => setPersonId(e.target.value)} className={cx(controlClass, "max-w-full")}>
        <option value="">Choose a person…</option>
        {employees.map((e) => (
          <option key={e.id} value={e.id} disabled={e.availability_label === "unavailable"}>
            {e.name} · {e.title} · {pct(e.workload_ratio)} load{e.availability_label === "unavailable" ? " · unavailable" : ""}
          </option>
        ))}
      </select>
      {person && (
        <>
          <input
            value={reason}
            onChange={(e) => setReason(e.target.value)}
            placeholder="Why this person? (optional)"
            maxLength={1000}
            aria-label={`Reason for choosing this person for ${taskTitle}`}
            className={cx(controlClass, "min-w-0 flex-1 basis-48")}
          />
          <Button size="sm" onClick={() => onAssign(person.id, person.name, reason.trim() || undefined)} disabled={busy}>
            Assign
          </Button>
        </>
      )}
    </div>
  );
}

function ProposalRow({ proposal: p, action, boxed }: { proposal: Proposal; action?: React.ReactNode; boxed?: boolean }) {
  const status = PROPOSAL_STATUS[p.status];
  const b = p.breakdown;
  const best = p.rank === 1;
  return (
    <li className={cx(
      boxed ? "rounded-xl border p-3 transition-colors" : "py-3",
      boxed && (best ? "border-brand-line bg-brand-soft/60" : "border-line hover:bg-surface-2"),
    )}>
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex min-w-0 items-center gap-2.5">
          <Avatar name={p.candidate_name} size="md" />
          <div className="min-w-0">
            <div className="flex flex-wrap items-center gap-2">
              <span className="text-sm font-semibold text-fg">{p.candidate_name}</span>
              {best ? <Badge tone="brand">Best fit</Badge> : <span className="text-xs font-medium text-fg-3">Option {p.rank}</span>}
              {b.over_capacity && <Badge tone="red">Over capacity</Badge>}
              {status && <Badge tone={status.tone}>{status.label}</Badge>}
            </div>
            <p className="mt-0.5 text-xs tabular-nums text-fg-3">
              Skill match {pct(b.skill_match)} · Capacity left {pct(b.capacity_after)} · Availability {pct(b.availability)}
            </p>
          </div>
        </div>
        <div className="flex items-center gap-3">
          <ScoreBar score={p.score} />
          {action}
        </div>
      </div>
      <p className="mt-2 text-sm text-fg-2">{p.explanation}</p>
      {p.similar_work.length > 0 && (
        <p className="mt-1.5 text-sm text-fg-2">
          <span className="font-medium text-fg">Has done similar work:</span>{" "}
          {p.similar_work.map((w, i) => (
            <span key={w.task_id}>
              {i > 0 && ", "}
              <Link href={`/projects/${w.project_id}`} title={w.project_title} className="rounded text-brand-ink hover:underline focus-visible:outline-2 focus-visible:outline-brand">
                {w.title}
              </Link>
            </span>
          ))}
        </p>
      )}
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
    <div className="mt-4 space-y-3 border-t border-line pt-4 empty:hidden">
      {actions}

      {task.reviews.length > 0 && (
        <ul className="space-y-1.5">
          {task.reviews.map((r) => (
            <li key={r.id} className="flex flex-wrap items-center gap-2 rounded-xl border border-line bg-surface-2 px-3 py-2 text-sm">
              <Badge tone={r.outcome === "accepted" ? "green" : "amber"} dot>
                {r.outcome === "accepted" ? "Accepted" : "Sent back for rework"}
              </Badge>
              {r.details_visible ? (
                <span className="text-fg">
                  <span className="text-amber-500" aria-hidden="true">{"★".repeat(r.rating ?? 0)}</span>
                  <span className="sr-only">Rating {r.rating} of 5</span>
                  {r.comment ? <span className="ml-1.5">“{r.comment}”</span> : ""}
                </span>
              ) : (
                <span className="text-fg-3">Rating and comment are visible only to reviewers and the assignee.</span>
              )}
              <span className="ml-auto text-xs text-fg-3">
                {r.reviewer_name ?? "A reviewer"} · <time dateTime={r.created_at} title={apiDate(r.created_at).toLocaleString()}>{timeAgo(r.created_at)}</time>
              </span>
            </li>
          ))}
        </ul>
      )}

      {task.lesson_id ? (
        <p className="flex items-center gap-2 text-sm text-fg-2">
          <MemoryIcon className="h-4 w-4 text-ok" />
          <Link href={`/memory?lesson=${task.lesson_id}`} className="font-medium text-brand-ink hover:underline">
            Lesson saved to organizational memory
          </Link>
          {task.lesson_archived && <Badge>archived</Badge>}
        </p>
      ) : (
        task.status === "done" && onCreateLesson && (
          <Button variant="secondary" size="sm" icon={<MemoryIcon className="h-4 w-4" />} onClick={onCreateLesson} disabled={busy}>
            Save lesson to memory
          </Button>
        )
      )}

      {task.artifacts.map((a) => (
        <details key={a.id} className="group rounded-xl border border-line bg-surface-2">
          <summary className="flex cursor-pointer list-none items-center gap-2 px-3.5 py-2.5 text-sm">
            <DocIcon className="h-4 w-4 text-fg-3" />
            <span className="font-medium text-fg">{a.title}</span>
            <span className="truncate text-xs text-fg-3">
              by {a.produced_by_name ?? "unknown"} · {timeAgo(a.created_at)}
            </span>
            <ChevronDownIcon className="ml-auto h-4 w-4 shrink-0 text-fg-3 transition-transform group-open:rotate-180" />
          </summary>
          <pre className="max-h-96 overflow-auto whitespace-pre-wrap border-t border-line bg-surface px-3.5 py-3 font-sans text-sm leading-relaxed text-fg">
            {a.content}
          </pre>
        </details>
      ))}
    </div>
  );
}
