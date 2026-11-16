"use client";

import Link from "next/link";

import { useSession } from "@/components/session-provider";
import { Badge, Card, EmptyState, ErrorState, LoadingState, PageHeader } from "@/components/ui";
import { apiDate } from "@/lib/dates";
import { stageInfo } from "@/lib/stages";
import type { ProjectSummary } from "@/lib/types";
import { useApi } from "@/lib/use-api";

export default function ProjectsPage() {
  const { me } = useSession();
  const { data, error, loading } = useApi<ProjectSummary[]>("/api/projects");
  const isManager = me?.user.role === "manager";

  return (
    <>
      <PageHeader title="Projects" subtitle="Plan work in plain language, review the recommended assignments, then approve.">
        {isManager ? (
          <Link href="/projects/new" className="rounded-lg bg-indigo-600 px-3 py-2 text-sm font-medium text-white hover:bg-indigo-700">
            New project
          </Link>
        ) : me ? (
          <span className="text-xs text-slate-500">Only managers can create projects.</span>
        ) : null}
      </PageHeader>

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
                  <th className="px-5 py-3 font-medium">Stage</th>
                  <th className="px-5 py-3 font-medium">Tasks</th>
                  <th className="px-5 py-3 font-medium">Created</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {data.map((p) => {
                  const stage = stageInfo(p.pipeline_stage);
                  return (
                    <tr key={p.id} className="hover:bg-slate-50">
                      <td className="px-5 py-3">
                        <Link href={`/projects/${p.id}`} className="font-medium text-indigo-700 hover:underline">
                          {p.title}
                        </Link>
                      </td>
                      <td className="px-5 py-3">
                        <Badge tone={stage.tone}>{stage.label}</Badge>
                      </td>
                      <td className="px-5 py-3 text-slate-700">
                        {p.task_count} total · {p.open_task_count} open
                        {p.unassigned_task_count > 0 && (
                          <span className="text-amber-700"> · {p.unassigned_task_count} unassigned</span>
                        )}
                      </td>
                      <td className="px-5 py-3 text-slate-500">
                        <time dateTime={p.created_at}>{apiDate(p.created_at).toLocaleDateString()}</time>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </Card>
      )}
    </>
  );
}
