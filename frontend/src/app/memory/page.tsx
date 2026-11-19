"use client";

// Organizational memory: lessons from accepted work, searchable by everyone in
// the organization and used by AI agents. Managers can archive a lesson.

import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { Suspense, useEffect, useMemo, useState } from "react";

import { useSession } from "@/components/session-provider";
import { Badge, Button, EmptyState, ErrorState, LoadingState, PageHeader, cx } from "@/components/ui";
import { ApiError, apiPost } from "@/lib/api";
import { apiDate } from "@/lib/dates";
import type { EmployeeSummary, MemorySearchResult, ProjectSummary } from "@/lib/types";
import { useApi } from "@/lib/use-api";

// useSearchParams() needs a Suspense boundary in this Next.js version.
export default function MemoryPage() {
  return (
    <Suspense fallback={<LoadingState />}>
      <MemoryContent />
    </Suspense>
  );
}

interface Filters {
  q: string;
  project: string;
  skill: string;
  from: string;
  to: string;
  archived: boolean;
}

const EMPTY: Filters = { q: "", project: "", skill: "", from: "", to: "", archived: false };

function MemoryContent() {
  const { me, demoUser } = useSession();
  const isManager = me?.user.role === "manager";
  const highlight = Number(useSearchParams().get("lesson")) || null;
  const [draft, setDraft] = useState("");
  const [filters, setFilters] = useState<Filters>(EMPTY);
  const [busy, setBusy] = useState(false);
  const [actionError, setActionError] = useState<string | null>(null);

  const path = useMemo(() => {
    const p = new URLSearchParams();
    if (filters.q) p.set("q", filters.q);
    if (filters.project) p.set("project_id", filters.project);
    if (filters.skill) p.set("skill", filters.skill);
    if (filters.from) p.set("created_from", filters.from);
    if (filters.to) p.set("created_to", filters.to);
    if (filters.archived && isManager) p.set("include_archived", "true");
    const qs = p.toString();
    return me ? `/api/memory${qs ? `?${qs}` : ""}` : null;
  }, [filters, isManager, me]);

  const memory = useApi<MemorySearchResult>(path);
  const projects = useApi<ProjectSummary[]>(me ? "/api/projects" : null);
  const employees = useApi<EmployeeSummary[]>(me ? "/api/employees" : null);
  const skills = useMemo(
    () => [...new Set((employees.data ?? []).flatMap((e) => e.skills.map((s) => s.name)))].sort(),
    [employees.data],
  );

  useEffect(() => {
    if (highlight && memory.data) document.getElementById(`lesson-${highlight}`)?.scrollIntoView({ block: "center" });
  }, [highlight, memory.data]);

  const set = (patch: Partial<Filters>) => setFilters((f) => ({ ...f, ...patch }));
  const active = filters.q || filters.project || filters.skill || filters.from || filters.to || filters.archived;

  async function toggleArchive(id: number, archived: boolean, reason: string) {
    if (busy) return;
    setBusy(true);
    setActionError(null);
    try {
      await apiPost(`/api/memory/${id}/${archived ? "restore" : "archive"}`, demoUser, { reason });
    } catch (err) {
      setActionError(err instanceof ApiError ? err.message : String(err));
    } finally {
      setBusy(false);
      memory.reload();
    }
  }

  const input = "rounded-lg border border-slate-300 bg-white px-2 py-1.5 text-sm";
  return (
    <>
      <PageHeader
        title="Organizational memory"
        subtitle="Lessons saved from accepted work. Everyone in the organization can search them, and AI agents use them in new tasks."
      />

      <form
        onSubmit={(e) => {
          e.preventDefault();
          set({ q: draft.trim() });
        }}
        className="mb-4 space-y-3 rounded-xl border border-slate-200 bg-white p-4 shadow-sm"
        role="search"
      >
        <div className="flex flex-wrap gap-2">
          <input
            type="search"
            value={draft}
            onChange={(e) => setDraft(e.target.value)}
            placeholder="Search lessons, e.g. test plan load scenarios"
            aria-label="Search lessons"
            className={cx(input, "min-w-0 flex-1 basis-64 px-3")}
          />
          <Button type="submit">Search</Button>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <select value={filters.project} onChange={(e) => set({ project: e.target.value })} aria-label="Filter by project" className={input}>
            <option value="">All projects</option>
            {projects.data?.map((p) => (
              <option key={p.id} value={p.id}>{p.title}</option>
            ))}
          </select>
          <select value={filters.skill} onChange={(e) => set({ skill: e.target.value })} aria-label="Filter by skill" className={input}>
            <option value="">All skills</option>
            {skills.map((s) => (
              <option key={s} value={s}>{s}</option>
            ))}
          </select>
          <label className="flex items-center gap-1 text-xs text-slate-600">
            From
            <input type="date" value={filters.from} onChange={(e) => set({ from: e.target.value })} aria-label="Created from" className={input} />
          </label>
          <label className="flex items-center gap-1 text-xs text-slate-600">
            To
            <input type="date" value={filters.to} onChange={(e) => set({ to: e.target.value })} aria-label="Created to" className={input} />
          </label>
          {isManager && (
            <label className="flex items-center gap-1 text-sm text-slate-700">
              <input type="checkbox" checked={filters.archived} onChange={(e) => set({ archived: e.target.checked })} />
              Show archived
            </label>
          )}
          {active && (
            <button
              type="button"
              onClick={() => {
                setDraft("");
                setFilters(EMPTY);
              }}
              className="text-sm text-indigo-700 hover:underline"
            >
              Clear
            </button>
          )}
        </div>
      </form>

      {actionError && (
        <p role="alert" className="mb-4 rounded-lg border border-rose-200 bg-rose-50 px-3 py-2 text-sm text-rose-800">
          {actionError}
        </p>
      )}

      {memory.error ? (
        <ErrorState error={memory.error} />
      ) : !memory.data ? (
        <LoadingState />
      ) : memory.data.results.length === 0 ? (
        <EmptyState>
          {memory.data.message ?? "No lessons yet."} Lessons are saved when a manager accepts finished work.
        </EmptyState>
      ) : (
        <>
          <p className="mb-3 text-sm text-slate-600">
            {memory.data.total} lesson{memory.data.total === 1 ? "" : "s"}
            {memory.data.query_terms.length > 0 && <> for {memory.data.query_terms.map((t) => `“${t}”`).join(", ")}, most relevant first</>}
            .
          </p>
          <div className="space-y-4">
            {memory.data.results.map((l) => (
              <LessonCard
                key={l.id}
                lesson={l}
                highlighted={l.id === highlight}
                canArchive={!!isManager}
                busy={busy}
                onArchive={(reason) => toggleArchive(l.id, l.archived, reason)}
              />
            ))}
          </div>
        </>
      )}
    </>
  );
}

function LessonCard({ lesson: l, highlighted, canArchive, busy, onArchive }: {
  lesson: MemorySearchResult["results"][number];
  highlighted: boolean;
  canArchive: boolean;
  busy: boolean;
  onArchive: (reason: string) => void;
}) {
  const [open, setOpen] = useState(false);
  const [reason, setReason] = useState("");
  return (
    <article
      id={`lesson-${l.id}`}
      className={cx("lesson-card rounded-xl border bg-white p-5 shadow-sm", highlighted ? "border-indigo-400 ring-2 ring-indigo-200" : "border-slate-200", l.archived && "opacity-70")}
    >
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div className="min-w-0">
          <h2 className="font-semibold text-slate-900">{l.title}</h2>
          <p className="mt-0.5 text-xs text-slate-500">
            From{" "}
            {l.project_id ? (
              <Link href={`/projects/${l.project_id}`} className="text-indigo-700 hover:underline">
                {l.task_title ?? "a task"} · {l.project_title}
              </Link>
            ) : (
              l.task_title ?? "a task"
            )}{" "}
            · saved {apiDate(l.created_at).toLocaleDateString()}
          </p>
        </div>
        <div className="flex flex-wrap gap-1">
          {l.archived && <Badge tone="slate">Archived</Badge>}
          {l.skills.map((s) => (
            <Badge key={s} tone="blue">{s}</Badge>
          ))}
        </div>
      </div>

      {l.takeaways.length > 0 && (
        <ul className="mt-3 list-disc space-y-1 pl-5 text-sm text-slate-800">
          {l.takeaways.map((t) => (
            <li key={t}>{t}</li>
          ))}
        </ul>
      )}
      {l.matched_terms.length > 0 && (
        <div className="lesson-matches">
          <span>Matched terms</span>
          {l.matched_terms.map((term) => <mark key={term}>{term}</mark>)}
          <span>Relevance {l.score}</span>
        </div>
      )}

      <details className="mt-3 rounded-lg border border-slate-200">
        <summary className="cursor-pointer px-3 py-2 text-sm text-slate-700">Full lesson</summary>
        <pre className="whitespace-pre-wrap border-t border-slate-200 px-3 py-3 text-xs leading-relaxed text-slate-800">{l.content}</pre>
      </details>

      {canArchive && (
        <div className="mt-3 flex flex-wrap items-center gap-2">
          <Button variant={l.archived ? "secondary" : "danger"} onClick={() => setOpen((v) => !v)} disabled={busy}>
            {l.archived ? "Restore" : "Archive"}
          </Button>
          {open && (
            <>
              <input
                value={reason}
                onChange={(e) => setReason(e.target.value)}
                placeholder="Reason (required)"
                maxLength={500}
                aria-label={`Reason to ${l.archived ? "restore" : "archive"} ${l.title}`}
                className="min-w-0 flex-1 basis-48 rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-sm"
              />
              <Button
                variant={l.archived ? "primary" : "danger"}
                onClick={() => {
                  onArchive(reason.trim());
                  setOpen(false);
                  setReason("");
                }}
                disabled={busy || reason.trim().length < 3}
              >
                Confirm
              </Button>
            </>
          )}
          {!l.archived && <span className="text-xs text-slate-500">Archived lessons are hidden from search and from AI agents.</span>}
        </div>
      )}
    </article>
  );
}
