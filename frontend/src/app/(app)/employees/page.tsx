"use client";

import Link from "next/link";
import { useMemo, useState } from "react";

import { SearchIcon, UsersIcon } from "@/components/icons";
import {
  AvailabilityBadge, Badge, Card, EmptyState, ErrorState, LoadingState, Morph, Page, PageHeader, WorkloadBar, controlClass, cx,
  rowClass, tableClass, tbodyClass, tdClass, thClass, theadClass, Avatar,
} from "@/components/ui";
import { rememberName } from "@/lib/hints";
import type { Department, EmployeeSummary } from "@/lib/types";
import { useApi } from "@/lib/use-api";

export default function EmployeesPage() {
  const [departmentId, setDepartmentId] = useState("");
  const [search, setSearch] = useState("");
  const departments = useApi<Department[]>("/api/departments");
  const employees = useApi<EmployeeSummary[]>(`/api/employees${departmentId ? `?department_id=${departmentId}` : ""}`);

  const filtered = useMemo(() => {
    const q = search.trim().toLowerCase();
    if (!employees.data || !q) return employees.data ?? [];
    return employees.data.filter(
      (e) => e.name.toLowerCase().includes(q) || e.title.toLowerCase().includes(q) || e.skills.some((s) => s.name.toLowerCase().includes(q)),
    );
  }, [employees.data, search]);

  return (
    <Page>
      <PageHeader title="People" subtitle="Skills, availability and current workload of everyone in the workspace.">
        <div className="relative">
          <SearchIcon className="pointer-events-none absolute left-2.5 top-1/2 h-4 w-4 -translate-y-1/2 text-fg-3" />
          <input
            type="search"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Search name, title or skill"
            className={cx(controlClass, "w-60 pl-8")}
            aria-label="Search people"
          />
        </div>
        <select
          value={departmentId}
          onChange={(e) => setDepartmentId(e.target.value)}
          className={controlClass}
          aria-label="Filter by department"
        >
          <option value="">All departments</option>
          {departments.data?.map((d) => (
            <option key={d.id} value={d.id}>
              {d.name} ({d.headcount})
            </option>
          ))}
        </select>
      </PageHeader>

      {employees.error ? (
        <ErrorState error={employees.error} />
      ) : employees.loading && !employees.data ? (
        <LoadingState rows={2} />
      ) : (
        <Card flush>
          {filtered.length === 0 ? (
            <EmptyState icon={<UsersIcon />} title="Nobody matches">Try another name, title or skill.</EmptyState>
          ) : (
            <div className="overflow-x-auto">
              <table className={cx(tableClass, "min-w-[760px]")}>
                <thead className={theadClass}>
                  <tr>
                    <th className={thClass}>Person</th>
                    <th className={thClass}>Department</th>
                    <th className={thClass}>Availability</th>
                    <th className={thClass}>Workload</th>
                    <th className={thClass}>Top skills</th>
                  </tr>
                </thead>
                <tbody className={cx(tbodyClass, "aa-stagger")}>
                  {filtered.map((e, i) => (
                    <tr key={e.id} className={rowClass} style={{ "--i": i } as React.CSSProperties}>
                      <td className={tdClass}>
                        <Link
                          href={`/employees/${e.id}`}
                          transitionTypes={["nav-forward"]}
                          onClick={() => rememberName(`person:${e.id}`, e.name)}
                          className="group flex items-center gap-3"
                        >
                          <Avatar name={e.name} size="md" />
                          <span className="min-w-0">
                            <Morph name={`person-name-${e.id}`}>
                              <span className="block w-fit font-medium text-fg group-hover:text-brand-ink group-hover:underline">{e.name}</span>
                            </Morph>
                            <span className="block text-xs text-fg-3">{e.title}</span>
                          </span>
                        </Link>
                      </td>
                      <td className={cx(tdClass, "text-fg-2")}>{e.department ?? "—"}</td>
                      <td className={tdClass}>
                        <AvailabilityBadge label={e.availability_label} availability={e.availability} />
                      </td>
                      <td className={tdClass}>
                        <WorkloadBar ratio={e.workload_ratio} />
                      </td>
                      <td className={tdClass}>
                        <div className="flex flex-wrap gap-1">
                          {e.skills.slice(0, 3).map((s) => (
                            <Badge key={s.name}>
                              {s.name} · {s.level}
                            </Badge>
                          ))}
                        </div>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </Card>
      )}
    </Page>
  );
}
