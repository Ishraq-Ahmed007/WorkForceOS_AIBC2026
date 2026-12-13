"use client";

// The buttons that move a task through its workflow:
//   To do -> (Start) -> In progress -> (Submit) -> In review -> (Accept | Send back)
// The backend enforces every rule again; these controls only show what the
// current user is allowed to try.

import { useState } from "react";

import { Button } from "@/components/ui";
import type { Me } from "@/lib/types";

export interface ActionableTask {
  id: number;
  title: string;
  status: string;
  assignee_type: "human" | "agent" | null;
  assignee_id: number | null;
  assignee_name: string | null;
}

export interface ReviewInput {
  rating: number;
  outcome: "accepted" | "rework";
  comment: string;
  lesson: string; // optional "lesson learned" for organizational memory (accepted work only)
}

/** The request body for POST /api/tasks/{id}/review. */
export function reviewBody(review: ReviewInput) {
  return {
    rating: review.rating,
    outcome: review.outcome,
    ...(review.comment ? { comment: review.comment } : {}),
    ...(review.outcome === "accepted" && review.lesson ? { lesson: review.lesson } : {}),
  };
}

export interface TaskActionHandlers {
  onStart: (taskId: number) => void;
  onSubmit: (taskId: number, note: string) => void;
  onReview: (taskId: number, review: ReviewInput) => void;
}

export function TaskActions({ task, me, canWork, busy, handlers }: {
  task: ActionableTask;
  me: Me | null;
  canWork: boolean; // the project's assignments are approved and it is not completed
  busy: boolean;
  handlers: TaskActionHandlers;
}) {
  const [note, setNote] = useState("");
  if (!me || !canWork || !task.assignee_type) return null;

  const isManager = me.user.is_owner || me.user.permissions.includes("tasks.review");
  const isAssignee = task.assignee_type === "human" && me.user.employee_id === task.assignee_id;
  const mayWork = task.assignee_type === "human" && (isAssignee || isManager);
  const behalf = mayWork && !isAssignee ? ` on behalf of ${task.assignee_name ?? "the assignee"}` : "";

  if (task.status === "todo" && mayWork) {
    return (
      <div className="flex flex-wrap items-center gap-2">
        <Button variant="secondary" onClick={() => handlers.onStart(task.id)} disabled={busy}>
          Start work
        </Button>
        {behalf && <span className="text-xs text-slate-500">Recorded{behalf}.</span>}
      </div>
    );
  }

  if (task.status === "in_progress" && mayWork) {
    return (
      <div className="flex flex-wrap items-center gap-2">
        <input
          value={note}
          onChange={(e) => setNote(e.target.value)}
          placeholder="What was done? (optional note)"
          maxLength={5000}
          aria-label={`Completion note for ${task.title}`}
          // basis-48: in a narrow card the button wraps below instead of squeezing the input
          className="min-w-0 flex-1 basis-48 rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-sm"
        />
        <Button
          onClick={() => {
            handlers.onSubmit(task.id, note.trim());
            setNote("");
          }}
          disabled={busy}
        >
          Submit for review
        </Button>
        {behalf && <span className="w-full text-xs text-slate-500">Recorded{behalf}.</span>}
      </div>
    );
  }

  if (task.status === "review") {
    if (isManager && !isAssignee) return <ReviewForm task={task} busy={busy} onReview={handlers.onReview} />;
    return (
      <p className="text-xs text-slate-500">
        {isManager ? "You can't review your own work. Someone else has to review it." : "Waiting for a review."}
      </p>
    );
  }
  return null;
}

function ReviewForm({ task, busy, onReview }: {
  task: ActionableTask;
  busy: boolean;
  onReview: (taskId: number, review: ReviewInput) => void;
}) {
  const [rating, setRating] = useState(0);
  const [comment, setComment] = useState("");
  const [lesson, setLesson] = useState("");
  const send = (outcome: "accepted" | "rework") => {
    onReview(task.id, { rating, outcome, comment: comment.trim(), lesson: lesson.trim() });
    setRating(0);
    setComment("");
    setLesson("");
  };

  return (
    <div className="rounded-lg border border-slate-200 bg-slate-50 p-3">
      <p className="text-sm font-medium text-slate-800">Review this work</p>
      <div className="mt-2 flex flex-wrap items-center gap-2">
        <select
          value={rating}
          onChange={(e) => setRating(Number(e.target.value))}
          aria-label={`Rating for ${task.title}`}
          className="rounded-lg border border-slate-300 bg-white px-2 py-1.5 text-sm"
        >
          <option value={0}>Rating…</option>
          <option value={5}>5 · Excellent</option>
          <option value={4}>4 · Good</option>
          <option value={3}>3 · Acceptable</option>
          <option value={2}>2 · Needs work</option>
          <option value={1}>1 · Poor</option>
        </select>
        <input
          value={comment}
          onChange={(e) => setComment(e.target.value)}
          placeholder="Comment (required to send back)"
          maxLength={2000}
          aria-label={`Review comment for ${task.title}`}
          className="min-w-0 flex-1 basis-48 rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-sm"
        />
      </div>
      <textarea
        value={lesson}
        onChange={(e) => setLesson(e.target.value)}
        rows={2}
        maxLength={2000}
        placeholder="Lesson learned (optional, saved when you accept)"
        aria-label={`Lesson learned from ${task.title}`}
        className="mt-2 w-full rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-sm"
      />
      <p className="text-xs text-slate-500">
        Shared with the whole organization and with AI agents. Don&apos;t include names or personal information; secrets and
        contact details are removed automatically.
      </p>
      <div className="mt-2 flex flex-wrap items-center gap-2">
        <Button onClick={() => send("accepted")} disabled={busy || rating === 0}>
          Accept work
        </Button>
        <Button variant="danger" onClick={() => send("rework")} disabled={busy || rating === 0 || comment.trim().length < 3}>
          Send back for rework
        </Button>
      </div>
      <p className="mt-2 text-xs text-slate-500">
        Reviews are evidence for task-specific evaluations. They are not employment decisions.
      </p>
    </div>
  );
}
