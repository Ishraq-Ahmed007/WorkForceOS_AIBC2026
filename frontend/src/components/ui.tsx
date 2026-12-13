// Small presentational building blocks (Tailwind only, no extra libraries).

import type { ApiError } from "@/lib/api";
import type { AvailabilityLabel } from "@/lib/types";

/** Text inputs, selects and text areas share this look. */
export const inputClass =
  "mt-1 w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 focus:border-indigo-500 focus:outline-none focus:ring-2 focus:ring-indigo-200";

export function cx(...classes: (string | false | null | undefined)[]) {
  return classes.filter(Boolean).join(" ");
}

export function PageHeader({ title, subtitle, children }: { title: string; subtitle?: string; children?: React.ReactNode }) {
  return (
    <div className="mb-6 flex flex-wrap items-end justify-between gap-4">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight text-slate-900">{title}</h1>
        {subtitle && <p className="mt-1 text-sm text-slate-500">{subtitle}</p>}
      </div>
      {children}
    </div>
  );
}

export function Card({ title, action, className, children }: {
  title?: string;
  action?: React.ReactNode;
  className?: string;
  children: React.ReactNode;
}) {
  return (
    <section className={cx("rounded-xl border border-slate-200 bg-white shadow-sm", className)}>
      {title && (
        <header className="flex items-center justify-between border-b border-slate-100 px-5 py-3">
          <h2 className="text-sm font-semibold text-slate-700">{title}</h2>
          {action}
        </header>
      )}
      <div className="p-5">{children}</div>
    </section>
  );
}

const BADGE_TONES = {
  slate: "bg-slate-100 text-slate-700 ring-slate-200",
  green: "bg-emerald-50 text-emerald-700 ring-emerald-200",
  amber: "bg-amber-50 text-amber-800 ring-amber-200",
  red: "bg-rose-50 text-rose-700 ring-rose-200",
  blue: "bg-sky-50 text-sky-700 ring-sky-200",
  violet: "bg-violet-50 text-violet-700 ring-violet-200",
} as const;

export type Tone = keyof typeof BADGE_TONES;

export function Badge({ tone = "slate", children, title }: { tone?: Tone; children: React.ReactNode; title?: string }) {
  return (
    <span title={title} className={cx("inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-xs font-medium ring-1 ring-inset", BADGE_TONES[tone])}>
      {children}
    </span>
  );
}

export function StatTile({ label, value, hint }: { label: string; value: React.ReactNode; hint?: string }) {
  return (
    <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
      <p className="text-xs font-medium uppercase tracking-wide text-slate-500">{label}</p>
      {/* div, not p: value may contain block elements (e.g. a WorkloadBar) */}
      <div className="mt-2 text-2xl font-semibold tabular-nums text-slate-900">{value}</div>
      {hint && <p className="mt-1 text-xs text-slate-500">{hint}</p>}
    </div>
  );
}

export function pct(ratio: number) {
  return `${Math.round(ratio * 100)}%`;
}

/** Workload bar: green below 50%, amber below 80%, red from 80%. */
export function WorkloadBar({ ratio, showLabel = true }: { ratio: number; showLabel?: boolean }) {
  const color = ratio >= 0.8 ? "bg-rose-500" : ratio >= 0.5 ? "bg-amber-500" : "bg-emerald-500";
  return (
    <div className="flex items-center gap-2">
      <div className="h-2 w-24 overflow-hidden rounded-full bg-slate-100" role="meter" aria-valuenow={Math.round(ratio * 100)} aria-valuemin={0} aria-valuemax={100} aria-label="Workload">
        <div className={cx("h-full rounded-full", color)} style={{ width: `${Math.min(ratio, 1) * 100}%` }} />
      </div>
      {showLabel && <span className="w-10 text-xs tabular-nums text-slate-600">{pct(ratio)}</span>}
    </div>
  );
}

/** Allocation score (0..1) as a bar plus the number. */
export function ScoreBar({ score }: { score: number }) {
  return (
    <div className="flex items-center gap-2">
      <div className="h-2 w-20 overflow-hidden rounded-full bg-slate-100" role="meter" aria-valuenow={Math.round(score * 100)} aria-valuemin={0} aria-valuemax={100} aria-label="Score">
        <div className="h-full rounded-full bg-indigo-500" style={{ width: `${Math.min(Math.max(score, 0), 1) * 100}%` }} />
      </div>
      <span className="w-9 text-xs font-semibold tabular-nums text-slate-700">{score.toFixed(2)}</span>
    </div>
  );
}

export function Button({ variant = "primary", className, ...props }: React.ButtonHTMLAttributes<HTMLButtonElement> & {
  variant?: "primary" | "secondary" | "danger";
}) {
  const styles = {
    primary: "bg-indigo-600 text-white hover:bg-indigo-700",
    secondary: "border border-slate-300 bg-white text-slate-700 hover:bg-slate-50",
    danger: "border border-rose-300 bg-white text-rose-700 hover:bg-rose-50",
  }[variant];
  return (
    <button
      type="button"
      {...props}
      className={cx("rounded-lg px-3 py-2 text-sm font-medium disabled:cursor-not-allowed disabled:opacity-50", styles, className)}
    />
  );
}

export function AvailabilityBadge({ label, availability }: { label: AvailabilityLabel; availability: number }) {
  const tone: Tone = label === "available" ? "green" : label === "partial" ? "amber" : "red";
  const text = label === "unavailable" ? "Unavailable" : label === "partial" ? `Partial (${pct(availability)})` : "Available";
  return <Badge tone={tone}>{text}</Badge>;
}

export function SkillLevelDots({ level }: { level: number }) {
  return (
    <span className="inline-flex gap-0.5" aria-label={`Level ${level} of 5`}>
      {[1, 2, 3, 4, 5].map((i) => (
        <span key={i} className={cx("h-1.5 w-1.5 rounded-full", i <= level ? "bg-indigo-500" : "bg-slate-200")} />
      ))}
    </span>
  );
}

export function LoadingState({ label = "Loading…" }: { label?: string }) {
  return <p className="py-10 text-center text-sm text-slate-500">{label}</p>;
}

export function ErrorState({ error }: { error: ApiError }) {
  return (
    <div className="rounded-xl border border-rose-200 bg-rose-50 p-5 text-sm text-rose-800">
      <p className="font-medium">{error.status === 404 ? "Not found" : "Something went wrong"}</p>
      <p className="mt-1">{error.message}</p>
      {error.status === 0 && (
        <p className="mt-2 text-rose-700">
          Start it from <code className="rounded bg-rose-100 px-1">backend/</code> with{" "}
          <code className="rounded bg-rose-100 px-1">.venv/Scripts/python -m uvicorn app.main:app --reload</code>
        </p>
      )}
    </div>
  );
}

export function EmptyState({ children }: { children: React.ReactNode }) {
  return <p className="py-6 text-center text-sm text-slate-500">{children}</p>;
}
