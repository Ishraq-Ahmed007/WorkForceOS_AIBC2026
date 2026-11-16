"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";

import { useSession } from "@/components/session-provider";
import { Badge, Button, Card, PageHeader } from "@/components/ui";
import { ApiError, apiPost } from "@/lib/api";
import type { ProjectDetail } from "@/lib/types";

const EXAMPLE = "Build a customer feedback portal with login and analytics by Friday.";

export default function NewProjectPage() {
  const router = useRouter();
  const { me, demoUser } = useSession();
  const [goal, setGoal] = useState("");
  const [title, setTitle] = useState("");
  const [deadline, setDeadline] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const isManager = me?.user.role === "manager";
  const tooShort = goal.trim().length < 10;

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    if (busy || tooShort) return; // guards against double submission
    setBusy(true);
    setError(null);
    try {
      const project = await apiPost<ProjectDetail>("/api/projects", demoUser, {
        goal_text: goal.trim(),
        ...(title.trim() ? { title: title.trim() } : {}),
        ...(deadline ? { deadline } : {}),
      });
      // Next.js keeps this page (hidden, with its state) after navigating away.
      // Reset the form now, or coming back would show the old text and a stuck button.
      setGoal("");
      setTitle("");
      setDeadline("");
      setBusy(false);
      router.push(`/projects/${project.id}`);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : String(err));
      setBusy(false);
    }
  }

  return (
    <>
      <Link href="/projects" className="text-sm text-indigo-700 hover:underline">
        ← All projects
      </Link>
      <div className="mt-2">
        <PageHeader
          title="New project"
          subtitle="Describe the goal in plain language. WorkforceOS breaks it into tasks and recommends who should do each one."
        />
      </div>

      {me && !isManager ? (
        <Card>
          <p className="text-sm text-slate-600">Only managers can create projects. Switch to the Manager demo user to try it.</p>
        </Card>
      ) : (
        <Card className="max-w-3xl">
          <form onSubmit={submit} className="space-y-5">
            <div>
              <div className="flex items-center justify-between">
                <label htmlFor="goal" className="text-sm font-medium text-slate-800">
                  Project goal
                </label>
                <button type="button" onClick={() => setGoal(EXAMPLE)} className="text-xs text-indigo-700 hover:underline">
                  Use example
                </button>
              </div>
              <textarea
                id="goal"
                value={goal}
                onChange={(e) => setGoal(e.target.value)}
                rows={4}
                maxLength={2000}
                placeholder={EXAMPLE}
                className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm"
              />
              <p className="mt-1 text-xs text-slate-500">At least 10 characters.</p>
            </div>

            <div className="grid gap-4 sm:grid-cols-2">
              <div>
                <label htmlFor="title" className="text-sm font-medium text-slate-800">
                  Title <span className="font-normal text-slate-500">(optional)</span>
                </label>
                <input
                  id="title"
                  value={title}
                  onChange={(e) => setTitle(e.target.value)}
                  maxLength={200}
                  placeholder="Taken from the goal if left empty"
                  className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm"
                />
              </div>
              <div>
                <label htmlFor="deadline" className="text-sm font-medium text-slate-800">
                  Deadline <span className="font-normal text-slate-500">(optional)</span>
                </label>
                <input
                  id="deadline"
                  type="date"
                  value={deadline}
                  onChange={(e) => setDeadline(e.target.value)}
                  className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm"
                />
              </div>
            </div>

            {me?.demo_ai_mode && (
              <div className="rounded-lg border border-violet-200 bg-violet-50 px-3 py-2 text-xs text-violet-900">
                <Badge tone="violet">Demo AI mode</Badge>{" "}
                Tasks are chosen by keyword/template matching, not by a language model. Recommendations use a fixed scoring
                formula. Nothing is assigned until a manager approves.
              </div>
            )}

            {error && <p className="rounded-lg border border-rose-200 bg-rose-50 px-3 py-2 text-sm text-rose-800">{error}</p>}

            <div className="flex gap-2">
              <Button type="submit" disabled={busy || tooShort}>
                {busy ? "Planning…" : "Plan project"}
              </Button>
              <Link href="/projects" className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm font-medium text-slate-700 hover:bg-slate-50">
                Cancel
              </Link>
            </div>
          </form>
        </Card>
      )}
    </>
  );
}
