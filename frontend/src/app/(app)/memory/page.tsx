"use client";

// Organizational memory: lessons from accepted work, searchable by everyone in
// the workspace. Members with memory.manage can archive a lesson (and undo it).

import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { Suspense, useEffect, useMemo, useState } from "react";

import { ArchiveIcon, ChevronDownIcon, MemoryIcon, SearchIcon, UndoIcon } from "@/components/icons";
import { useSession } from "@/components/session-provider";
import { useToast } from "@/components/toaster";
import { Badge, Button, Card, EmptyState, ErrorState, LoadingState, Page, PageHeader, Segmented, controlClass, cx } from "@/components/ui";
import { ApiError, apiPost } from "@/lib/api";
import { apiDate, timeAgo } from "@/lib/dates";
import type { EmployeeSummary, MemorySearchResult, ProjectSummary } from "@/lib/types";
import { useApi } from "@/lib/use-api";

import { Decisions } from "./decisions";

// useSearchParams() needs a Suspense boundary in this Next.js version.
export default function MemoryPage() {
  return (
    <Suspense fallback={<Page><LoadingState /></Page>}>
      <MemoryTabs />
    </Suspense>
  );
}

/** Lessons for everyone; Decisions ("why this date?") for people who may read client promises. */
function MemoryTabs() {
  const { can } = useSession();
  const params = useSearchParams();
  const [view, setView] = useState<"lessons" | "decisions">(params.get("view") === "decisions" ? "decisions" : "lessons");
  const canDecisions = can("promises.manage");
  const showDecisions = canDecisions && view === "decisions";
  return (
    <Page>
      <PageHeader
        title="Organizational memory"
        subtitle={showDecisions
          ? "Why each date was promised, who agreed it and what happened next."
          : "Lessons saved from accepted work. Everyone in the workspace can search them before starting similar work."}
      >
        {canDecisions && (
          <Segmented label="Show" value={view} onChange={setView}
                     options={[{ value: "lessons", label: "Lessons" }, { value: "decisions", label: "Decisions" }]} />
        )}
      </PageHeader>
      {showDecisions ? <Decisions /> : <MemoryContent />}
    </Page>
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
  const { me, can } = useSession();
  const toast = useToast();
  const isManager = can("memory.manage");
  const highlight = Number(useSearchParams().get("lesson")) || null;
  const [draft, setDraft] = useState("");
  const [filters, setFilters] = useState<Filters>(EMPTY);
  const [busy, setBusy] = useState(false);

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
    if (highlight && memory.data) document.getElementById(`lesson-${highlight}`)?.scrollIntoView({ block: "center", behavior: "smooth" });
  }, [highlight, memory.data]);

  const set = (patch: Partial<Filters>) => setFilters((f) => ({ ...f, ...patch }));
  const active = filters.q || filters.project || filters.skill || filters.from || filters.to || filters.archived;

  async function setArchived(id: number, title: string, archive: boolean, reason: string, undoable = true) {
    if (busy) return;
    setBusy(true);
    try {
      await apiPost(`/api/memory/${id}/${archive ? "archive" : "restore"}`, { reason });
      toast({
        title: archive ? "Lesson archived" : "Lesson restored",
        description: archive ? `“${title}” is hidden from search.` : `“${title}” is searchable again.`,
        tone: archive ? "info" : "ok",
        action: undoable
          ? { label: "Undo", onClick: () => setArchived(id, title, !archive, `Undone right after ${archive ? "archiving" : "restoring"}`, false) }
          : undefined,
      });
    } catch (err) {
      toast({ tone: "bad", title: "That didn't work", description: err instanceof ApiError ? err.message : String(err) });
    } finally {
      setBusy(false);
      memory.reload();
    }
  }

  return (
    <>
      <form
        onSubmit={(e) => {
          e.preventDefault();
          set({ q: draft.trim() });
        }}
        className="mb-5 rounded-2xl border border-line bg-surface p-4 shadow-card"
        role="search"
      >
        <div className="flex flex-wrap gap-2">
          <div className="relative min-w-0 flex-1 basis-64">
            <SearchIcon className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-fg-3" />
            <input
              type="search"
              value={draft}
              onChange={(e) => setDraft(e.target.value)}
              placeholder="Search lessons, e.g. test plan load scenarios"
              aria-label="Search lessons"
              className={cx(controlClass, "h-10 w-full pl-9")}
            />
          </div>
          <Button type="submit" className="h-10">Search</Button>
        </div>
        <div className="mt-3 flex flex-wrap items-center gap-2">
          <select value={filters.project} onChange={(e) => set({ project: e.target.value })} aria-label="Filter by project" className={controlClass}>
            <option value="">All projects</option>
            {projects.data?.map((p) => (
              <option key={p.id} value={p.id}>{p.title}</option>
            ))}
          </select>
          <select value={filters.skill} onChange={(e) => set({ skill: e.target.value })} aria-label="Filter by skill" className={controlClass}>
            <option value="">All skills</option>
            {skills.map((s) => (
              <option key={s} value={s}>{s}</option>
            ))}
          </select>
          <label className="flex items-center gap-1.5 text-xs text-fg-3">
            From
            <input type="date" value={filters.from} onChange={(e) => set({ from: e.target.value })} aria-label="Created from" className={controlClass} />
          </label>
          <label className="flex items-center gap-1.5 text-xs text-fg-3">
            To
            <input type="date" value={filters.to} onChange={(e) => set({ to: e.target.value })} aria-label="Created to" className={controlClass} />
          </label>
          {isManager && (
            <label className="flex items-center gap-2 text-sm text-fg-2">
              <input type="checkbox" className="h-4 w-4 accent-[var(--aa-brand)]" checked={filters.archived}
                onChange={(e) => set({ archived: e.target.checked })} />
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
              className="ml-auto text-sm font-medium text-brand-ink hover:underline"
            >
              Clear filters
            </button>
          )}
        </div>
      </form>

      {memory.error ? (
        <ErrorState error={memory.error} />
      ) : !memory.data ? (
        <LoadingState rows={2} />
      ) : memory.data.results.length === 0 ? (
        <Card>
          <EmptyState icon={<MemoryIcon />} title={active ? "No lessons match" : "No lessons yet"}>
            {memory.data.message ?? ""} Lessons are saved when a reviewer accepts finished work.
          </EmptyState>
        </Card>
      ) : (
        <>
          <p className="mb-3 text-sm text-fg-3">
            {memory.data.total} lesson{memory.data.total === 1 ? "" : "s"}
            {memory.data.query_terms.length > 0 && <> for {memory.data.query_terms.map((t) => `“${t}”`).join(", ")}, most relevant first</>}
            .
          </p>
          <div className="aa-stagger space-y-4">
            {memory.data.results.map((l, i) => (
              <LessonCard
                key={l.id}
                index={i}
                lesson={l}
                highlighted={l.id === highlight}
                canArchive={!!isManager}
                busy={busy}
                onArchive={(reason) => setArchived(l.id, l.title, !l.archived, reason)}
              />
            ))}
          </div>
        </>
      )}
    </>
  );
}

/** The saved lesson text, without its Markdown marks. */
function LessonText({ content }: { content: string }) {
  const lines = content.split("\n").filter((l) => l.trim() && !l.startsWith("# ") && !l.startsWith(">"));
  return (
    <div className="space-y-1.5 border-t border-line px-3.5 py-3 text-sm leading-relaxed text-fg">
      {lines.map((line, i) => {
        if (line.startsWith("## ")) return <p key={i} className="pt-1.5 font-semibold">{line.slice(3)}</p>;
        const fact = line.match(/^- \*\*(.+?)\*\*\s*(.*)$/);
        return fact ? <p key={i}><span className="text-fg-3">{fact[1]}</span> {fact[2]}</p> : <p key={i}>{line}</p>;
      })}
      {content.includes("\n> ") && <p className="pt-1.5 text-xs text-fg-3">Put together automatically from accepted work, not written by AI.</p>}
    </div>
  );
}

function LessonCard({ lesson: l, index, highlighted, canArchive, busy, onArchive }: {
  lesson: MemorySearchResult["results"][number];
  index: number;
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
      style={{ "--i": index } as React.CSSProperties}
      className={cx(
        "rounded-2xl border bg-surface p-5 shadow-card transition-all duration-300",
        highlighted ? "border-brand-line ring-4 ring-brand/15" : "border-line",
        l.archived && "opacity-70",
      )}
    >
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div className="flex min-w-0 gap-3">
          <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-ok-soft text-ok-ink">
            <MemoryIcon className="h-4.5 w-4.5" />
          </span>
          <div className="min-w-0">
            <h2 className="font-semibold text-fg">{l.title}</h2>
            <p className="mt-0.5 text-xs text-fg-3">
              From{" "}
              {l.project_id ? (
                <Link href={`/projects/${l.project_id}`} transitionTypes={["nav-forward"]} className="font-medium text-brand-ink hover:underline">
                  {l.task_title ?? "a task"} · {l.project_title}
                </Link>
              ) : (
                l.task_title ?? "a task"
              )}{" "}
              · saved <time dateTime={l.created_at} title={apiDate(l.created_at).toLocaleString()}>{timeAgo(l.created_at)}</time>
            </p>
          </div>
        </div>
        <div className="flex flex-wrap gap-1">
          {l.archived && <Badge tone="slate">Archived</Badge>}
          {l.skills.map((s) => (
            <Badge key={s} tone="blue">{s}</Badge>
          ))}
        </div>
      </div>

      {l.takeaways.length > 0 && (
        <ul className="mt-4 space-y-1.5 text-sm text-fg">
          {l.takeaways.map((t) => (
            <li key={t} className="flex gap-2.5">
              <span className="mt-2 h-1.5 w-1.5 shrink-0 rounded-full bg-ok" aria-hidden="true" />
              {t}
            </li>
          ))}
        </ul>
      )}
      {l.matched_terms.length > 0 && (
        <p className="mt-3 text-xs text-fg-3">Matched: {l.matched_terms.join(", ")} · relevance {l.score}</p>
      )}

      <details className="group mt-4 rounded-xl border border-line bg-surface-2">
        <summary className="flex cursor-pointer list-none items-center justify-between px-3.5 py-2.5 text-sm font-medium text-fg-2">
          Full lesson
          <ChevronDownIcon className="h-4 w-4 transition-transform group-open:rotate-180" />
        </summary>
        <LessonText content={l.content} />
      </details>

      {canArchive && (
        <div className="mt-4 flex flex-wrap items-center gap-2">
          <Button
            size="sm"
            variant={l.archived ? "secondary" : "ghost"}
            icon={l.archived ? <UndoIcon /> : <ArchiveIcon />}
            onClick={() => setOpen((v) => !v)}
            disabled={busy}
            aria-expanded={open}
          >
            {l.archived ? "Restore" : "Archive"}
          </Button>
          {open && (
            <div className="aa-pop flex min-w-0 flex-1 basis-72 flex-wrap items-center gap-2">
              <input
                value={reason}
                onChange={(e) => setReason(e.target.value)}
                placeholder="Reason (required)"
                maxLength={500}
                autoFocus
                aria-label={`Reason to ${l.archived ? "restore" : "archive"} ${l.title}`}
                className={cx(controlClass, "min-w-0 flex-1 basis-48")}
              />
              <Button
                size="sm"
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
            </div>
          )}
          {!l.archived && !open && <span className="text-xs text-fg-3">Archived lessons are hidden from search.</span>}
        </div>
      )}
    </article>
  );
}
