"use client";

import Link from "next/link";
import { useMemo, useState } from "react";

import { AvailabilityBadge, Badge, Card, EmptyState, ErrorState, LoadingState, PageHeader, WorkloadBar } from "@/components/ui";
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
    <>
      <PageHeader title="Employees" subtitle="Skills, availability and current workload of your people.">
        <div className="flex flex-wrap gap-2">
          <input
            type="search"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Search name, title or skill"
            className="w-56 rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-sm"
            aria-label="Search employees"
          />
          <select
            value={departmentId}
            onChange={(e) => setDepartmentId(e.target.value)}
            className="rounded-lg border border-slate-300 bg-white px-2 py-1.5 text-sm"
            aria-label="Filter by department"
          >
            <option value="">All departments</option>
            {departments.data?.map((d) => (
              <option key={d.id} value={d.id}>
                {d.name} ({d.headcount})
              </option>
            ))}
          </select>
        </div>
      </PageHeader>

      {employees.error ? (
        <ErrorState error={employees.error} />
      ) : employees.loading && !employees.data ? (
        <LoadingState />
      ) : (
        <Card>
          {filtered.length === 0 ? (
            <EmptyState>No employees match.</EmptyState>
          ) : (
            <div className="-m-5 overflow-x-auto">
              <table className="w-full min-w-[720px] text-left text-sm">
                <thead className="border-b border-slate-200 bg-slate-50 text-xs uppercase tracking-wide text-slate-500">
                  <tr>
                    <th className="px-5 py-3 font-medium">Employee</th>
                    <th className="px-5 py-3 font-medium">Department</th>
                    <th className="px-5 py-3 font-medium">Availability</th>
                    <th className="px-5 py-3 font-medium">Workload</th>
                    <th className="px-5 py-3 font-medium">Top skills</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {filtered.map((e) => (
                    <tr key={e.id} className="hover:bg-slate-50">
                      <td className="px-5 py-3">
                        <Link href={`/employees/${e.id}`} className="font-medium text-indigo-700 hover:underline">
                          {e.name}
                        </Link>
                        <p className="text-xs text-slate-500">{e.title}</p>
                      </td>
                      <td className="px-5 py-3 text-slate-700">{e.department}</td>
                      <td className="px-5 py-3">
                        <AvailabilityBadge label={e.availability_label} availability={e.availability} />
                      </td>
                      <td className="px-5 py-3">
                        <WorkloadBar ratio={e.workload_ratio} />
                      </td>
                      <td className="px-5 py-3">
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
    </>
  );
}
