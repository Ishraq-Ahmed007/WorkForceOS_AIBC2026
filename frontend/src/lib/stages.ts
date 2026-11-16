import type { Tone } from "@/components/ui";

// Human-readable names for Project.pipeline_stage (see backend/app/ai/pipeline.py).
const STAGES: Record<string, { label: string; tone: Tone }> = {
  plan: { label: "Planning", tone: "slate" },
  allocate: { label: "Needs recommendations", tone: "amber" },
  request_approval: { label: "Recommendations ready", tone: "amber" },
  awaiting_approval: { label: "Awaiting manager approval", tone: "amber" },
  execute: { label: "In progress", tone: "blue" },
  evaluate: { label: "Being evaluated", tone: "violet" },
  remember: { label: "Saving lessons", tone: "violet" },
  done: { label: "Done", tone: "green" },
};

export function stageInfo(stage: string): { label: string; tone: Tone } {
  return STAGES[stage] ?? { label: stage, tone: "slate" };
}
