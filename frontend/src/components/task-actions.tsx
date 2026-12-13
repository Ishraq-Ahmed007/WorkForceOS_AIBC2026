"use client";

// The buttons that move a task through its workflow:
//   To do -> (Start) -> In progress -> (Submit) -> In review -> (Accept | Send back)
// The backend enforces every rule again; these controls only show what the
// current user is allowed to try.

import { useId, useState } from "react";

import { CheckIcon, ChevronRightIcon, UndoIcon } from "@/components/icons";
import { Button, controlClass, cx } from "@/components/ui";
import type { Me } from "@/lib/types";

export interface ActionableTask {
  id: number;
  title: string;
  status: string;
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

export function TaskActions({ task, me, canWork, busy, handlers, compact }: {
  task: ActionableTask;
  me: Me | null;
  canWork: boolean; // the project is still active
  busy: boolean;
  handlers: TaskActionHandlers;
  /** Smaller controls (the task board). */
  compact?: boolean;
}) {
  const [note, setNote] = useState("");
  if (!me || !canWork || task.assignee_id === null) return null;

  const isManager = me.user.is_owner || me.user.permissions.includes("tasks.review");
  const isAssignee = me.user.employee_id === task.assignee_id;
  const mayWork = isAssignee || isManager;
  const behalf = mayWork && !isAssignee ? ` on behalf of ${task.assignee_name ?? "the assignee"}` : "";
  const size = compact ? "sm" : "md";

  if (task.status === "todo" && mayWork) {
    return (
      <div className="flex flex-wrap items-center gap-2">
        <Button variant="secondary" size={size} icon={<ChevronRightIcon />} onClick={() => handlers.onStart(task.id)} disabled={busy}>
          Start work
        </Button>
        {behalf && <span className="text-xs text-fg-3">Recorded{behalf}.</span>}
      </div>
    );
  }

  if (task.status === "in_progress" && mayWork) {
    return (
      <div className="flex flex-wrap items-center gap-2">
        <input
          value={note}
          onChange={(e) => setNote(e.target.value)}
          placeholder={compact ? "What was done? (optional)" : "What was done? (optional note)"}
          maxLength={5000}
          aria-label={`Completion note for ${task.title}`}
          // basis-48: in a narrow card the button wraps below instead of squeezing the input
          className={cx(controlClass, "min-w-0 flex-1 basis-48", compact && "py-1 text-xs")}
        />
        <Button
          size={size}
          icon={<CheckIcon />}
          onClick={() => {
            handlers.onSubmit(task.id, note.trim());
            setNote("");
          }}
          disabled={busy}
        >
          Submit for review
        </Button>
        {behalf && <span className="w-full text-xs text-fg-3">Recorded{behalf}.</span>}
      </div>
    );
  }

  if (task.status === "review") {
    if (isManager && !isAssignee) return <ReviewForm task={task} busy={busy} onReview={handlers.onReview} compact={compact} />;
    return (
      <p className="text-xs text-fg-3">
        {isManager ? "You can't review your own work. Someone else has to review it." : "Waiting for a review."}
      </p>
    );
  }
  return null;
}

const RATINGS = ["Poor", "Needs work", "Acceptable", "Good", "Excellent"];

/** Five stars as a radio group: arrow keys move between them, the label says what each means. */
function StarRating({ value, onChange, label }: { value: number; onChange: (v: number) => void; label: string }) {
  const name = useId();
  const [hover, setHover] = useState(0);
  const shown = hover || value;
  return (
    <fieldset className="flex flex-wrap items-center gap-x-2 gap-y-1">
      <legend className="sr-only">{label}</legend>
      <div className="flex" onMouseLeave={() => setHover(0)}>
        {[1, 2, 3, 4, 5].map((n) => (
          <label key={n} className="cursor-pointer p-0.5" onMouseEnter={() => setHover(n)}>
            <input type="radio" name={name} value={n} checked={value === n} onChange={() => onChange(n)} className="peer sr-only" />
            <span className="sr-only">{n} · {RATINGS[n - 1]}</span>
            <svg viewBox="0 0 24 24" aria-hidden="true"
              className={cx(
                "h-5 w-5 rounded transition-transform duration-150 peer-focus-visible:outline-2 peer-focus-visible:outline-brand",
                n <= shown ? "scale-110 fill-amber-400 stroke-amber-500" : "fill-transparent stroke-fg-3",
              )}
              strokeWidth={1.5} strokeLinejoin="round">
              <path d="m12 3.5 2.6 5.3 5.9.9-4.3 4.1 1 5.8L12 16.9l-5.2 2.7 1-5.8-4.3-4.1 5.9-.9z" />
            </svg>
          </label>
        ))}
      </div>
      <span className="min-w-20 text-xs font-medium text-fg-2">{shown ? RATINGS[shown - 1] : "Rate it"}</span>
    </fieldset>
  );
}

function ReviewForm({ task, busy, onReview, compact }: {
  task: ActionableTask;
  busy: boolean;
  onReview: (taskId: number, review: ReviewInput) => void;
  compact?: boolean;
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
  const size = compact ? "sm" : "md";

  return (
    <div className={cx("rounded-xl border border-warn-line bg-warn-soft/50", compact ? "p-3" : "p-3.5")}>
      <div className="flex flex-wrap items-center justify-between gap-2">
        <p className="text-sm font-semibold text-fg">Review this work</p>
        <StarRating value={rating} onChange={setRating} label={`Rating for ${task.title}`} />
      </div>
      <input
        value={comment}
        onChange={(e) => setComment(e.target.value)}
        placeholder={compact ? "Comment (to send back)" : "Comment (required to send back)"}
        maxLength={2000}
        aria-label={`Review comment for ${task.title}`}
        className={cx(controlClass, "mt-2.5 w-full", compact && "py-1 text-xs")}
      />
      <textarea
        value={lesson}
        onChange={(e) => setLesson(e.target.value)}
        rows={2}
        maxLength={2000}
        placeholder={compact ? "Lesson learned (optional)" : "Lesson learned (optional, saved when you accept)"}
        aria-label={`Lesson learned from ${task.title}`}
        className={cx(controlClass, "mt-2 w-full", compact && "py-1 text-xs")}
      />
      <p className="mt-1 text-xs text-fg-3">
        Shared with the whole workspace. Don&apos;t include names or personal information; secrets and contact details are
        removed automatically.
      </p>
      <div className="mt-3 flex flex-wrap items-center gap-2">
        <Button size={size} icon={<CheckIcon />} onClick={() => send("accepted")} disabled={busy || rating === 0}>
          Accept work
        </Button>
        <Button size={size} variant="danger" icon={<UndoIcon />} onClick={() => send("rework")}
          disabled={busy || rating === 0 || comment.trim().length < 3}>
          Send back for rework
        </Button>
      </div>
      <p className="mt-2 text-xs text-fg-3">
        The rating and comment are visible only to reviewers and the person who did the work.
      </p>
    </div>
  );
}
