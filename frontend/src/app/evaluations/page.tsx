"use client";

// Evaluations: one per accepted task, built from recorded evidence by fixed
// rules. Each is a recommendation that a manager accepts, adjusts or dismisses.

import Link from "next/link";
import { useState } from "react";

import { useSession } from "@/components/session-provider";
import { Badge, Button, EmptyState, ErrorState, LoadingState, PageHeader, ScoreBar, cx, pct, type Tone } from "@/components/ui";
import { ApiError, apiPost } from "@/lib/api";
import type { Evaluation } from "@/lib/types";
import { useApi } from "@/lib/use-api";

const REVIEW_STATUS: Record<Evaluation["review_status"], { label: string; tone: Tone }> = {
  pending_review: { label: "Pending manager review", tone: "amber" },
  accepted: { label: "Accepted by manager", tone: "green" },
  adjusted: { label: "Adjusted by manager", tone: "blue" },
  dismissed: { label: "Dismissed by manager", tone: "slate" },
};

const DIMENSION_LABELS: Record<string, string> = {
  quality: "Quality (reviewer rating)",
  timeliness: "Timeliness (against the due date)",
  rework: "Rework (times sent back)",
  reliability: "Reliability (agent runs)",
};

export default function EvaluationsPage() {
  const { me, demoUser } = useSession();
  const [pendingOnly, setPendingOnly] = useState(false);
  const evaluations = useApi<Evaluation[]>(me ? `/api/evaluations${pendingOnly ? "?review_status=pending_review" : ""}` : null);
  const [busy, setBusy] = useState(false);
  const [actionError, setActionError] = useState<string | null>(null);
  const isManager = me?.user.role === "manager";

  async function decide(id: number, body: Record<string, unknown>) {
    if (busy) return;
    setBusy(true);
    setActionError(null);
    try {
      await apiPost(`/api/evaluations/${id}/review`, demoUser, body);
    } catch (err) {
      setActionError(err instanceof ApiError ? err.message : String(err));
    } finally {
      setBusy(false);
      evaluations.reload();
    }
  }

  return (
    <>
      <PageHeader
        title="Evaluations"
        subtitle="One evaluation per accepted task, built from recorded evidence by fixed rules (no AI)."
      >
        <div className="inline-flex overflow-hidden rounded-lg border border-slate-300 text-sm" role="group" aria-label="Which evaluations to show">
          {[
            { value: false, label: "All" },
            { value: true, label: "Pending review" },
          ].map((o) => (
            <button
              key={o.label}
              type="button"
              onClick={() => setPendingOnly(o.value)}
              aria-pressed={pendingOnly === o.value}
              className={cx("px-3 py-1.5 font-medium", pendingOnly === o.value ? "bg-indigo-600 text-white" : "bg-white text-slate-700 hover:bg-slate-50")}
            >
              {o.label}
            </button>
          ))}
        </div>
      </PageHeader>

      <p className="mb-4 rounded-lg border border-amber-200 bg-amber-50 px-3 py-2 text-sm text-amber-950">
        <strong>Recommendations only, not automated employment decisions.</strong> Each evaluation covers one task. It never
        uses output length, speed or personal attributes, and it says “insufficient evidence” instead of guessing.{" "}
        {isManager ? "A manager must review every evaluation." : "You see evaluations of your own work and of AI agents."}
      </p>

      {actionError && (
        <p role="alert" className="mb-4 rounded-lg border border-rose-200 bg-rose-50 px-3 py-2 text-sm text-rose-800">
          {actionError}
        </p>
      )}

      {evaluations.error ? (
        <ErrorState error={evaluations.error} />
      ) : !evaluations.data ? (
        <LoadingState />
      ) : evaluations.data.length === 0 ? (
        <EmptyState>
          {pendingOnly ? "Nothing is waiting for review." : "No evaluations yet. One is created when a task is accepted in review."}
        </EmptyState>
      ) : (
        <div className="space-y-4">
          {evaluations.data.map((e) => (
            <EvaluationCard
              key={e.id}
              evaluation={e}
              canDecide={!!isManager && e.review_status === "pending_review" && !(e.subject_type === "human" && me?.user.employee_id === e.subject_id)}
              ownWork={!!isManager && e.subject_type === "human" && me?.user.employee_id === e.subject_id}
              busy={busy}
              onDecide={(body) => decide(e.id, body)}
            />
          ))}
        </div>
      )}
    </>
  );
}

function EvaluationCard({ evaluation: e, canDecide, ownWork, busy, onDecide }: {
  evaluation: Evaluation;
  canDecide: boolean;
  ownWork: boolean;
  busy: boolean;
  onDecide: (body: Record<string, unknown>) => void;
}) {
  const [mode, setMode] = useState<"adjust" | "dismiss" | null>(null);
  const [note, setNote] = useState("");
  const [percent, setPercent] = useState("");
  const status = REVIEW_STATUS[e.review_status];
  const adjusted = e.review_status === "adjusted" && e.final_overall !== null;
  const percentValue = Number(percent);
  const percentOk = percent.trim() !== "" && Number.isFinite(percentValue) && percentValue >= 0 && percentValue <= 100;

  return (
    <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="min-w-0">
          <h2 className="font-semibold text-slate-900">
            {e.subject_name ?? "Unknown"}
            {e.subject_type === "agent" && <span className="ml-2 align-middle"><Badge tone="violet">AI agent</Badge></span>}
          </h2>
          <p className="mt-0.5 text-sm text-slate-600">
            Task:{" "}
            {e.project_id ? (
              <Link href={`/projects/${e.project_id}`} className="text-indigo-700 hover:underline">{e.task_title}</Link>
            ) : (
              e.task_title
            )}
            {e.context.estimated_hours !== null && (
              <span className="text-slate-500"> · context, not scored: {e.context.estimated_hours} h estimated, {e.context.priority} priority</span>
            )}
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <Badge tone={status.tone}>{status.label}</Badge>
          {e.overall_status === "scored" && e.final_overall !== null ? (
            <span className="flex items-center gap-2 text-sm font-semibold text-slate-900">
              Overall {pct(e.final_overall)}
              <ScoreBar score={e.final_overall} />
            </span>
          ) : (
            <Badge tone="amber">Insufficient evidence: no overall score</Badge>
          )}
        </div>
      </div>

      <p className="mt-3 text-sm text-slate-700">{e.summary}</p>
      {adjusted && e.overall !== null && (
        <p className="mt-1 text-xs text-slate-500">The system calculated {pct(e.overall)}; the manager adjusted it to {pct(e.final_overall!)}.</p>
      )}

      <div className="mt-4 overflow-x-auto">
        <table className="w-full min-w-[560px] text-left text-sm">
          <thead className="border-b border-slate-200 text-xs uppercase tracking-wide text-slate-500">
            <tr>
              <th className="py-2 pr-4 font-medium">Dimension</th>
              <th className="py-2 pr-4 font-medium">Score</th>
              <th className="py-2 pr-4 font-medium">Weight</th>
              <th className="py-2 font-medium">Evidence</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {Object.entries(e.dimensions).map(([name, d]) => (
              <tr key={name}>
                <td className="py-2 pr-4 text-slate-800">{DIMENSION_LABELS[name] ?? name}</td>
                <td className="py-2 pr-4">
                  {d.status === "scored" && d.score !== null ? (
                    <span className="font-semibold tabular-nums">{pct(d.score)}</span>
                  ) : (
                    <Badge tone="amber">Insufficient evidence</Badge>
                  )}
                </td>
                <td className="py-2 pr-4 tabular-nums text-slate-500">{pct(d.weight)}</td>
                <td className="py-2 text-slate-600">{d.evidence.join(" ")}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      <p className="mt-3 text-xs text-slate-500">{e.method_label}. {e.disclaimer}</p>

      {e.review_status !== "pending_review" && (
        <p className="mt-2 text-sm text-slate-700">
          {status.label}{e.reviewed_by_name ? ` (${e.reviewed_by_name})` : ""}.{e.manager_note ? ` Reason: “${e.manager_note}”` : ""}
        </p>
      )}
      {ownWork && e.review_status === "pending_review" && (
        <p className="mt-2 text-xs text-slate-500">This evaluates your own work, so another manager has to review it.</p>
      )}

      {canDecide && (
        <div className="mt-4 space-y-2 border-t border-slate-100 pt-4">
          <div className="flex flex-wrap items-center gap-2">
            <Button onClick={() => onDecide({ decision: "accept" })} disabled={busy}>Accept evaluation</Button>
            {e.overall_status === "scored" && (
              <Button variant="secondary" onClick={() => setMode(mode === "adjust" ? null : "adjust")} disabled={busy}>Adjust score</Button>
            )}
            <Button variant="danger" onClick={() => setMode(mode === "dismiss" ? null : "dismiss")} disabled={busy}>Dismiss</Button>
          </div>
          {mode && (
            <div className="flex flex-wrap items-center gap-2">
              {mode === "adjust" && (
                <input
                  type="number" min={0} max={100} value={percent} onChange={(ev) => setPercent(ev.target.value)}
                  placeholder="Score %" aria-label={`Adjusted score in percent for ${e.task_title}`}
                  className="w-28 rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-sm"
                />
              )}
              <input
                value={note} onChange={(ev) => setNote(ev.target.value)} maxLength={1000}
                placeholder={mode === "adjust" ? "Reason for adjusting (required)" : "Reason for dismissing (required)"}
                aria-label={`Reason for the decision on ${e.task_title}`}
                className="min-w-0 flex-1 basis-56 rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-sm"
              />
              <Button
                variant={mode === "dismiss" ? "danger" : "primary"}
                disabled={busy || note.trim().length < 3 || (mode === "adjust" && !percentOk)}
                onClick={() =>
                  onDecide(mode === "adjust"
                    ? { decision: "adjust", note: note.trim(), adjusted_overall: Math.round(percentValue) / 100 }
                    : { decision: "dismiss", note: note.trim() })
                }
              >
                {mode === "adjust" ? "Save adjustment" : "Confirm dismissal"}
              </Button>
            </div>
          )}
        </div>
      )}
    </section>
  );
}
