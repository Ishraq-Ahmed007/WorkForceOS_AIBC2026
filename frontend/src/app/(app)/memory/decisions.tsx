"use client";

// Decisions: ask why a promised date was agreed. Needs the promises permission.

import Link from "next/link";
import { useState } from "react";

import { DecisionStory } from "@/components/decision-story";
import { InboxIcon, SearchIcon } from "@/components/icons";
import { Badge, Button, Card, EmptyState, ErrorState, LoadingState, controlClass, cx } from "@/components/ui";
import type { DecisionList } from "@/lib/types";
import { useApi } from "@/lib/use-api";

export function Decisions() {
  const [draft, setDraft] = useState("");
  const [question, setQuestion] = useState("");
  const { data, error } = useApi<DecisionList>(`/api/memory/decisions${question ? `?q=${encodeURIComponent(question)}` : ""}`);

  return (
    <>
      <form
        role="search"
        className="mb-5 rounded-2xl border border-line bg-surface p-4 shadow-card"
        onSubmit={(e) => { e.preventDefault(); setQuestion(draft.trim()); }}
      >
        <div className="flex flex-wrap gap-2">
          <div className="relative min-w-0 flex-1 basis-64">
            <SearchIcon className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-fg-3" />
            <input type="search" value={draft} onChange={(e) => setDraft(e.target.value)} maxLength={300}
                   placeholder="Ask why, e.g. why is the training on Friday?" aria-label="Ask why a date was agreed"
                   className={cx(controlClass, "h-10 w-full pl-9")} />
          </div>
          <Button type="submit" className="h-10">Ask</Button>
          {question && <Button variant="ghost" className="h-10" onClick={() => { setDraft(""); setQuestion(""); }}>Show all</Button>}
        </div>
        <p className="mt-2 text-xs text-fg-3">Answers come only from saved records, not from AI.</p>
      </form>

      {error ? (
        <ErrorState error={error} />
      ) : !data ? (
        <LoadingState rows={2} />
      ) : data.results.length === 0 ? (
        <Card>
          <EmptyState icon={<InboxIcon />} title={question ? "No matching decisions" : "No decisions yet"}
                      action={!question ? <Link href="/inbox" className="text-sm font-medium text-brand-ink hover:underline">Open the Inbox</Link> : undefined}>
            {data.message} A decision is saved when you confirm or decline a promise in the Inbox.
          </EmptyState>
        </Card>
      ) : (
        <div className="aa-stagger space-y-4">
          {data.results.map((d, i) => (
            <article key={d.commitment_id} style={{ "--i": i } as React.CSSProperties} className="rounded-2xl border border-line bg-surface p-5 shadow-card">
              <div className="mb-3 flex flex-wrap items-start justify-between gap-2">
                <h2 className="font-semibold text-fg">{d.question}</h2>
                <Badge tone={d.status === "confirmed" ? "green" : "slate"} dot>{d.status === "confirmed" ? "Agreed" : "Declined"}</Badge>
              </div>
              <DecisionStory decision={d} />
              {d.project_id !== null && (
                <Link href={`/projects/${d.project_id}`} transitionTypes={["nav-forward"]}
                      className="mt-4 inline-block rounded text-sm font-medium text-brand-ink hover:underline focus-visible:outline-2 focus-visible:outline-brand">
                  Open the project
                </Link>
              )}
            </article>
          ))}
        </div>
      )}
    </>
  );
}
