"use client";

import { useParams } from "next/navigation";
import { Suspense, useState } from "react";

import { BoardIcon, ClockIcon, GaugeIcon, TargetIcon } from "@/components/icons";
import { useSession } from "@/components/session-provider";
import {
  AvailabilityBadge,
  Avatar,
  Badge,
  Button,
  Card,
  EmptyState,
  ErrorState,
  LoadingState,
  Morph,
  Page,
  PageHeader,
  SkillLevelDots,
  StatTile,
  WorkloadBar,
  type Tone,
} from "@/components/ui";
import { knownName } from "@/lib/hints";
import type { EmployeeProfile, Organization } from "@/lib/types";
import { useApi } from "@/lib/use-api";

import { EditProfile } from "./edit-profile";

const STATUS: Record<string, { label: string; tone: Tone }> = {
  todo: { label: "To do", tone: "slate" },
  in_progress: { label: "In progress", tone: "blue" },
  review: { label: "In review", tone: "amber" },
  done: { label: "Done", tone: "green" },
};

const BACK = { href: "/employees", label: "All people" };

// useParams() suspends during prerendering of this dynamic route, so the
// content sits inside a Suspense boundary.
export default function EmployeeProfilePage() {
  return (
    <Suspense fallback={<Page><LoadingState /></Page>}>
      <EmployeeProfileContent />
    </Suspense>
  );
}

function ProfileTitle({ id, name }: { id: string; name: string }) {
  return (
    <span className="flex items-center gap-4">
      <Avatar name={name} size="xl" />
      <Morph name={`person-name-${id}`}><span className="block w-fit">{name}</span></Morph>
    </span>
  );
}

function EmployeeProfileContent() {
  const { id } = useParams<{ id: string }>();
  const { can } = useSession();
  const canEdit = can("members.manage");
  const { data: e, error, reload } = useApi<EmployeeProfile>(`/api/employees/${id}`);
  const org = useApi<Organization>(canEdit ? "/api/organization" : null);
  const [editing, setEditing] = useState(false);

  if (error) return <Page><PageHeader title="Person" back={BACK} /><ErrorState error={error} /></Page>;
  if (!e) {
    const hinted = knownName(`person:${id}`);
    return (
      <Page>
        <PageHeader title={hinted ? <ProfileTitle id={id} name={hinted} /> : "Loading…"} back={BACK} />
        <LoadingState rows={1} />
      </Page>
    );
  }

  const open = e.tasks.filter((t) => t.status !== "done");
  return (
    <Page>
      <PageHeader title={<ProfileTitle id={id} name={e.name} />} back={BACK}
        subtitle={`${e.title} · ${e.department ?? "No department"}`}>
        <AvailabilityBadge label={e.availability_label} availability={e.availability} />
        {canEdit && !editing && <Button variant="secondary" onClick={() => setEditing(true)}>Edit profile</Button>}
      </PageHeader>

      {editing && (
        <EditProfile person={e} known={org.data?.skills ?? []} onCancel={() => setEditing(false)}
                     onSaved={() => { setEditing(false); reload(); org.reload(); }} />
      )}

      <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
        <StatTile index={0} label="Weekly capacity" value={e.weekly_capacity_hours} format="hours" icon={<ClockIcon />} />
        <StatTile index={1} label="Open assigned work" value={e.assigned_open_hours} format="hours" icon={<BoardIcon />} tone="info" />
        <StatTile index={2} label="Workload" value={<WorkloadBar ratio={e.workload_ratio} />} icon={<GaugeIcon />}
          tone={e.workload_ratio >= 0.8 ? "bad" : e.workload_ratio >= 0.5 ? "warn" : "ok"} />
        <StatTile index={3} label="Open tasks" value={open.length} icon={<TargetIcon />} tone="info" />
      </div>

      <div className="mt-6 grid gap-6 lg:grid-cols-3">
        <Card title="Skills" description="Level 1 (learning) to 5 (expert)">
          {e.skills.length === 0 ? (
            <EmptyState>{canEdit ? "No skills yet. Use Edit profile to add some, so this person can be suggested for work." : "No skills recorded."}</EmptyState>
          ) : (
            <ul className="aa-stagger space-y-3">
              {e.skills.map((s, i) => (
                <li key={s.name} style={{ "--i": i } as React.CSSProperties} className="flex items-center justify-between gap-3 text-sm">
                  <span className="text-fg">{s.name}</span>
                  <SkillLevelDots level={s.level} />
                </li>
              ))}
            </ul>
          )}
        </Card>

        <Card title="Assigned tasks" className="lg:col-span-2">
          {e.tasks.length === 0 ? (
            <EmptyState icon={<BoardIcon />}>No tasks assigned.</EmptyState>
          ) : (
            <ul className="aa-stagger divide-y divide-line">
              {e.tasks.map((t, i) => {
                const status = STATUS[t.status] ?? { label: t.status, tone: "slate" as Tone };
                return (
                  <li key={t.id} style={{ "--i": i } as React.CSSProperties} className="flex flex-wrap items-center justify-between gap-2 py-2.5 text-sm">
                    <span className="text-fg">{t.title}</span>
                    <span className="flex items-center gap-2">
                      <span className="text-xs tabular-nums text-fg-3">{t.estimated_hours} h</span>
                      {t.priority === "high" && <Badge tone="red">high</Badge>}
                      <Badge tone={status.tone} dot>{status.label}</Badge>
                    </span>
                  </li>
                );
              })}
            </ul>
          )}
        </Card>
      </div>
    </Page>
  );
}
