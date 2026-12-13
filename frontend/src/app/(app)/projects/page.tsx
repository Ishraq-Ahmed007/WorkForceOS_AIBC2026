"use client";

import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { Suspense, useState } from "react";

import { CalendarIcon, ChevronRightIcon, FolderIcon, PlusIcon } from "@/components/icons";
import { useSession } from "@/components/session-provider";
import { useToast } from "@/components/toaster";
import {
  Badge, Button, Card, EmptyState, ErrorState, Field, LoadingState, Meter, Morph, Notice, Page, PageHeader, Segmented,
  cx, inputClass,
} from "@/components/ui";
import { ApiError, apiPost } from "@/lib/api";
import { daysUntil, dueText, shortDate } from "@/lib/dates";
import { rememberName } from "@/lib/hints";
import type { ProjectDetail, ProjectSummary } from "@/lib/types";
import { useApi } from "@/lib/use-api";

// useSearchParams() (for ?new=1 from the command palette) needs a Suspense boundary.
export default function ProjectsPage() {
  return (
    <Suspense fallback={<Page><LoadingState /></Page>}>
      <ProjectsContent />
    </Suspense>
  );
}

function NewProjectForm({ onCancel }: { onCancel: () => void }) {
  const router = useRouter();
  const toast = useToast();
  const [title, setTitle] = useState("");
  const [description, setDescription] = useState("");
  const [deadline, setDeadline] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function create(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const project = await apiPost<ProjectDetail>("/api/projects", {
        title,
        description,
        ...(deadline ? { deadline } : {}),
      });
      rememberName(`project:${project.id}`, project.title);
      toast({ title: "Project created", description: "Add its tasks to see who fits each one." });
      router.push(`/projects/${project.id}`, { transitionTypes: ["nav-forward"] });
    } catch (err) {
      setError(err instanceof ApiError ? err.message : String(err));
      setBusy(false);
    }
  }

  return (
    <Card title="New project" icon={<FolderIcon />} className="aa-pop mb-6">
      <form onSubmit={create} className="grid gap-4 sm:grid-cols-[2fr_1fr]">
        <Field label="Name">
          <input className={inputClass} value={title} onChange={(e) => setTitle(e.target.value)} required minLength={2}
                 maxLength={200} placeholder="e.g. Eid campaign for Rahman Textiles" autoFocus />
        </Field>
        <Field label="Deadline" optional>
          <input type="date" className={inputClass} value={deadline} onChange={(e) => setDeadline(e.target.value)} />
        </Field>
        <Field label="What is it about?" optional className="sm:col-span-2">
          <textarea className={inputClass} rows={3} maxLength={5000} value={description}
                    onChange={(e) => setDescription(e.target.value)}
                    placeholder="The client, the goal and anything the team should know." />
        </Field>
        {error && <Notice tone="bad" className="sm:col-span-2">{error}</Notice>}
        <div className="flex gap-2 sm:col-span-2">
          <Button type="submit" loading={busy} disabled={title.trim().length < 2}>{busy ? "Creating…" : "Create project"}</Button>
          <Button variant="ghost" onClick={onCancel} disabled={busy}>Cancel</Button>
        </div>
      </form>
    </Card>
  );
}

type Filter = "active" | "completed" | "all";

function ProjectsContent() {
  const { me, can } = useSession();
  const router = useRouter();
  const askedForNew = useSearchParams().get("new") === "1";
  const { data, error, loading } = useApi<ProjectSummary[]>("/api/projects");
  const [creating, setCreating] = useState(false);
  const [filterChoice, setFilter] = useState<Filter | null>(null);
  const isManager = can("projects.manage");
  const showForm = isManager && (creating || askedForNew);

  const closeForm = () => {
    setCreating(false);
    if (askedForNew) router.replace("/projects");
  };

  const counts = {
    active: data?.filter((p) => p.status === "active").length ?? 0,
    completed: data?.filter((p) => p.status === "completed").length ?? 0,
    all: data?.length ?? 0,
  };
  // Start on "Active", unless every project is already done.
  const filter: Filter = filterChoice ?? (counts.active === 0 && counts.all > 0 ? "all" : "active");
  const shown = (data ?? []).filter((p) => filter === "all" || p.status === filter);

  return (
    <Page>
      <PageHeader title="Projects" subtitle="Add the tasks, see who fits each one, and assign the work.">
        {data && data.length > 0 && (
          <Segmented<Filter>
            label="Which projects to show"
            value={filter}
            onChange={setFilter}
            options={[
              { value: "active", label: `Active ${counts.active}` },
              { value: "completed", label: `Done ${counts.completed}` },
              { value: "all", label: "All" },
            ]}
          />
        )}
        {isManager ? (
          !showForm && <Button icon={<PlusIcon />} onClick={() => setCreating(true)}>New project</Button>
        ) : me ? (
          <span className="text-xs text-fg-3">Only members who manage projects can create them.</span>
        ) : null}
      </PageHeader>

      {showForm && <NewProjectForm onCancel={closeForm} />}

      {error ? (
        <ErrorState error={error} />
      ) : loading && !data ? (
        <LoadingState rows={2} />
      ) : !data || data.length === 0 ? (
        <Card>
          <EmptyState
            icon={<FolderIcon />}
            title="No projects yet"
            action={isManager && !showForm ? <Button icon={<PlusIcon />} onClick={() => setCreating(true)}>Create the first project</Button> : undefined}
          >
            A project is one client job. Add its tasks and AgentAxis suggests who should do each one.
          </EmptyState>
        </Card>
      ) : shown.length === 0 ? (
        <Card><EmptyState icon={<FolderIcon />}>No {filter === "active" ? "active" : "completed"} projects.</EmptyState></Card>
      ) : (
        <ul className="aa-stagger grid gap-4 md:grid-cols-2 xl:grid-cols-3">
          {shown.map((p, i) => <ProjectCard key={p.id} project={p} index={i} />)}
        </ul>
      )}
    </Page>
  );
}

function ProjectCard({ project: p, index }: { project: ProjectSummary; index: number }) {
  const done = p.task_count - p.open_task_count;
  const progress = p.task_count ? done / p.task_count : 0;
  const days = p.deadline ? daysUntil(p.deadline) : null;
  const late = p.status === "active" && days !== null && days < 0;
  const soon = p.status === "active" && days !== null && days >= 0 && days <= 3;
  return (
    <li style={{ "--i": index } as React.CSSProperties}>
      <Link
        href={`/projects/${p.id}`}
        transitionTypes={["nav-forward"]}
        onClick={() => rememberName(`project:${p.id}`, p.title)}
        className="group flex h-full flex-col rounded-2xl border border-line bg-surface p-5 shadow-card transition duration-200 hover:-translate-y-0.5 hover:border-brand-line hover:shadow-lift focus-visible:outline-2 focus-visible:outline-brand motion-reduce:hover:translate-y-0"
      >
        <div className="flex items-start justify-between gap-3">
          <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-brand-soft text-brand-ink">
            <FolderIcon />
          </span>
          {p.status === "completed" ? <Badge tone="green" dot>Completed</Badge> : <Badge tone="blue" dot>Active</Badge>}
        </div>
        <Morph name={`project-title-${p.id}`}>
          <h2 className="mt-4 w-fit max-w-full text-base font-semibold tracking-tight text-fg">{p.title}</h2>
        </Morph>
        <p className="mt-1 text-sm text-fg-3">
          {p.task_count === 0 ? "No tasks yet" : `${done} of ${p.task_count} tasks done`}
          {p.unassigned_task_count > 0 && <span className="text-warn-ink"> · {p.unassigned_task_count} unassigned</span>}
        </p>
        <div className="mt-auto pt-5">
          <Meter ratio={progress} tone={p.status === "completed" ? "ok" : "brand"} label={`Progress of ${p.title}`} />
          <div className="mt-3 flex items-center justify-between text-xs">
            {p.deadline ? (
              <span className={cx("inline-flex items-center gap-1.5", late ? "font-medium text-bad-ink" : soon ? "font-medium text-warn-ink" : "text-fg-3")}>
                <CalendarIcon className="h-3.5 w-3.5" />
                <time dateTime={p.deadline}>{shortDate(p.deadline)}</time>
                {p.status === "active" && <span>· {dueText(p.deadline)}</span>}
              </span>
            ) : (
              <span className="text-fg-3">No deadline</span>
            )}
            <ChevronRightIcon className="h-4 w-4 text-fg-3 transition-transform group-hover:translate-x-0.5 group-hover:text-brand-ink" />
          </div>
        </div>
      </Link>
    </li>
  );
}
