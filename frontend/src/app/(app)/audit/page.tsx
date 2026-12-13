"use client";

// Audit log (managers only): every recorded action of the organization, newest
// first, in plain language. Read-only: entries are never edited or deleted.

import Link from "next/link";
import { useMemo, useState } from "react";

import { useSession } from "@/components/session-provider";
import { ChevronDownIcon, SearchIcon, ShieldIcon } from "@/components/icons";
import {
  Badge, Button, Card, EmptyState, ErrorState, LoadingState, Page, PageHeader, controlClass, cx, rowClass, tableClass, tbodyClass,
  theadClass, type Tone,
} from "@/components/ui";
import { apiDate, timeAgo } from "@/lib/dates";
import { internalHref } from "@/lib/links";
import type { AuditPage, ProjectSummary } from "@/lib/types";
import { useApi } from "@/lib/use-api";

const PAGE_SIZE = 25;
const AREAS: { value: string; label: string; tone: Tone }[] = [
  { value: "projects", label: "Projects", tone: "blue" },
  { value: "tasks", label: "Tasks", tone: "slate" },
  { value: "memory", label: "Memory", tone: "green" },
  { value: "workspace", label: "Workspace", tone: "violet" },
  { value: "system", label: "System", tone: "slate" },
];
const AREA_INFO = Object.fromEntries(AREAS.map((a) => [a.value, a]));

interface Filters {
  area: string;
  actor: string;
  project: string;
  from: string;
  to: string;
  q: string;
}

const EMPTY: Filters = { area: "", actor: "", project: "", from: "", to: "", q: "" };

export default function AuditPageView() {
  const { me, can } = useSession();
  const isManager = can("audit.view");
  const [filters, setFilters] = useState<Filters>(EMPTY);
  const [draft, setDraft] = useState("");
  const [page, setPage] = useState(0);

  const path = useMemo(() => {
    if (!me || !isManager) return null;
    const p = new URLSearchParams({ limit: String(PAGE_SIZE), offset: String(page * PAGE_SIZE) });
    if (filters.area) p.set("area", filters.area);
    if (filters.actor) p.set("actor_type", filters.actor);
    if (filters.project) p.set("project_id", filters.project);
    if (filters.from) p.set("created_from", filters.from);
    if (filters.to) p.set("created_to", filters.to);
    if (filters.q) p.set("q", filters.q);
    return `/api/audit?${p.toString()}`;
  }, [me, isManager, filters, page]);

  const log = useApi<AuditPage>(path);
  const projects = useApi<ProjectSummary[]>(isManager ? "/api/projects" : null);
  const set = (patch: Partial<Filters>) => {
    setFilters((f) => ({ ...f, ...patch }));
    setPage(0);
  };

  if (me && !isManager) {
    return (
      <Page>
        <PageHeader title="Audit log" />
        <Card>
          <EmptyState icon={<ShieldIcon />} title="Managers only">
            The audit log is available to managers only, because it contains private review details.
          </EmptyState>
        </Card>
      </Page>
    );
  }

  const input = controlClass;
  const total = log.data?.total ?? 0;
  const pages = Math.max(1, Math.ceil(total / PAGE_SIZE));
  const active = Object.values(filters).some(Boolean);

  return (
    <Page>
      <PageHeader
        title="Audit log"
        subtitle="Every recorded action in your organization, newest first. Read-only: entries can't be edited or deleted."
      />

      <form
        onSubmit={(e) => {
          e.preventDefault();
          set({ q: draft.trim() });
        }}
        className="mb-5 space-y-3 rounded-2xl border border-line bg-surface p-4 shadow-card"
        role="search"
      >
        <div className="flex flex-wrap gap-2">
          <div className="relative min-w-0 flex-1 basis-64">
            <SearchIcon className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-fg-3" />
            <input
              type="search"
              value={draft}
              onChange={(e) => setDraft(e.target.value)}
              placeholder="Search, e.g. sent back, assigned, invite"
              aria-label="Search the audit log"
              maxLength={200}
              className={cx(input, "h-10 w-full pl-9")}
            />
          </div>
          <Button type="submit" className="h-10">Search</Button>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <select value={filters.area} onChange={(e) => set({ area: e.target.value })} aria-label="Filter by area" className={input}>
            <option value="">All areas</option>
            {AREAS.map((a) => (
              <option key={a.value} value={a.value}>{a.label}</option>
            ))}
          </select>
          <select value={filters.actor} onChange={(e) => set({ actor: e.target.value })} aria-label="Filter by who acted" className={input}>
            <option value="">Anyone</option>
            <option value="user">People</option>
            <option value="system">System</option>
          </select>
          <select value={filters.project} onChange={(e) => set({ project: e.target.value })} aria-label="Filter by project" className={input}>
            <option value="">All projects</option>
            {projects.data?.map((p) => (
              <option key={p.id} value={p.id}>{p.title}</option>
            ))}
          </select>
          <label className="flex items-center gap-1.5 text-xs text-fg-3">
            From
            <input type="date" value={filters.from} onChange={(e) => set({ from: e.target.value })} aria-label="From date" className={input} />
          </label>
          <label className="flex items-center gap-1.5 text-xs text-fg-3">
            To
            <input type="date" value={filters.to} onChange={(e) => set({ to: e.target.value })} aria-label="To date" className={input} />
          </label>
          {active && (
            <button
              type="button"
              onClick={() => {
                setDraft("");
                set(EMPTY);
              }}
              className="ml-auto text-sm font-medium text-brand-ink hover:underline"
            >
              Clear filters
            </button>
          )}
        </div>
      </form>

      {log.error ? (
        <ErrorState error={log.error} />
      ) : !log.data ? (
        <LoadingState rows={2} />
      ) : log.data.entries.length === 0 ? (
        <Card><EmptyState icon={<ShieldIcon />}>No audit entries match these filters.</EmptyState></Card>
      ) : (
        <Card flush>
          <div className="overflow-x-auto">
            <table className={cx(tableClass, "min-w-[720px]")}>
              <thead className={theadClass}>
                <tr>
                  <th className="px-4 py-2.5 font-medium">When</th>
                  <th className="px-4 py-2.5 font-medium">Area</th>
                  <th className="px-4 py-2.5 font-medium">Who</th>
                  <th className="px-4 py-2.5 font-medium">What happened</th>
                </tr>
              </thead>
              <tbody className={tbodyClass}>
                {log.data.entries.map((e) => {
                  const area = AREA_INFO[e.area];
                  return (
                    <tr key={e.id} className={cx(rowClass, "align-top")}>
                      <td className="whitespace-nowrap px-4 py-3 text-xs tabular-nums text-fg-3">
                        <time dateTime={e.created_at} title={apiDate(e.created_at).toLocaleString()}>{timeAgo(e.created_at)}</time>
                      </td>
                      <td className="px-4 py-3">
                        <Badge tone={area?.tone ?? "slate"}>{area?.label ?? e.area}</Badge>
                      </td>
                      <td className="px-4 py-3 text-fg-2">
                        {e.actor_name}
                      </td>
                      <td className="px-4 py-3">
                        {internalHref(e.link) ? (
                          <Link href={internalHref(e.link)!} className="text-fg hover:text-brand-ink hover:underline">{e.description}</Link>
                        ) : (
                          <span className="text-fg">{e.description}</span>
                        )}
                        <details className="group mt-1">
                          <summary className="inline-flex cursor-pointer list-none items-center gap-1 text-xs text-fg-3 hover:text-fg-2">
                            <code className="font-mono">{e.action}</code> · details
                            <ChevronDownIcon className="h-3 w-3 transition-transform group-open:rotate-180" />
                          </summary>
                          <pre className="mt-1.5 max-h-48 overflow-auto whitespace-pre-wrap rounded-lg border border-line bg-surface-2 p-2.5 font-mono text-[11px] text-fg-2">
                            {JSON.stringify({ entry: e.id, entity: `${e.entity_type} #${e.entity_id ?? "-"}`, ...e.details }, null, 2)}
                          </pre>
                        </details>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </Card>
      )}

      {log.data && total > 0 && (
        <div className="mt-4 flex flex-wrap items-center justify-between gap-2 text-sm text-fg-3">
          <span>
            {log.data.offset + 1}–{log.data.offset + log.data.entries.length} of {total} {total === 1 ? "entry" : "entries"}
          </span>
          <div className="flex gap-2">
            <Button variant="secondary" size="sm" onClick={() => setPage((p) => Math.max(0, p - 1))} disabled={page === 0 || log.loading}>
              Newer
            </Button>
            <span className="self-center tabular-nums">Page {page + 1} of {pages}</span>
            <Button variant="secondary" size="sm" onClick={() => setPage((p) => p + 1)} disabled={page + 1 >= pages || log.loading}>
              Older
            </Button>
          </div>
        </div>
      )}
    </Page>
  );
}
