"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { Suspense, useEffect, useState } from "react";

import { Icon } from "@/components/icon";
import { ProjectWorkflow } from "@/components/project-workflow";

import { useSession } from "@/components/session-provider";
import { TaskActions, reviewBody, type TaskActionHandlers } from "@/components/task-actions";
import { TaskWork } from "@/components/task-work";
import { Badge, Button, Card, ErrorState, LoadingState, PageHeader, ScoreBar, cx, pct, type Tone } from "@/components/ui";
import { ApiError, apiPost } from "@/lib/api";
import { apiDate } from "@/lib/dates";
import { stageInfo } from "@/lib/stages";
import type {
  AgentSummary,
  EmployeeSummary,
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

const keyOf = (type: string, id: number) => `${type}:${id}`;
const recommendedKey = (t: TaskProposals) =>
  t.proposals[0] ? keyOf(t.proposals[0].candidate_type, t.proposals[0].candidate_id) : "";

const PROPOSAL_STATUS: Record<string, { label: string; tone: Tone } | undefined> = {
  approved: { label: "Approved", tone: "green" },
  overridden: { label: "Overridden by manager", tone: "amber" },
  rejected: { label: "Not chosen", tone: "slate" },
};

function ProjectContent() {
  const { id } = useParams<{ id: string }>();
  const { me, demoUser } = useSession();
  const project = useApi<ProjectDetail>(`/api/projects/${id}`);
  const recs = useApi<ProjectProposals>(`/api/projects/${id}/proposals`);

  const isManager = me?.user.role === "manager";
  const stage = recs.data?.pipeline_stage ?? "";
  const approval = recs.data?.approval ?? null;
  const awaiting = stage === "awaiting_approval" && approval?.status === "pending";
  const canDecide = isManager && awaiting;
  const canRerun = isManager && ["allocate", "request_approval", "awaiting_approval"].includes(stage);

  // Everyone in the organization, for manual overrides (only loaded when a manager can decide).
  const employees = useApi<EmployeeSummary[]>(canDecide ? "/api/employees" : null);
  const agents = useApi<AgentSummary[]>(canDecide ? "/api/agents" : null);

  const [choices, setChoices] = useState<Record<number, string>>({});
  const [reasons, setReasons] = useState<Record<number, string>>({});
  const [busy, setBusy] = useState(false);
  const [actionError, setActionError] = useState<string | null>(null);
  const [rejectOpen, setRejectOpen] = useState(false);
  const [rejectReason, setRejectReason] = useState("");

  const loaded = !!project.data && !!recs.data;
  useEffect(() => {
    if (!loaded) return;
    const anchor = window.location.hash.slice(1);
    if (anchor) document.getElementById(anchor)?.scrollIntoView({ block: "start" });
  }, [id, loaded]);

  if (project.error) return <ErrorState error={project.error} />;
  if (recs.error) return <ErrorState error={recs.error} />;
  if (!project.data || !recs.data) return <LoadingState />;

  const p = project.data;
  const taskById = new Map(p.tasks.map((t) => [t.id, t]));
  const open = recs.data.tasks.filter((t) => t.assignee_id === null && t.status !== "done");
  const selected = (t: TaskProposals) => choices[t.task_id] ?? recommendedKey(t);
  const isOverride = (t: TaskProposals) => selected(t) !== "" && selected(t) !== recommendedKey(t);
  const missingChoice = open.filter((t) => selected(t) === "");
  const missingReason = open.filter((t) => isOverride(t) && (reasons[t.task_id] ?? "").trim().length < 3);
  const overrideCount = open.filter(isOverride).length;

  async function run(action: () => Promise<unknown>) {
    if (busy) return; // guards against double clicks; the backend also rejects duplicates
    setBusy(true);
    setActionError(null);
    try {
      await action();
      setChoices({});
      setReasons({});
      setRejectOpen(false);
      setRejectReason("");
    } catch (err) {
      setActionError(err instanceof ApiError ? err.message : String(err));
    } finally {
      setBusy(false);
      project.reload();
      recs.reload();
    }
  }

  const approve = () =>
    run(() =>
      apiPost(`/api/projects/${id}/approve`, demoUser, {
        approval_id: approval!.id,
        overrides: open.filter(isOverride).map((t) => {
          const [candidate_type, candidate_id] = selected(t).split(":");
          return { task_id: t.task_id, candidate_type, candidate_id: Number(candidate_id), reason: reasons[t.task_id].trim() };
        }),
      }),
    );
  const reject = () =>
    run(() => apiPost(`/api/projects/${id}/reject`, demoUser, { approval_id: approval!.id, reason: rejectReason.trim() }));
  const rerun = () => run(() => apiPost(`/api/projects/${id}/allocate`, demoUser));

  // AI agent work (only after the assignments were approved)
  const canManageWork = isManager && p.pipeline_stage === "execute";
  const agentTasks = p.tasks.filter((t) => t.assignee_type === "agent");
  const readyAgentTasks = agentTasks.filter((t) => t.status === "todo");
  const runAgent = (taskId: number) => run(() => apiPost(`/api/tasks/${taskId}/run-agent`, demoUser));
  const runAll = () => run(() => apiPost(`/api/projects/${id}/execute`, demoUser));
  const decideSensitive = (approvalId: number, decision: "approve" | "reject", reason?: string) =>
    run(() => apiPost(`/api/approvals/${approvalId}/decide`, demoUser, { decision, ...(reason ? { reason } : {}) }));

  // People's work: start, submit for review, and a manager's review
  const taskHandlers: TaskActionHandlers = {
    onStart: (taskId) => run(() => apiPost(`/api/tasks/${taskId}/start`, demoUser)),
    onSubmit: (taskId, note) => run(() => apiPost(`/api/tasks/${taskId}/submit`, demoUser, note ? { note } : {})),
    onReview: (taskId, review) =>
      run(() =>
        apiPost(`/api/tasks/${taskId}/review`, demoUser, reviewBody(review)),
      ),
  };

  const stageBadge = stageInfo(p.pipeline_stage);
  const hasRecommendations = recs.data.method !== null;
  const pendingRequests = p.tasks.flatMap((task) => task.agent_runs.flatMap(
    (agentRun) => agentRun.sensitive_requests.filter((request) => request.status === "pending"),
  ));

  return (
    <>
      <Link href="/projects" className="text-sm text-indigo-700 hover:underline">
        ← All projects
      </Link>
      <div className="mt-2">
        <PageHeader title={p.title} subtitle={`${p.task_count} tasks · ${p.unassigned_task_count} unassigned`}>
          <Badge tone={stageBadge.tone}>{stageBadge.label}</Badge>
        </PageHeader>
      </div>

      <ProjectWorkflow
        key={p.id}
        project={p}
        hasAssignments={hasRecommendations || canRerun}
        hasAgents={p.pipeline_stage === "execute" && agentTasks.length > 0}
        pendingRequests={pendingRequests}
      />

      <div id="project-goal" className="grid gap-6 lg:grid-cols-3">
        <Card title="Goal" className="lg:col-span-2">
          <p className="text-sm text-slate-800">{p.goal_text}</p>
          {p.plan && (
            <div className="mt-4 border-t border-slate-100 pt-3 text-xs text-slate-600">
              <Badge tone={p.plan.mode === "demo" ? "violet" : "blue"}>{p.plan.label}</Badge>
              {p.plan_summary && <p className="mt-2">{p.plan_summary}</p>}
            </div>
          )}
        </Card>
        <Card title="How recommendations are scored">
          {hasRecommendations ? (
            <div className="space-y-2 text-xs text-slate-600">
              <ScoreWeights weights={recs.data.weights} />
              <p>Every score is between 0 and 1. Same inputs always give the same result.</p>
              <p>Explanations: {recs.data.explanation_source}.</p>
              <p>Past evaluations and personal attributes are never used.</p>
            </div>
          ) : (
            <p className="text-xs text-slate-600">This project has no recommendations (it was not planned by WorkforceOS).</p>
          )}
        </Card>
      </div>

      {/* ---------------------------------------------------------------- approval panel */}
      {(hasRecommendations || canRerun) && (
        <section
          id="assignment-approval"
          className={cx(
            "project-approval mt-6 rounded-xl border p-5 shadow-sm",
            awaiting ? "border-amber-300 bg-amber-50" : approval?.status === "approved" ? "border-emerald-200 bg-emerald-50" : "border-slate-200 bg-white",
          )}
          data-decision={approval?.status}
          aria-label="Approval"
        >
          {approval && <span id={`approval-${approval.id}`} />}
          {awaiting ? (
            <>
              <h2 className="text-sm font-semibold text-slate-900">Waiting for manager approval</h2>
              <p className="mt-1 text-sm text-slate-700">
                The assignments below are recommendations. <strong>Nothing is assigned until a manager approves.</strong>
              </p>
            </>
          ) : approval?.status === "approved" ? (
            <p className="decision-receipt text-sm text-emerald-900">
              <Icon name="check" size={17} /> <strong>Approved</strong> by {approval.decided_by_name ?? "a manager"}
              {approval.decided_at ? ` on ${apiDate(approval.decided_at).toLocaleString()}` : ""}. The tasks are assigned.
            </p>
          ) : approval?.status === "rejected" ? (
            <p className="text-sm text-slate-800">
              <strong>Rejected</strong> by {approval.decided_by_name ?? "a manager"}: “{approval.reason}”. Nothing was assigned.
            </p>
          ) : (
            <p className="text-sm text-slate-700">Recommendations are not ready for approval yet.</p>
          )}

          {canDecide && (
            <div className="mt-4 space-y-3">
              <div className="flex flex-wrap items-center gap-2">
                <Button onClick={approve} disabled={busy || missingChoice.length > 0 || missingReason.length > 0}>
                  {busy ? "Working…" : `Approve ${open.length} assignments`}
                </Button>
                <Button variant="danger" onClick={() => setRejectOpen((v) => !v)} disabled={busy}>
                  Reject all
                </Button>
                <span className="text-xs text-slate-600">
                  {overrideCount === 0 ? "Using every recommendation." : `${overrideCount} manual override${overrideCount > 1 ? "s" : ""}.`}
                </span>
              </div>
              {missingChoice.length > 0 && (
                <p className="text-xs text-amber-800">Choose an assignee for: {missingChoice.map((t) => t.title).join(", ")}.</p>
              )}
              {missingReason.length > 0 && <p className="text-xs text-amber-800">Add a reason for each override.</p>}
              {rejectOpen && (
                <div className="flex flex-wrap items-center gap-2">
                  <input
                    value={rejectReason}
                    onChange={(e) => setRejectReason(e.target.value)}
                    placeholder="Reason for rejecting (required)"
                    maxLength={500}
                    aria-label="Reason for rejecting"
                    className="w-full max-w-md rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm"
                  />
                  <Button variant="danger" onClick={reject} disabled={busy || rejectReason.trim().length < 3}>
                    Confirm rejection
                  </Button>
                </div>
              )}
            </div>
          )}
          {!isManager && awaiting && <p className="mt-2 text-xs text-slate-600">Only managers can approve or reject.</p>}
          {canRerun && (
            <div className="mt-3">
              <Button variant="secondary" onClick={rerun} disabled={busy}>
                {hasRecommendations ? "Re-run recommendations" : "Run recommendations"}
              </Button>
            </div>
          )}
        </section>
      )}

      {/* ------------------------------------------------------------------ AI agent work */}
      {p.pipeline_stage === "execute" && agentTasks.length > 0 && (
        <section id="agent-work" className="mt-6 rounded-xl border border-violet-200 bg-violet-50 p-5 shadow-sm" aria-label="AI agent work">
          <h2 className="text-sm font-semibold text-slate-900">AI agent work</h2>
          <p className="mt-1 text-sm text-slate-700">
            {agentTasks.length} task{agentTasks.length === 1 ? " is" : "s are"} assigned to AI agents. Agents act only through
            permission-checked tools, save text documents, and hand their work to a human for review. Sensitive tools are never
            executed without approval.
          </p>
          <ul className="agent-shortcuts">
            {agentTasks.map((task) => {
              const latestRun = task.agent_runs[0];
              const waiting = task.agent_runs.flatMap((agentRun) => agentRun.sensitive_requests)
                .find((request) => request.status === "pending");
              const href = waiting ? `#approval-${waiting.approval_id}` : latestRun ? `#agent-run-${latestRun.id}` : `#task-${task.id}`;
              return (
                <li key={task.id}>
                  <a href={href} className="agent-shortcut" data-pending={!!waiting}>
                    <span className="agent-shortcut-icon"><Icon name={waiting ? "approval" : "agent"} /></span>
                    <span><strong>{task.assignee_name ?? "AI agent"}</strong><small>{task.title}</small></span>
                    <b>{waiting ? "View request" : latestRun ? "View run" : "View task"} <Icon name="arrow" size={13} /></b>
                  </a>
                </li>
              );
            })}
          </ul>
          {canManageWork && readyAgentTasks.length > 0 && (
            <div className="mt-3">
              <Button onClick={runAll} disabled={busy}>
                {busy ? "Working…" : `Run all ready AI agent tasks (${readyAgentTasks.length})`}
              </Button>
            </div>
          )}
          {!isManager && readyAgentTasks.length > 0 && <p className="mt-2 text-xs text-slate-600">Only managers can start AI agents.</p>}
        </section>
      )}

      {actionError && (
        <p role="alert" className="mt-4 rounded-lg border border-rose-200 bg-rose-50 px-3 py-2 text-sm text-rose-800">
          {actionError}
        </p>
      )}

      {/* ------------------------------------------------------------------------ tasks */}
      <section id="project-tasks" className="mt-6 space-y-4" aria-labelledby="project-tasks-title">
        <h2 id="project-tasks-title" className="text-lg font-semibold tracking-tight text-slate-900">Project tasks</h2>
        {recs.data.tasks.map((t) => (
          <TaskCard
            key={t.task_id}
            rec={t}
            task={taskById.get(t.task_id)}
            work={
              taskById.get(t.task_id) && (
                <TaskWork
                  task={taskById.get(t.task_id)!}
                  canRunAgent={canManageWork}
                  canDecide={!!isManager}
                  busy={busy}
                  actions={
                    <TaskActions
                      task={taskById.get(t.task_id)!}
                      me={me}
                      canWork={p.pipeline_stage === "execute"}
                      busy={busy}
                      handlers={taskHandlers}
                    />
                  }
                  onEvaluate={isManager ? () => run(() => apiPost(`/api/tasks/${t.task_id}/evaluate`, demoUser)) : undefined}
                  onCreateLesson={isManager ? () => run(() => apiPost(`/api/tasks/${t.task_id}/lesson`, demoUser)) : undefined}
                  onRunAgent={() => runAgent(t.task_id)}
                  onDecide={decideSensitive}
                />
              )
            }
            decidable={canDecide && t.assignee_id === null}
            selected={selected(t)}
            reason={reasons[t.task_id] ?? ""}
            needsReason={isOverride(t)}
            employees={employees.data ?? []}
            agents={agents.data ?? []}
            onSelect={(value) => setChoices((c) => ({ ...c, [t.task_id]: value }))}
            onReason={(value) => setReasons((r) => ({ ...r, [t.task_id]: value }))}
          />
        ))}
      </section>
    </>
  );
}

function TaskCard(props: {
  rec: TaskProposals;
  task: ProjectTask | undefined;
  work: React.ReactNode; // status, agent run and saved documents
  decidable: boolean;
  selected: string;
  reason: string;
  needsReason: boolean;
  employees: EmployeeSummary[];
  agents: AgentSummary[];
  onSelect: (value: string) => void;
  onReason: (value: string) => void;
}) {
  const { rec, task, decidable } = props;
  const proposed = new Set(rec.proposals.map((p) => keyOf(p.candidate_type, p.candidate_id)));
  const otherEmployees = props.employees.filter((e) => !proposed.has(keyOf("human", e.id)));
  const otherAgents = props.agents.filter((a) => a.status === "active" && !proposed.has(keyOf("agent", a.id)));
  const excluded = Object.entries(rec.excluded);
  const selectId = `assign-${rec.task_id}`;

  return (
    <section id={`task-${rec.task_id}`} className="project-task surface-panel rounded-xl border border-slate-200 bg-white p-5">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="min-w-0">
          <h3 className="font-semibold text-slate-900">{rec.title}</h3>
          {task?.description && <p className="mt-0.5 text-sm text-slate-600">{task.description}</p>}
          <div className="mt-2 flex flex-wrap items-center gap-1">
            {rec.required_skills.map((s) => (
              <Badge key={s} tone="blue">{s}</Badge>
            ))}
            <Badge>{rec.estimated_hours} h</Badge>
            <Badge tone={rec.priority === "high" ? "red" : "slate"}>{rec.priority} priority</Badge>
          </div>
        </div>
        {task?.assignee_name ? (
          <Badge tone="green">
            Assigned: {task.assignee_name}
            {task.assignee_type === "agent" ? " (AI agent)" : ""}
          </Badge>
        ) : (
          <Badge tone="amber">Unassigned</Badge>
        )}
      </div>

      {/* Once a task is assigned, the comparison is folded away so the work is easier to see. */}
      {rec.proposals.length > 0 &&
        (task?.assignee_id ? (
          <details className="mt-4 rounded-lg border border-slate-200">
            <summary className="cursor-pointer px-3 py-2 text-sm text-slate-700">
              Why this assignment? ({rec.proposals.length} candidates compared)
            </summary>
            <ol className="divide-y divide-slate-100 border-t border-slate-200 px-3">
              {rec.proposals.map((p) => (
                <ProposalRow key={p.id} proposal={p} />
              ))}
            </ol>
          </details>
        ) : (
          <ol className="mt-4 divide-y divide-slate-100 border-t border-slate-100">
            {rec.proposals.map((p) => (
              <ProposalRow key={p.id} proposal={p} chosen={decidable && props.selected === keyOf(p.candidate_type, p.candidate_id)} />
            ))}
          </ol>
        ))}

      {rec.needs_manual_assignment && (
        <p className="mt-4 rounded-lg border border-amber-200 bg-amber-50 px-3 py-2 text-sm text-amber-900">
          No eligible candidate was found for this task. A manager must choose an assignee manually.
        </p>
      )}

      {rec.eligible_count !== null && (
        <p className="mt-3 text-xs text-slate-500">
          {rec.eligible_count} eligible candidate{rec.eligible_count === 1 ? "" : "s"} considered.
          {excluded.length > 0 && ` Excluded: ${excluded.map(([why, n]) => `${n} ${why}`).join(", ")}.`}
        </p>
      )}

      {props.work}

      {decidable && (
        <div className="mt-4 flex flex-wrap items-center gap-2 border-t border-slate-100 pt-4">
          <label htmlFor={selectId} className="text-sm font-medium text-slate-700">
            Assign to
          </label>
          <select
            id={selectId}
            value={props.selected}
            onChange={(e) => props.onSelect(e.target.value)}
            className="max-w-full rounded-lg border border-slate-300 bg-white px-2 py-1.5 text-sm"
          >
            {rec.proposals.length === 0 && <option value="">Choose an assignee…</option>}
            {rec.proposals.map((p) => (
              <option key={p.id} value={keyOf(p.candidate_type, p.candidate_id)}>
                {p.rank === 1 ? "Recommended" : `Alternative #${p.rank}`}: {p.candidate_name} ({p.score.toFixed(2)})
              </option>
            ))}
            {otherEmployees.length > 0 && (
              <optgroup label="Other employees">
                {otherEmployees.map((e) => (
                  <option key={e.id} value={keyOf("human", e.id)}>
                    {e.name} · {e.title} · {pct(e.workload_ratio)} load
                    {e.availability_label === "unavailable" ? " · unavailable" : ""}
                  </option>
                ))}
              </optgroup>
            )}
            {otherAgents.length > 0 && (
              <optgroup label="Other AI agents">
                {otherAgents.map((a) => (
                  <option key={a.id} value={keyOf("agent", a.id)}>
                    {a.name}
                  </option>
                ))}
              </optgroup>
            )}
          </select>
          {props.needsReason && (
            <input
              value={props.reason}
              onChange={(e) => props.onReason(e.target.value)}
              placeholder="Reason for overriding (required)"
              maxLength={500}
              aria-label={`Reason for overriding the recommendation for ${rec.title}`}
              className="min-w-0 flex-1 rounded-lg border border-amber-300 bg-white px-3 py-1.5 text-sm"
            />
          )}
        </div>
      )}
    </section>
  );
}

const SCORE_FACTORS = [
  { key: "skill_match", label: "Skill match" },
  { key: "capacity_after", label: "Capacity left" },
  { key: "availability", label: "Availability" },
] as const;

function ScoreWeights({ weights }: { weights: ProjectProposals["weights"] }) {
  if (!weights || !SCORE_FACTORS.every(({ key }) => Number.isFinite(weights[key]))) {
    return <p>Recommendations consider skill match, remaining capacity and availability.</p>;
  }
  return (
    <div className="score-weights" aria-label="Recommendation score weights">
      <div className="weight-track" aria-hidden="true">
        {SCORE_FACTORS.map(({ key }) => <i key={key} data-factor={key} style={{ width: pct(weights[key]) }} />)}
      </div>
      <ul className="weight-legend">
        {SCORE_FACTORS.map(({ key, label }) => (
          <li key={key} data-factor={key}><b>{pct(weights[key])}</b> {label}</li>
        ))}
      </ul>
    </div>
  );
}

function ProposalRow({ proposal: p, chosen = false }: { proposal: Proposal; chosen?: boolean }) {
  const status = PROPOSAL_STATUS[p.status];
  const b = p.breakdown;
  return (
    <li className="candidate-row py-3" data-chosen={chosen}>
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex flex-wrap items-center gap-2">
          <span className={cx("text-xs font-semibold uppercase tracking-wide", p.rank === 1 ? "text-indigo-700" : "text-slate-500")}>
            {p.rank === 1 ? "Recommended" : `Alternative #${p.rank}`}
          </span>
          <span className="text-sm font-medium text-slate-900">{p.candidate_name}</span>
          {chosen && <span className="chosen-label"><Icon name="check" size={12} /> Selected</span>}
          {p.candidate_type === "agent" && <Badge tone="violet">AI agent</Badge>}
          {b.over_capacity && <Badge tone="red">Over capacity</Badge>}
          {status && <Badge tone={status.tone}>{status.label}</Badge>}
        </div>
        <ScoreBar score={p.score} />
      </div>
      <p className="mt-1 text-sm text-slate-600">{p.explanation}</p>
      <div className="proposal-metrics">
        {SCORE_FACTORS.map(({ key, label }) => (
          <div key={key} data-factor={key}>
            <span>{label} <strong>{pct(b[key])}</strong></span>
            <i aria-hidden="true"><b style={{ width: pct(b[key]) }} /></i>
          </div>
        ))}
      </div>
    </li>
  );
}
