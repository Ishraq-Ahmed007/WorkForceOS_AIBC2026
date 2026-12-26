"use client";

// Edit what work matching knows about a person. Needs the "manage members" permission.

import { useState } from "react";

import { PlusIcon } from "@/components/icons";
import { useToast } from "@/components/toaster";
import { Button, Card, Field, Notice, controlClass, cx, inputClass } from "@/components/ui";
import { ApiError, apiPatch } from "@/lib/api";
import type { EmployeeProfile } from "@/lib/types";

const LEVELS = ["Learning", "Basic", "Good", "Strong", "Expert"];
// Names the Inbox recognises in client messages, offered to workspaces that start with no skills
const COMMON = ["Video Editing", "Motion Graphics", "Graphic Design", "Script Writing", "Training", "Web Development", "Testing/QA"];

interface Row { key: number; name: string; level: number }

export function EditProfile({ person, known, onSaved, onCancel }: {
  person: EmployeeProfile;
  known: string[];
  onSaved: () => void;
  onCancel: () => void;
}) {
  const toast = useToast();
  const [title, setTitle] = useState(person.title);
  const [hours, setHours] = useState(String(person.weekly_capacity_hours));
  const [available, setAvailable] = useState(String(Math.round(person.availability * 100)));
  const [rows, setRows] = useState<Row[]>(person.skills.map((s, i) => ({ key: i, name: s.name, level: s.level })));
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const change = (key: number, patch: Partial<Row>) => setRows((r) => r.map((x) => (x.key === key ? { ...x, ...patch } : x)));
  const add = (name = "") => setRows((r) => [...r, { key: Math.max(-1, ...r.map((x) => x.key)) + 1, name, level: 3 }]);
  const has = (name: string) => rows.some((r) => r.name.trim().toLowerCase() === name.toLowerCase());
  const options = [...new Set([...known, ...COMMON])].sort();

  async function save(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await apiPatch(`/api/employees/${person.id}`, {
        title: title.trim(), weekly_capacity_hours: Number(hours), availability: Number(available) / 100,
        skills: rows.filter((r) => r.name.trim()).map((r) => ({ name: r.name.trim(), level: r.level })),
      });
      toast({ title: "Profile saved", description: "Use Refresh suggestions on a project to match its open tasks again." });
      onSaved();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : String(err));
      setBusy(false);
    }
  }

  return (
    <Card title={`Edit ${person.name}'s work profile`} className="aa-pop mb-6">
      <form onSubmit={save} className="grid gap-4 sm:grid-cols-4">
        <Field label="Job title" className="sm:col-span-2">
          <input className={inputClass} value={title} onChange={(e) => setTitle(e.target.value)} required minLength={2} maxLength={100} />
        </Field>
        <Field label="Hours a week">
          <input type="number" className={inputClass} value={hours} onChange={(e) => setHours(e.target.value)} required min={1} max={80} step={1} />
        </Field>
        <Field label="Available (%)" hint="0 means away">
          <input type="number" className={inputClass} value={available} onChange={(e) => setAvailable(e.target.value)} required min={0} max={100} step={1} />
        </Field>

        <fieldset className="sm:col-span-4">
          <legend className="text-sm font-medium text-fg-2">Skills</legend>
          <datalist id="skill-names">{options.map((o) => <option key={o} value={o} />)}</datalist>
          <ul className="mt-2 space-y-2">
            {rows.map((r, i) => (
              <li key={r.key} className="flex flex-wrap items-center gap-2">
                <input list="skill-names" value={r.name} onChange={(e) => change(r.key, { name: e.target.value })} maxLength={60}
                       placeholder="e.g. Video Editing" aria-label={`Skill ${i + 1}`} className={cx(controlClass, "min-w-0 flex-1 basis-44")} />
                <select value={r.level} onChange={(e) => change(r.key, { level: Number(e.target.value) })}
                        aria-label={`Level of ${r.name || `skill ${i + 1}`}`} className={controlClass}>
                  {LEVELS.map((label, n) => <option key={label} value={n + 1}>{n + 1} · {label}</option>)}
                </select>
                <Button size="sm" variant="ghost" onClick={() => setRows((x) => x.filter((y) => y.key !== r.key))}
                        aria-label={`Remove ${r.name || `skill ${i + 1}`}`}>Remove</Button>
              </li>
            ))}
          </ul>
          <div className="mt-3 flex flex-wrap items-center gap-1.5">
            <Button size="sm" variant="secondary" icon={<PlusIcon />} onClick={() => add()} disabled={rows.length >= 30}>Add a skill</Button>
            {options.filter((o) => !has(o)).slice(0, 6).map((o) => (
              <button key={o} type="button" onClick={() => add(o)}
                      className="rounded-full bg-surface px-3 py-1 text-xs font-medium text-fg-2 ring-1 ring-inset ring-line-strong hover:bg-surface-2 hover:text-fg focus-visible:outline-2 focus-visible:outline-brand">
                + {o}
              </button>
            ))}
          </div>
        </fieldset>
        {error && <Notice tone="bad" className="sm:col-span-4">{error}</Notice>}
        <div className="flex gap-2 sm:col-span-4">
          <Button type="submit" loading={busy}>{busy ? "Saving…" : "Save profile"}</Button>
          <Button variant="ghost" onClick={onCancel} disabled={busy}>Cancel</Button>
        </div>
      </form>
    </Card>
  );
}
