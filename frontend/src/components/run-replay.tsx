"use client";

import { useEffect, useState } from "react";

import { Icon, type IconName } from "@/components/icon";
import { useMotionMode } from "@/lib/motion";
import type { AgentRun, RunStep } from "@/lib/types";

const tools: Record<string, { label: string; icon: IconName }> = {
  read_task_context: { label: "Read task", icon: "tasks" },
  search_memory: { label: "Find lessons", icon: "memory" },
  generate_work_product: { label: "Draft work", icon: "file" },
  save_task_artifact: { label: "Save draft", icon: "save" },
  request_deployment: { label: "Request deploy", icon: "approval" },
  update_task_status: { label: "Update task", icon: "tasks" },
};

const results: Record<RunStep["status"], string> = {
  ok: "Completed", approval_required: "Human approval required", approved: "Approval recorded",
  rejected: "Rejection recorded", denied: "Permission denied", error: "Step failed",
};

function stepInfo(step: RunStep) {
  if (step.type === "human") return { label: "Manager decision", icon: "people" as const };
  return tools[step.tool] ?? { label: step.tool.replaceAll("_", " "), icon: "activity" as const };
}

export function RunReplay({ run }: { run: AgentRun }) {
  const mode = useMotionMode();
  const [playback, setPlayback] = useState<{ index: number; playing: boolean } | null>(null);
  const steps = run.steps;
  const gate = steps.findIndex((step) => step.status === "approval_required" &&
    run.sensitive_requests.some((request) => request.status === "pending" && request.tool === step.tool));
  const end = gate >= 0 ? gate : steps.length - 1;
  const index = Math.min(playback?.index ?? end, steps.length - 1);
  const playing = !!playback?.playing && mode === "full" && index < end;

  useEffect(() => {
    if (!playing) return;
    const next = index + 1;
    const timer = window.setTimeout(() => setPlayback({ index: next, playing: next < end }), 1400);
    return () => window.clearTimeout(timer);
  }, [playing, index, end]);

  if (!steps.length) return null;
  const current = steps[index];
  const pausedMotion = mode !== "full";
  const controlLabel = pausedMotion ? "Next step" : playing ? "Pause replay" : "Replay steps";

  function control() {
    if (pausedMotion) setPlayback({ index: (index + 1) % steps.length, playing: false });
    else if (playing) setPlayback({ index, playing: false });
    else setPlayback({ index: 0, playing: end > 0 });
  }

  return (
    <section className="run-replay" aria-label={`Recorded steps for run ${run.id}`}>
      <header className="replay-heading">
        <span><Icon name="activity" size={16} /> Recorded steps</span>
        {steps.length > 1 && (
          <button type="button" className="replay-control" onClick={control}>
            <Icon name={pausedMotion ? "next" : playing ? "pause" : "play"} size={13} />{controlLabel}
          </button>
        )}
      </header>
      <ol className="replay-rail" aria-label="Inspect a recorded step">
        {steps.map((step, i) => {
          const info = stepInfo(step);
          return (
            <li key={step.seq} data-past={i < index}>
              <button type="button" aria-pressed={index === i} aria-label={`Step ${i + 1}, ${info.label}, ${results[step.status]}`}
                className="replay-step" data-result={step.status} onClick={() => setPlayback({ index: i, playing: false })}>
                <span className="replay-node"><Icon name={info.icon} size={16} /></span>
                <span>{info.label}</span>
              </button>
            </li>
          );
        })}
      </ol>
      <div className="replay-readout" key={current.seq} data-result={current.status}>
        <span className="replay-position">{index + 1} / {steps.length}</span>
        <div><strong>{results[current.status]}{current.undone ? " · rolled back" : ""}</strong>
          <code>{current.tool}</code>
          {current.detail && <p>{current.detail}</p>}
        </div>
      </div>
    </section>
  );
}
