"use client";

import { useState } from "react";

import { Icon, type IconName } from "@/components/icon";
import type { ProjectDetail } from "@/lib/types";

const stages: { label: string; icon: IconName }[] = [
  { label: "Plan", icon: "projects" },
  { label: "Assign", icon: "people" },
  { label: "Run work", icon: "activity" },
  { label: "Review", icon: "approval" },
  { label: "Close", icon: "check" },
];

const emptyStageLabels = [
  "The project goal guides the task plan.",
  "A manager approves assignments before work starts.",
  "Team members and agents can work on approved assignments.",
  "A manager reviews submitted work.",
  "The project closes after its tasks are accepted.",
];

export function ProjectWorkflow({ project, hasAssignments, hasAgents, pendingRequests }: {
  project: ProjectDetail;
  hasAssignments: boolean;
  hasAgents: boolean;
  pendingRequests: number;
}) {
  const [selection, setSelection] = useState<number | null>(null);
  const open = project.tasks.filter((task) => task.status === "todo" || task.status === "in_progress");
  const inReview = project.tasks.filter((task) => task.status === "review");
  const finished = project.tasks.filter((task) => task.status === "done");

  let active = 0;
  if (["allocate", "request_approval", "awaiting_approval"].includes(project.pipeline_stage)) active = 1;
  if (project.pipeline_stage === "execute") active = open.length || !inReview.length ? 2 : 3;
  if (["evaluate", "remember"].includes(project.pipeline_stage)) active = 3;
  if (project.pipeline_stage === "done") active = 4;

  const selected = selection ?? active;
  const messages = [
    project.plan_summary ?? emptyStageLabels[0],
    project.unassigned_task_count ? `${project.unassigned_task_count} tasks awaiting assignment.` : "All project tasks have an assignee.",
    open.length ? `${open.length} tasks to do or in progress.` : emptyStageLabels[2],
    inReview.length ? `${inReview.length} tasks awaiting review.` : emptyStageLabels[3],
    `${finished.length} of ${project.tasks.length} tasks accepted.`,
  ];
  const panelLinks = [
    { href: "#project-goal", label: "View goal" },
    { href: hasAssignments ? "#assignment-approval" : "#project-tasks", label: "View assignments" },
    { href: hasAgents ? "#agent-work" : "#project-tasks", label: "View work" },
    { href: "#project-tasks", label: "View tasks" },
    { href: "#project-tasks", label: "View tasks" },
  ];

  return (
    <section className="workflow-panel" aria-labelledby="workflow-title">
      <header>
        <h2 id="workflow-title">Project workflow</h2>
        {pendingRequests > 0 && <span>{pendingRequests} agent {pendingRequests === 1 ? "request" : "requests"} awaiting approval</span>}
      </header>
      <ol className="workflow-stages">
        {stages.map(({ label, icon }, index) => {
          const state = index < active || (index === active && project.pipeline_stage === "done")
            ? "complete" : index === active ? "active" : "upcoming";
          return (
            <li className="workflow-step" key={label} data-state={state}>
              <button
                type="button"
                aria-current={index === active && project.pipeline_stage !== "done" ? "step" : undefined}
                aria-pressed={index === selected}
                aria-controls="workflow-detail"
                onClick={() => setSelection(index)}
              >
                <span className="workflow-node"><Icon name={state === "complete" ? "check" : icon} size={18} /></span>
                <span>{label}</span>
                <span className="sr-only"> · {state}</span>
              </button>
            </li>
          );
        })}
      </ol>
      <div id="workflow-detail" className="workflow-detail" aria-live="polite">
        <p>{messages[selected]}</p>
        <a href={panelLinks[selected].href}>{panelLinks[selected].label} <Icon name="arrow" size={14} /></a>
      </div>
    </section>
  );
}
