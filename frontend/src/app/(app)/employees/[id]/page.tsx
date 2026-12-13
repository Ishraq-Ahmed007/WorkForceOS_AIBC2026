"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { Suspense } from "react";

import {
  AvailabilityBadge,
  Badge,
  Card,
  EmptyState,
  ErrorState,
  LoadingState,
  PageHeader,
  SkillLevelDots,
  StatTile,
  WorkloadBar,
  type Tone,
} from "@/components/ui";
import type { EmployeeProfile } from "@/lib/types";
import { useApi } from "@/lib/use-api";

const STATUS_TONE: Record<string, Tone> = { todo: "slate", in_progress: "blue", review: "amber", done: "green" };

// useParams() suspends during prerendering of this dynamic route, so the
// content sits inside a Suspense boundary.
export default function EmployeeProfilePage() {
  return (
    <Suspense fallback={<LoadingState />}>
      <EmployeeProfileContent />
    </Suspense>
  );
}

function EmployeeProfileContent() {
  const { id } = useParams<{ id: string }>();
  const { data: e, error, loading } = useApi<EmployeeProfile>(`/api/employees/${id}`);

  if (error) return <ErrorState error={error} />;
  if (loading || !e) return <LoadingState />;

  return (
    <>
      <Link href="/employees" className="text-sm text-indigo-700 hover:underline">
        ← All employees
      </Link>
      <div className="mt-2">
        <PageHeader title={e.name} subtitle={`${e.title} · ${e.department ?? "No department"}`}>
          <AvailabilityBadge label={e.availability_label} availability={e.availability} />
        </PageHeader>
      </div>

      <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
        <StatTile label="Weekly capacity" value={`${e.weekly_capacity_hours} h`} />
        <StatTile label="Open assigned work" value={`${e.assigned_open_hours} h`} />
        <StatTile label="Workload" value={<WorkloadBar ratio={e.workload_ratio} />} />
        <StatTile label="Open tasks" value={e.tasks.filter((t) => t.status !== "done").length} />
      </div>

      <div className="mt-6 grid gap-6 lg:grid-cols-3">
        <Card title="Skills">
          <ul className="space-y-3">
            {e.skills.map((s) => (
              <li key={s.name} className="flex items-center justify-between gap-3 text-sm">
                <span className="text-slate-800">{s.name}</span>
                <SkillLevelDots level={s.level} />
              </li>
            ))}
          </ul>
        </Card>

        <Card title="Assigned tasks" className="lg:col-span-2">
          {e.tasks.length === 0 ? (
            <EmptyState>No tasks assigned.</EmptyState>
          ) : (
            <ul className="divide-y divide-slate-100">
              {e.tasks.map((t) => (
                <li key={t.id} className="flex flex-wrap items-center justify-between gap-2 py-2 text-sm">
                  <span className="text-slate-800">{t.title}</span>
                  <span className="flex items-center gap-2">
                    <span className="text-xs text-slate-500">{t.estimated_hours} h</span>
                    <Badge tone={t.priority === "high" ? "red" : "slate"}>{t.priority}</Badge>
                    <Badge tone={STATUS_TONE[t.status] ?? "slate"}>{t.status.replace("_", " ")}</Badge>
                  </span>
                </li>
              ))}
            </ul>
          )}
        </Card>

      </div>
    </>
  );
}
