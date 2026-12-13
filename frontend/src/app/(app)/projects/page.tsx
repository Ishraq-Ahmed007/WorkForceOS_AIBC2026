"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";

import { useSession } from "@/components/session-provider";
import { Badge, Button, Card, EmptyState, ErrorState, LoadingState, PageHeader, inputClass } from "@/components/ui";
import { ApiError, apiPost } from "@/lib/api";
import { apiDate } from "@/lib/dates";
import type { ProjectDetail, ProjectSummary } from "@/lib/types";
import { useApi } from "@/lib/use-api";

function NewProjectForm({ onCancel }: { onCancel: () => void }) {
  const router = useRouter();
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
      router.push(`/projects/${project.id}`);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : String(err));
      setBusy(false);
    }
  }

  return (
    <Card title="New project" className="mb-6">
      <form onSubmit={create} className="grid gap-4 sm:grid-cols-[2fr_1fr]">
        <label className="text-sm font-medium text-slate-700">
          Name
          <input className={inputClass} value={title} onChange={(e) => setTitle(e.target.value)} required minLength={2}
                 maxLength={200} placeholder="e.g. Eid campaign for Rahman Textiles" autoFocus />
        </label>
        <label className="text-sm font-medium text-slate-700">
          Deadline <span className="font-normal text-slate-400">(optional)</span>
          <input type="date" className={inputClass} value={deadline} onChange={(e) => setDeadline(e.target.value)} />
        </label>
        <label className="text-sm font-medium text-slate-700 sm:col-span-2">
          What is it about? <span className="font-normal text-slate-400">(optional)</span>
          <textarea className={inputClass} rows={3} maxLength={5000} value={description}
                    onChange={(e) => setDescription(e.target.value)}
                    placeholder="The client, the goal and anything the team should know." />
        </label>
        {error && <p role="alert" className="text-sm text-rose-700 sm:col-span-2">{error}</p>}
        <div className="flex gap-2 sm:col-span-2">
          <Button type="submit" disabled={busy || title.trim().length < 2}>{busy ? "Creating…" : "Create project"}</Button>
          <Button variant="secondary" onClick={onCancel} disabled={busy}>Cancel</Button>
        </div>
      </form>
    </Card>
  );
}

export default function ProjectsPage() {
  const { me, can } = useSession();
  const { data, error, loading } = useApi<ProjectSummary[]>("/api/projects");
  const [creating, setCreating] = useState(false);
  const isManager = can("projects.manage");

  return (
    <>
      <PageHeader title="Projects" subtitle="Add the tasks, see who fits each one, and assign the work.">
        {isManager ? (
          !creating && <Button onClick={() => setCreating(true)}>New project</Button>
        ) : me ? (
          <span className="text-xs text-slate-500">Only members who manage projects can create them.</span>
        ) : null}
      </PageHeader>

      {creating && <NewProjectForm onCancel={() => setCreating(false)} />}

      {error ? (
        <ErrorState error={error} />
      ) : loading && !data ? (
        <LoadingState />
      ) : !data || data.length === 0 ? (
        <Card>
          <EmptyState>No projects yet.</EmptyState>
        </Card>
      ) : (
        <Card>
          <div className="-m-5 overflow-x-auto">
            <table className="w-full min-w-[640px] text-left text-sm">
              <thead className="border-b border-slate-200 bg-slate-50 text-xs uppercase tracking-wide text-slate-500">
                <tr>
                  <th className="px-5 py-3 font-medium">Project</th>
                  <th className="px-5 py-3 font-medium">Status</th>
                  <th className="px-5 py-3 font-medium">Tasks</th>
                  <th className="px-5 py-3 font-medium">Deadline</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {data.map((p) => (
                  <tr key={p.id} className="hover:bg-slate-50">
                    <td className="px-5 py-3">
                      <Link href={`/projects/${p.id}`} className="font-medium text-indigo-700 hover:underline">
                        {p.title}
                      </Link>
                    </td>
                    <td className="px-5 py-3">
                      {p.status === "completed" ? <Badge tone="green">Completed</Badge> : <Badge tone="blue">Active</Badge>}
                    </td>
                    <td className="px-5 py-3 text-slate-700">
                      {p.task_count} total · {p.open_task_count} open
                      {p.unassigned_task_count > 0 && (
                        <span className="text-amber-700"> · {p.unassigned_task_count} unassigned</span>
                      )}
                    </td>
                    <td className="px-5 py-3 text-slate-500">
                      {p.deadline ? (
                        <time dateTime={p.deadline}>{apiDate(p.deadline).toLocaleDateString()}</time>
                      ) : (
                        "—"
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Card>
      )}
    </>
  );
}
