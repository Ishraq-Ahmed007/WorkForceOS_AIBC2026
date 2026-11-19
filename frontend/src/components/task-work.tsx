"use client";

// The work on one task: its status, the AI agent's run (steps and sensitive
// requests) and the saved documents. Documents are shown as plain text only.

import Link from "next/link";
import { useState } from "react";

import { Icon } from "@/components/icon";
import { RunReplay } from "@/components/run-replay";
import { Badge, Button, type Tone } from "@/components/ui";
import { apiDate } from "@/lib/dates";
import type { AgentRun, ProjectTask, RunStep, SensitiveRequest } from "@/lib/types";

const TASK_STATUS: Record<string, { label: string; tone: Tone }> = {
  todo: { label: "To do", tone: "slate" },
  in_progress: { label: "In progress", tone: "blue" },
  review: { label: "In review", tone: "amber" },
  done: { label: "Done", tone: "green" },
};

const RUN_STATUS: Record<AgentRun["status"], { label: string; tone: Tone }> = {
  running: { label: "Running", tone: "blue" },
  succeeded: { label: "Finished", tone: "green" },
  blocked: { label: "Waiting for human approval", tone: "amber" },
  failed: { label: "Failed (changes undone)", tone: "red" },
};

const STEP_STATUS: Record<RunStep["status"], { label: string; tone: Tone }> = {
  ok: { label: "ok", tone: "green" },
  denied: { label: "denied", tone: "red" },
  error: { label: "refused", tone: "red" },
  approval_required: { label: "not executed: needs approval", tone: "amber" },
  approved: { label: "approved by a manager", tone: "green" },
  rejected: { label: "rejected by a manager", tone: "slate" },
};

export function TaskWork(props: {
  task: ProjectTask;
  canRunAgent: boolean;
  canDecide: boolean;
  busy: boolean;
  actions?: React.ReactNode; // start / submit / review controls
  onEvaluate?: () => void; // managers: create the evaluation of a done task that has none
  onCreateLesson?: () => void; // managers: create the lesson of a done task that has none
  onRunAgent: () => void;
  onDecide: (approvalId: number, decision: "approve" | "reject", reason?: string) => void;
}) {
  const { task, canRunAgent, canDecide, busy } = props;
  if (!task.assignee_type) return null;

  const status = TASK_STATUS[task.status] ?? { label: task.status, tone: "slate" as Tone };
  const isAgentTask = task.assignee_type === "agent";
  const latest = task.agent_runs[0];
  const canRun = isAgentTask && canRunAgent && task.status === "todo";
  const visibleRuns = task.agent_runs.filter(
    (run, index) => index === 0 || run.sensitive_requests.some((request) => request.status === "pending"),
  );

  return (
    <div className="mt-4 space-y-3 border-t border-slate-100 pt-4">
      <div className="flex flex-wrap items-center gap-2">
        <span className="text-xs font-medium uppercase tracking-wide text-slate-500">Work</span>
        <Badge tone={status.tone}>{status.label}</Badge>
        {task.rework_count > 0 && <Badge tone="amber">Sent back {task.rework_count}×</Badge>}
        {canRun && (
          <Button onClick={props.onRunAgent} disabled={busy}>
            {latest?.status === "failed" || task.rework_count > 0 ? "Run AI agent again" : "Run AI agent"}
          </Button>
        )}
        {canRun && <span className="text-xs text-slate-500">The agent works through permission-checked tools. Its result goes to review.</span>}
      </div>

      {props.actions}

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
                <span className="text-slate-500">Rating and comment are visible only to managers and the assignee.</span>
              )}
              <span className="text-xs text-slate-500">
                by {r.reviewer_name ?? "a manager"} · {apiDate(r.created_at).toLocaleString()}
              </span>
            </li>
          ))}
        </ul>
      )}

      {task.evaluation ? (
        <p className="rounded-lg border border-slate-200 bg-slate-50 px-3 py-2 text-sm text-slate-700">
          <strong>Evaluation:</strong>{" "}
          {task.evaluation.overall_status === "scored" && task.evaluation.final_overall !== null
            ? `${Math.round(task.evaluation.final_overall * 100)}% overall`
            : "insufficient evidence, no overall score"}{" "}
          · {task.evaluation.review_status.replace("_", " ")} ·{" "}
          <Link href="/evaluations" className="text-indigo-700 hover:underline">
            see the evidence
          </Link>
          <span className="block text-xs text-slate-500">Recommendation only, not an automated employment decision.</span>
        </p>
      ) : task.evaluation_hidden ? (
        <p className="text-xs text-slate-500">An evaluation exists. It is visible only to managers and the assignee.</p>
      ) : (
        task.status === "done" && props.onEvaluate && (
          <Button variant="secondary" onClick={props.onEvaluate} disabled={busy}>
            Generate evaluation
          </Button>
        )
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
        task.status === "done" && props.onCreateLesson && (
          <Button variant="secondary" onClick={props.onCreateLesson} disabled={busy}>
            Save lesson to memory
          </Button>
        )
      )}

      {visibleRuns.map((run) => (
        <RunView key={run.id} run={run} canManage={canDecide} busy={busy} onDecide={props.onDecide} />
      ))}

      {task.artifacts.map((a) => (
        <details key={a.id} className="rounded-lg border border-slate-200 bg-slate-50">
          <summary className="cursor-pointer px-3 py-2 text-sm font-medium text-slate-800">
            Document: {a.title}
            <span className="ml-2 font-normal text-slate-500">
              by {a.produced_by_name ?? "unknown"}
              {a.produced_by_type === "agent" ? " (AI agent)" : ""} · {apiDate(a.created_at).toLocaleString()}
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

function RunView({ run, canManage, busy, onDecide }: {
  run: AgentRun;
  canManage: boolean;
  busy: boolean;
  onDecide: (approvalId: number, decision: "approve" | "reject", reason?: string) => void;
}) {
  const status = RUN_STATUS[run.status];
  return (
    <div id={`agent-run-${run.id}`} className="agent-run space-y-2">
      <div className="flex flex-wrap items-center gap-2 text-sm">
        <span className="text-slate-700">
          {run.agent_name ?? "AI agent"} · run #{run.id}
        </span>
        <Badge tone={status.tone}>{status.label}</Badge>
        {run.generated_by && <Badge tone="violet">{run.generated_by}</Badge>}
      </div>
      {run.error && <p className="rounded-lg border border-rose-200 bg-rose-50 px-3 py-2 text-xs text-rose-800">{run.error}</p>}

      <RunReplay key={`${run.id}-${run.steps.length}-${run.status}`} run={run} />

      {run.sensitive_requests.map((r) => (
        <SensitiveRequestView key={r.approval_id} request={r} agentName={run.agent_name} canManage={canManage} busy={busy} onDecide={onDecide} />
      ))}

      <details className="agent-timeline rounded-lg border border-slate-200">
        <summary className="cursor-pointer px-3 py-2 text-sm text-slate-700">Steps ({run.steps.length})</summary>
        <ol className="agent-event-steps border-t border-slate-200 text-xs">
          {run.steps.map((s) => {
            const st = STEP_STATUS[s.status] ?? { label: s.status, tone: "slate" as Tone };
            return (
              <li key={s.seq} data-state={s.status}>
                <code className="font-mono text-slate-800">{s.tool}</code>
                {s.type === "ai" && <Badge tone="violet">AI step</Badge>}
                <Badge tone={st.tone}>{st.label}</Badge>
                {s.undone && <Badge tone="red">undone</Badge>}
                {s.detail && <span className="text-slate-500">{s.detail}</span>}
              </li>
            );
          })}
        </ol>
      </details>
    </div>
  );
}

function SensitiveRequestView({ request: r, agentName, canManage, busy, onDecide }: {
  request: SensitiveRequest;
  agentName: string | null;
  canManage: boolean;
  busy: boolean;
  onDecide: (approvalId: number, decision: "approve" | "reject", reason?: string) => void;
}) {
  const [rejecting, setRejecting] = useState(false);
  const [reason, setReason] = useState("");
  const args = Object.entries(r.args)
    .map(([k, v]) => `${k}: ${String(v)}`)
    .join(" · ");

  if (r.status !== "pending") {
    return (
      <p id={`approval-${r.approval_id}`} data-decision={r.status} className="request-receipt project-approval rounded-lg border border-slate-200 bg-slate-50 px-3 py-2 text-xs text-slate-700">
        <Icon name={r.status === "approved" ? "check" : "close"} size={15} /> Sensitive tool <code className="font-mono">{r.tool}</code>: <strong>{r.status}</strong> by {r.decided_by_name ?? "a manager"}.
        {r.reason ? ` Reason: “${r.reason}”.` : ""} {r.note}
      </p>
    );
  }
  return (
    <div id={`approval-${r.approval_id}`} className="request-gate project-approval rounded-lg border border-amber-300 bg-amber-50 px-3 py-3 text-sm text-amber-950">
      <div className="gate-heading"><span className="gate-icon"><Icon name="pause" size={13} /></span>Waiting for a manager</div>
      <p>
        <strong>{agentName ?? "The agent"}</strong> asked to use the sensitive tool <code className="font-mono">{r.tool}</code>.{" "}
        <strong>It was not executed.</strong> Sensitive tools always need a human decision.
      </p>
      {args && <p className="mt-1 text-xs">{args}</p>}
      {canManage ? (
        <div className="mt-3 flex flex-wrap items-center gap-2">
          <Button onClick={() => onDecide(r.approval_id, "approve")} disabled={busy}>
            Approve request
          </Button>
          <Button variant="danger" onClick={() => setRejecting((v) => !v)} disabled={busy}>
            Reject
          </Button>
          {rejecting && (
            <>
              <input
                value={reason}
                onChange={(e) => setReason(e.target.value)}
                placeholder="Reason for rejecting (required)"
                maxLength={500}
                aria-label={`Reason for rejecting the ${r.tool} request`}
                className="min-w-0 flex-1 rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-sm"
              />
              <Button variant="danger" onClick={() => onDecide(r.approval_id, "reject", reason.trim())} disabled={busy || reason.trim().length < 3}>
                Confirm rejection
              </Button>
            </>
          )}
        </div>
      ) : (
        <p className="mt-2 text-xs">Only managers can decide.</p>
      )}
      <p className="mt-2 text-xs">This MVP performs no real deployments. Approving only records the decision.</p>
    </div>
  );
}
