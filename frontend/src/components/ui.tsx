// The AgentAxis design system: small building blocks shared by every page.
// Colours come from the tokens in app/globals.css (light and dark mode), so pages never
// pick raw colours. No hooks here, so the server-rendered landing page can import `cx`.

import Link from "next/link";
import { ViewTransition } from "react";

import { AnimatedNumber, type NumberFormat } from "@/components/animated-number";
import { AlertIcon, CheckCircleIcon, ChevronLeftIcon, InfoIcon, SparkIcon } from "@/components/icons";
import type { ApiError } from "@/lib/api";
import type { AvailabilityLabel } from "@/lib/types";

export function cx(...classes: (string | false | null | undefined)[]) {
  return classes.filter(Boolean).join(" ");
}

// ------------------------------------------------------------------ form controls
const controlBase =
  "rounded-lg border border-line-strong bg-surface text-sm text-fg shadow-[inset_0_1px_1px_rgb(15_23_42/0.03)] " +
  "placeholder:text-fg-3 transition-[border-color,box-shadow] duration-150 hover:border-fg-3/50 " +
  "focus:border-brand focus:outline-none focus:ring-4 focus:ring-brand/15 disabled:cursor-not-allowed disabled:opacity-60";

/** Full-width text inputs, selects and text areas inside a <Field>. */
export const inputClass = cx(controlBase, "mt-1.5 w-full px-3 py-2");
/** Compact controls that sit in a row (filters, inline forms). */
export const controlClass = cx(controlBase, "px-2.5 py-1.5");

/** A labelled form field: the label wraps its control, so clicking the text focuses it. */
export function Field({ label, optional, hint, className, children }: {
  label: React.ReactNode;
  optional?: boolean | string;
  hint?: React.ReactNode;
  className?: string;
  children: React.ReactNode;
}) {
  return (
    <label className={cx("block text-sm font-medium text-fg-2", className)}>
      {label}
      {optional && <span className="font-normal text-fg-3"> ({optional === true ? "optional" : optional})</span>}
      {children}
      {hint && <span className="mt-1.5 block text-xs font-normal text-fg-3">{hint}</span>}
    </label>
  );
}

// ------------------------------------------------------------------ page frame
const PAGE_ENTER = { "nav-forward": "nav-forward", "nav-back": "nav-back", default: "page-in" };
const PAGE_EXIT = { "nav-forward": "nav-forward", "nav-back": "nav-back", default: "page-out" };

/**
 * Every app page's outermost element. Navigating animates it: deeper pages slide in from the
 * right (links with transitionTypes={["nav-forward"]}), "back" links slide right, and moving
 * between sections rises gently. The sidebar and top bar stay still.
 */
export function Page({ children, width = "max-w-[1320px]" }: {
  children: React.ReactNode;
  /** A Tailwind max-width class, e.g. "max-w-3xl" for forms. */
  width?: string;
}) {
  return (
    <ViewTransition enter={PAGE_ENTER} exit={PAGE_EXIT} default="none">
      <div className={cx("mx-auto w-full", width)}>{children}</div>
    </ViewTransition>
  );
}

/** A shared element: the same `name` on two pages makes it glide from one to the other. */
export function Morph({ name, children }: { name: string; children: React.ReactNode }) {
  return (
    <ViewTransition name={name} share="morph" default="none">
      {children}
    </ViewTransition>
  );
}

export function PageHeader({ title, subtitle, eyebrow, back, titleName, children }: {
  title: React.ReactNode;
  subtitle?: React.ReactNode;
  eyebrow?: React.ReactNode;
  /** A "back" link above the title; it slides the page back to the right. */
  back?: { href: string; label: string };
  /** View-transition name for the title (pairs with the same name in a list). */
  titleName?: string;
  children?: React.ReactNode;
}) {
  const heading = <h1 className="text-2xl font-semibold tracking-tight text-fg sm:text-[1.7rem]">{title}</h1>;
  return (
    <div className="mb-7">
      {back && (
        <Link
          href={back.href}
          transitionTypes={["nav-back"]}
          className="group mb-3 inline-flex items-center gap-1 rounded-md text-sm font-medium text-fg-3 transition-colors hover:text-fg focus-visible:outline-2 focus-visible:outline-brand"
        >
          <ChevronLeftIcon className="h-4 w-4 transition-transform group-hover:-translate-x-0.5" />
          {back.label}
        </Link>
      )}
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div className="min-w-0">
          {eyebrow && <p className="mb-1.5 text-xs font-semibold uppercase tracking-[0.14em] text-brand-ink">{eyebrow}</p>}
          {titleName ? <Morph name={titleName}><div className="w-fit max-w-full">{heading}</div></Morph> : heading}
          {subtitle && <p className="mt-1.5 max-w-3xl text-sm leading-relaxed text-fg-3">{subtitle}</p>}
        </div>
        {children && <div className="flex flex-wrap items-center gap-2">{children}</div>}
      </div>
    </div>
  );
}

// ------------------------------------------------------------------ surfaces
export function Card({ title, description, icon, action, className, bodyClassName, flush, children }: {
  title?: React.ReactNode;
  description?: React.ReactNode;
  icon?: React.ReactNode;
  action?: React.ReactNode;
  className?: string;
  bodyClassName?: string;
  /** No padding around the body (tables that reach the edges). */
  flush?: boolean;
  children: React.ReactNode;
}) {
  return (
    <section className={cx("rounded-2xl border border-line bg-surface shadow-card", className)}>
      {title && (
        <header className="flex items-start justify-between gap-3 border-b border-line px-5 py-3.5">
          <div className="flex min-w-0 items-center gap-2.5">
            {icon && <span className="flex h-7 w-7 shrink-0 items-center justify-center rounded-lg bg-surface-3 text-fg-2">{icon}</span>}
            <div className="min-w-0">
              <h2 className="text-sm font-semibold text-fg">{title}</h2>
              {description && <p className="mt-0.5 text-xs text-fg-3">{description}</p>}
            </div>
          </div>
          {action}
        </header>
      )}
      <div className={cx(!flush && "p-5", bodyClassName)}>{children}</div>
    </section>
  );
}

// ------------------------------------------------------------------ badges and status
const BADGE_TONES = {
  slate: "bg-surface-3 text-fg-2 ring-line-strong/60",
  green: "bg-ok-soft text-ok-ink ring-ok-line",
  amber: "bg-warn-soft text-warn-ink ring-warn-line",
  red: "bg-bad-soft text-bad-ink ring-bad-line",
  blue: "bg-info-soft text-info-ink ring-info-line",
  violet: "bg-ai-soft text-ai-ink ring-ai-line",
  brand: "bg-brand-soft text-brand-ink ring-brand-line",
} as const;

const DOT_TONES = {
  slate: "bg-fg-3", green: "bg-ok", amber: "bg-warn", red: "bg-bad", blue: "bg-info", violet: "bg-ai", brand: "bg-brand",
} as const;

export type Tone = keyof typeof BADGE_TONES;

export function Badge({ tone = "slate", dot, children, title, className }: {
  tone?: Tone;
  /** A small coloured dot before the text (status). */
  dot?: boolean;
  children: React.ReactNode;
  title?: string;
  className?: string;
}) {
  return (
    <span title={title} className={cx(
      "inline-flex items-center gap-1.5 whitespace-nowrap rounded-full px-2 py-0.5 text-xs font-medium ring-1 ring-inset",
      BADGE_TONES[tone], className,
    )}>
      {dot && <span className={cx("h-1.5 w-1.5 rounded-full", DOT_TONES[tone])} aria-hidden="true" />}
      {children}
    </span>
  );
}

/** Marks content written by AI (violet always means AI). */
export function AiBadge({ children = "AI", title }: { children?: React.ReactNode; title?: string }) {
  return (
    <Badge tone="violet" title={title}>
      <SparkIcon className="h-3 w-3" />
      {children}
    </Badge>
  );
}

export function StatTile({ label, value, format = "number", hint, icon, tone = "brand", index = 0 }: {
  label: string;
  value: number | React.ReactNode;
  format?: NumberFormat;
  hint?: React.ReactNode;
  icon?: React.ReactNode;
  tone?: "brand" | "ok" | "warn" | "bad" | "info" | "ai";
  /** Position in a row of tiles: they rise one after another. */
  index?: number;
}) {
  const toneClass = {
    brand: "bg-brand-soft text-brand-ink", ok: "bg-ok-soft text-ok-ink", warn: "bg-warn-soft text-warn-ink",
    bad: "bg-bad-soft text-bad-ink", info: "bg-info-soft text-info-ink", ai: "bg-ai-soft text-ai-ink",
  }[tone];
  return (
    <div
      className="aa-rise group rounded-2xl border border-line bg-surface p-4 shadow-card transition duration-200 hover:-translate-y-0.5 hover:shadow-lift motion-reduce:hover:translate-y-0"
      style={{ animationDelay: `${index * 45}ms` }}
    >
      <div className="flex items-center justify-between gap-2">
        <p className="text-xs font-medium text-fg-3">{label}</p>
        {icon && <span className={cx("flex h-7 w-7 items-center justify-center rounded-lg", toneClass)}>{icon}</span>}
      </div>
      {/* div, not p: value may contain block elements (e.g. a WorkloadBar) */}
      <div className="mt-2 text-2xl font-semibold tabular-nums tracking-tight text-fg">
        {typeof value === "number" ? <AnimatedNumber value={value} format={format} /> : value}
      </div>
      {hint && <p className="mt-1 text-xs text-fg-3">{hint}</p>}
    </div>
  );
}

export function pct(ratio: number) {
  return `${Math.round(ratio * 100)}%`;
}

/** A horizontal meter that fills up when it appears. tone: ok/warn/bad (status) or brand. */
export function Meter({ ratio, tone = "brand", label, className }: {
  ratio: number;
  tone?: "brand" | "ok" | "warn" | "bad" | "ai";
  label: string;
  className?: string;
}) {
  const fill = { brand: "bg-brand", ok: "bg-ok", warn: "bg-warn", bad: "bg-bad", ai: "bg-ai" }[tone];
  const clamped = Math.min(Math.max(ratio, 0), 1);
  return (
    <div className={cx("h-1.5 overflow-hidden rounded-full bg-surface-3", className)} role="meter" aria-label={label}
      aria-valuenow={Math.round(ratio * 100)} aria-valuemin={0} aria-valuemax={100}>
      <div className={cx("aa-grow h-full rounded-full", fill)} style={{ width: `${clamped * 100}%` }} />
    </div>
  );
}

/** A ring that fills to `ratio` (0..1) when it appears, with the percentage in the middle. */
export function ProgressRing({ ratio, size = 76, tone = "brand", label }: {
  ratio: number;
  size?: number;
  tone?: "brand" | "ok";
  label: string;
}) {
  const value = Math.round(Math.min(Math.max(ratio, 0), 1) * 100);
  return (
    <div className="relative shrink-0" style={{ width: size, height: size }} role="img" aria-label={`${label}: ${value}%`}>
      <svg viewBox="0 0 36 36" className="h-full w-full -rotate-90" aria-hidden="true">
        <circle cx="18" cy="18" r="15.5" fill="none" strokeWidth="3.2" className="stroke-surface-3" />
        <circle cx="18" cy="18" r="15.5" fill="none" strokeWidth="3.2" strokeLinecap="round" pathLength={100}
          strokeDasharray="100" strokeDashoffset={100 - value}
          className={cx("aa-ring", tone === "ok" ? "stroke-ok" : "stroke-brand")} />
      </svg>
      <span className="absolute inset-0 flex items-center justify-center text-sm font-semibold tabular-nums text-fg" aria-hidden="true">
        {value}%
      </span>
    </div>
  );
}

/** Workload: green below 50%, amber below 80%, red from 80%. */
export function WorkloadBar({ ratio, showLabel = true }: { ratio: number; showLabel?: boolean }) {
  const tone = ratio >= 0.8 ? "bad" : ratio >= 0.5 ? "warn" : "ok";
  return (
    <div className="flex items-center gap-2">
      <Meter ratio={ratio} tone={tone} label="Workload" className="w-24" />
      {showLabel && <span className="w-10 text-xs tabular-nums text-fg-2">{pct(ratio)}</span>}
    </div>
  );
}

/** Matching score (0..1) as a bar plus the number. */
export function ScoreBar({ score }: { score: number }) {
  return (
    <div className="flex items-center gap-2">
      <Meter ratio={score} label="Score" className="w-20" />
      <span className="w-9 text-xs font-semibold tabular-nums text-fg-2">{score.toFixed(2)}</span>
    </div>
  );
}

export function AvailabilityBadge({ label, availability }: { label: AvailabilityLabel; availability: number }) {
  const tone: Tone = label === "available" ? "green" : label === "partial" ? "amber" : "red";
  const text = label === "unavailable" ? "Unavailable" : label === "partial" ? `Partial (${pct(availability)})` : "Available";
  return <Badge tone={tone} dot>{text}</Badge>;
}

export function SkillLevelDots({ level }: { level: number }) {
  return (
    <span className="inline-flex gap-1" role="img" aria-label={`Level ${level} of 5`}>
      {[1, 2, 3, 4, 5].map((i) => (
        <span key={i} className={cx("h-1.5 w-3 rounded-full", i <= level ? "bg-brand" : "bg-surface-3")} />
      ))}
    </span>
  );
}

// ------------------------------------------------------------------ buttons
const BUTTON_VARIANTS = {
  primary: "bg-brand text-white shadow-[0_1px_2px_rgb(15_23_42/0.15),inset_0_1px_0_rgb(255_255_255/0.12)] hover:bg-brand-hover",
  secondary: "border border-line-strong bg-surface text-fg shadow-card hover:border-fg-3/50 hover:bg-surface-2",
  danger: "border border-bad-line bg-surface text-bad-ink hover:bg-bad-soft",
  /** Solid red: the final "yes, delete it" in a confirmation. */
  destructive: "bg-bad-strong text-white shadow-[0_1px_2px_rgb(15_23_42/0.15)] hover:brightness-110",
  ghost: "text-fg-2 hover:bg-surface-3 hover:text-fg",
} as const;

/** Button looks for other elements too, e.g. <Link className={buttonClass("secondary")}>. */
export function buttonClass(variant: keyof typeof BUTTON_VARIANTS = "primary", size: "sm" | "md" = "md") {
  return cx(
    "inline-flex select-none items-center justify-center gap-1.5 whitespace-nowrap rounded-lg font-medium",
    "transition-[background-color,border-color,color,box-shadow,transform] duration-150 active:scale-[0.97]",
    "focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-brand",
    "disabled:pointer-events-none disabled:opacity-50 motion-reduce:active:scale-100",
    size === "sm" ? "h-8 px-2.5 text-xs" : "h-9 px-3.5 text-sm",
    BUTTON_VARIANTS[variant],
  );
}

export function Button({ variant = "primary", size = "md", loading, icon, className, children, disabled, ...props }:
  React.ButtonHTMLAttributes<HTMLButtonElement> & {
    variant?: keyof typeof BUTTON_VARIANTS;
    size?: "sm" | "md";
    /** Shows a spinner and blocks clicks while an action runs. */
    loading?: boolean;
    icon?: React.ReactNode;
  }) {
  return (
    <button
      type="button"
      {...props}
      disabled={disabled || loading}
      aria-busy={loading || undefined}
      className={cx(buttonClass(variant, size), className)}
    >
      {loading ? <Spinner /> : icon}
      {children}
    </button>
  );
}

export function Spinner({ className = "h-3.5 w-3.5" }: { className?: string }) {
  return <span className={cx("aa-spin inline-block rounded-full border-2 border-current border-r-transparent", className)} aria-hidden="true" />;
}

/** Keyboard key, e.g. <Kbd>Ctrl</Kbd> */
export function Kbd({ children, className }: { children: React.ReactNode; className?: string }) {
  return (
    <kbd className={cx(
      "inline-flex h-5 min-w-5 items-center justify-center rounded border border-line-strong bg-surface-2 px-1 font-sans text-[11px] font-medium text-fg-3",
      className,
    )}>
      {children}
    </kbd>
  );
}

/** Two or three options side by side (like a switch). */
export function Segmented<T extends string | boolean>({ options, value, onChange, label, className }: {
  options: { value: T; label: React.ReactNode }[];
  value: T;
  onChange: (value: T) => void;
  label: string;
  className?: string;
}) {
  return (
    <div role="group" aria-label={label} className={cx("inline-flex rounded-xl border border-line bg-surface-3 p-1", className)}>
      {options.map((o) => (
        <button
          key={String(o.value)}
          type="button"
          aria-pressed={value === o.value}
          onClick={() => onChange(o.value)}
          className={cx(
            "flex-1 whitespace-nowrap rounded-lg px-3 py-1.5 text-sm font-medium transition-all duration-200",
            "focus-visible:outline-2 focus-visible:outline-brand",
            value === o.value ? "bg-surface text-fg shadow-card" : "text-fg-3 hover:text-fg",
          )}
        >
          {o.label}
        </button>
      ))}
    </div>
  );
}

// ------------------------------------------------------------------ people
const AVATAR_GRADIENTS = [
  "from-indigo-500 to-violet-500", "from-sky-500 to-cyan-500", "from-emerald-500 to-teal-500",
  "from-amber-500 to-orange-500", "from-rose-500 to-pink-500", "from-fuchsia-500 to-purple-500",
  "from-blue-500 to-indigo-500", "from-teal-500 to-sky-500",
];

export function initials(name: string) {
  return name.split(/\s+/).filter(Boolean).slice(0, 2).map((w) => w[0]?.toUpperCase()).join("") || "?";
}

function hash(text: string) {
  let h = 0;
  for (const ch of text) h = (h * 31 + ch.charCodeAt(0)) | 0;
  return Math.abs(h);
}

/** A person's (or workspace's) initials on a colour that stays the same for the same name. */
export function Avatar({ name, size = "md", className, shape = "circle" }: {
  name: string;
  size?: "xs" | "sm" | "md" | "lg" | "xl";
  className?: string;
  /** "custom": no corner radius here, pass your own in className. */
  shape?: "circle" | "square" | "custom";
}) {
  const sizes = { xs: "h-5 w-5 text-[9px]", sm: "h-6 w-6 text-[10px]", md: "h-8 w-8 text-xs", lg: "h-10 w-10 text-sm", xl: "h-14 w-14 text-lg" };
  return (
    <span aria-hidden="true" className={cx(
      "inline-flex shrink-0 select-none items-center justify-center bg-linear-to-br font-semibold text-white",
      shape === "square" ? "rounded-xl" : shape === "circle" && "rounded-full",
      sizes[size], AVATAR_GRADIENTS[hash(name) % AVATAR_GRADIENTS.length], className,
    )}>
      {initials(name)}
    </span>
  );
}

// ------------------------------------------------------------------ states
export function Skeleton({ className }: { className?: string }) {
  return <div className={cx("aa-skeleton rounded-lg", className)} aria-hidden="true" />;
}

/** Placeholder shapes while a page loads (screen readers hear "Loading…"). */
export function LoadingState({ label = "Loading…", rows = 3 }: { label?: string; rows?: number }) {
  return (
    <div role="status" className="space-y-4 py-2">
      <span className="sr-only">{label}</span>
      <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
        {[0, 1, 2, 3].map((i) => <Skeleton key={i} className="h-24 rounded-2xl" />)}
      </div>
      {Array.from({ length: rows }, (_, i) => <Skeleton key={i} className="h-28 rounded-2xl" />)}
    </div>
  );
}

export function ErrorState({ error }: { error: ApiError }) {
  return (
    <Notice tone="bad" title={error.status === 404 ? "Not found" : "Something went wrong"}>
      <p>{error.message}</p>
      {error.status === 0 && (
        <p className="mt-2">
          Start the backend from <code className="rounded bg-bad-soft px-1 font-mono">backend/</code> with{" "}
          <code className="rounded bg-bad-soft px-1 font-mono">.venv/Scripts/python -m uvicorn app.main:app --reload</code>
        </p>
      )}
    </Notice>
  );
}

export function EmptyState({ icon, title, children, action, className }: {
  icon?: React.ReactNode;
  title?: React.ReactNode;
  children?: React.ReactNode;
  action?: React.ReactNode;
  className?: string;
}) {
  return (
    <div className={cx("aa-rise flex flex-col items-center px-4 py-8 text-center", className)}>
      {icon && (
        <span className="mb-3 flex h-11 w-11 items-center justify-center rounded-2xl border border-line bg-surface-2 text-fg-3">
          {icon}
        </span>
      )}
      {title && <p className="text-sm font-semibold text-fg">{title}</p>}
      {children && <div className={cx("max-w-md text-sm text-fg-3", !!title && "mt-1")}>{children}</div>}
      {action && <div className="mt-4">{action}</div>}
    </div>
  );
}

const NOTICE = {
  ok: { box: "border-ok-line bg-ok-soft text-ok-ink", icon: CheckCircleIcon },
  warn: { box: "border-warn-line bg-warn-soft text-warn-ink", icon: AlertIcon },
  bad: { box: "border-bad-line bg-bad-soft text-bad-ink", icon: AlertIcon },
  info: { box: "border-info-line bg-info-soft text-info-ink", icon: InfoIcon },
  ai: { box: "border-ai-line bg-ai-soft text-ai-ink", icon: SparkIcon },
} as const;

/** A coloured message box. Errors use role="alert" so screen readers announce them. */
export function Notice({ tone = "info", title, children, className, role }: {
  tone?: keyof typeof NOTICE;
  title?: React.ReactNode;
  children?: React.ReactNode;
  className?: string;
  role?: "alert" | "status";
}) {
  const { box, icon: Icon } = NOTICE[tone];
  return (
    <div role={role ?? (tone === "bad" ? "alert" : undefined)} className={cx("aa-rise flex gap-2.5 rounded-xl border px-3.5 py-3 text-sm", box, className)}>
      <Icon className="mt-0.5 h-4 w-4 shrink-0" />
      <div className="min-w-0 flex-1">
        {title && <p className="font-semibold">{title}</p>}
        {children && <div className={cx(!!title && "mt-0.5", "opacity-95")}>{children}</div>}
      </div>
    </div>
  );
}

// ------------------------------------------------------------------ tables
export const tableClass = "w-full text-left text-sm";
export const theadClass = "border-b border-line bg-surface-2 text-xs font-medium text-fg-3";
export const thClass = "px-5 py-2.5 font-medium";
export const tbodyClass = "divide-y divide-line";
export const rowClass = "transition-colors hover:bg-surface-2";
export const tdClass = "px-5 py-3";
