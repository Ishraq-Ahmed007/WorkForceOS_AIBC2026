"use client";

// "Why this date?": a short answer and the saved events behind it. Used on the Memory page and
// beside a task. Everything shown comes from saved records; none of it is written by AI.

import Link from "next/link";

import { cx } from "@/components/ui";
import { apiDate } from "@/lib/dates";
import type { Decision, DecisionEvent } from "@/lib/types";

const DOT: Record<DecisionEvent["kind"], string> = {
  asked: "bg-info", checked: "bg-warn", agreed: "bg-ok", declined: "bg-bad", change_asked: "bg-info", changed: "bg-ok",
  change_rejected: "bg-fg-3", assigned: "bg-brand", started: "bg-fg-3",
  submitted: "bg-fg-3", sent_back: "bg-warn", accepted: "bg-ok", lesson: "bg-brand",
};

const LINK_TEXT: Partial<Record<DecisionEvent["kind"], string>> = { asked: "Open the Inbox", change_asked: "Open the Inbox", lesson: "Read the lesson" };

function when(value: string) {
  return apiDate(value).toLocaleString(undefined, { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" });
}

export function DecisionStory({ decision: d }: { decision: Decision }) {
  return (
    <div>
      <p className="text-sm leading-relaxed text-fg">{d.answer.join(" ")}</p>
      <ol className="mt-4" aria-label="What happened, oldest first">
        {d.events.map((e, i) => (
          <li key={i} className="relative flex gap-3 pb-4 last:pb-0">
            {i < d.events.length - 1 && <span className="absolute left-[5px] top-4 h-full w-px bg-line-strong" aria-hidden="true" />}
            <span className={cx("relative mt-1.5 h-[11px] w-[11px] shrink-0 rounded-full ring-4 ring-surface", DOT[e.kind])} aria-hidden="true" />
            <div className="min-w-0 flex-1 text-sm">
              <p className="flex flex-wrap items-baseline justify-between gap-x-3">
                <span className="text-fg">{e.text}</span>
                <time dateTime={e.at} className="text-xs text-fg-3">{when(e.at)}</time>
              </p>
              {e.quote && <p className="mt-0.5 text-fg-2">“{e.quote}”</p>}
              {e.link && (
                <Link href={e.link} className="rounded text-xs font-medium text-brand-ink hover:underline focus-visible:outline-2 focus-visible:outline-brand">
                  {LINK_TEXT[e.kind] ?? "Open"}
                </Link>
              )}
            </div>
          </li>
        ))}
      </ol>
    </div>
  );
}
