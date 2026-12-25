import type { Metadata } from "next";
import Link from "next/link";

import {
  ArrowIcon, CheckIcon, ChipIcon, HandoverIcon, InboxIcon, KeyIcon, LogoMark, MatchIcon, MemoryIcon, RelayIcon,
  ShieldIcon, UsersIcon,
} from "@/components/landing/icons";
import { Reveal, SpotlightCard } from "@/components/landing/motion";
import { CtaAction, HeroActions, SiteNav } from "@/components/landing/site-nav";
import { StoryDemo } from "@/components/landing/story-demo";
import { cx } from "@/components/ui";

// The public front page. It is rendered ahead of time (no login check); the
// buttons switch to "Open <workspace>" in the browser for people who are logged in.

export const metadata: Metadata = {
  title: "AgentAxis AI · Promises kept, work matched, nothing lost",
  description:
    "For agencies: turn client messages into commitments, give each task to the right free person, hand work over safely and remember why.",
};

type Status = "live" | "partial" | "soon";
const STATUS_LABEL: Record<Status, string> = { live: "Available now", partial: "Partly available", soon: "Coming soon" };
const STATUS_STYLE: Record<Status, string> = {
  live: "bg-emerald-400/10 text-emerald-300 ring-emerald-400/30",
  partial: "bg-sky-400/10 text-sky-200 ring-sky-300/30",
  soon: "bg-amber-400/10 text-amber-200 ring-amber-300/30",
};

const FEATURES: { icon: (p: { className?: string }) => React.ReactNode; name: string; text: string; status: Status; span: string }[] = [
  { icon: InboxIcon, name: "PromiseDesk", status: "live", span: "md:col-span-3",
    text: "Turns client messages into clear commitments with dates, so a promise made in a chat is never forgotten." },
  { icon: MatchIcon, name: "Work matching", status: "live", span: "md:col-span-3",
    text: "Suggests the best free person for each task from skills, workload and availability, and explains why. A reviewer accepts the work." },
  { icon: RelayIcon, name: "ChangeRelay", status: "live", span: "md:col-span-2",
    text: "“Move only the training to Sunday.” See exactly which promise moves and what stays before you say yes." },
  { icon: HandoverIcon, name: "Handover AI", status: "soon", span: "md:col-span-2",
    text: "When someone is away, a backup gets the script, latest video, unfinished steps and deadline, then confirms ownership." },
  { icon: MemoryIcon, name: "Organizational memory", status: "partial", span: "md:col-span-2",
    text: "Lessons from accepted work are saved and searchable today. Next: ask “why?” and get answers linked to the records." },
];

const STEPS = [
  { title: "Create a workspace", text: "Sign up, name your agency's workspace and invite the team with a one-time key. Roles decide who can do what." },
  { title: "Add work, get the right person", text: "Add projects and tasks. AgentAxis suggests the three best people from skills, free time and availability, and says why." },
  { title: "Review and remember", text: "Work is submitted, a reviewer accepts it or sends it back, and what the team learned is saved for next time." },
];

const TODAY = ["Workspaces", "Invite keys", "Roles and permissions", "Projects and tasks", "Explained suggestions", "Reviews", "Task board", "Searchable lessons", "Audit log"];

// Keep in step with backend/app/modules/plans/catalog.py (prices in BDT per month).
const PLANS = [
  { name: "Free", price: "0", blurb: "For trying AgentAxis with a small team.",
    items: ["Up to 5 members", "2 active projects", "50 AI actions a month", "3 handovers a month", "1 GB file storage", "Export all workspace data"] },
  { name: "Pro", price: "3,000", blurb: "One delivery team of up to 15 people.", featured: true,
    items: ["Up to 15 members", "Unlimited projects and handovers", "2,000 AI actions a month", "10 GB file storage", "Custom roles and permissions", "MCP access and API tokens"] },
  { name: "Business", price: "9,000", blurb: "Several teams in one agency.",
    items: ["Up to 50 members", "Unlimited projects and handovers", "10,000 AI actions a month", "50 GB file storage", "Custom roles and permissions", "MCP access and API tokens"] },
];

const HANDOVER_ITEMS = [
  { label: "Script v3", note: "approved by the client" },
  { label: "Latest cut, v5", note: "uploaded 2 days ago" },
  { label: "Still to do: colour grading, captions", note: "2 of 6 steps left" },
  { label: "Deadline: Thursday, 5 pm", note: "promised to Brightline Foods" },
];

function SectionHeading({ eyebrow, title, text }: { eyebrow: string; title: React.ReactNode; text?: string }) {
  return (
    <Reveal className="mx-auto max-w-2xl text-center">
      <p className="text-xs font-semibold uppercase tracking-[0.18em] text-indigo-300">{eyebrow}</p>
      <h2 className="mt-3 text-3xl font-semibold tracking-tight text-white sm:text-4xl">{title}</h2>
      {text && <p className="mt-4 text-base leading-relaxed text-slate-400">{text}</p>}
    </Reveal>
  );
}

export default function LandingPage() {
  return (
    <div className="relative min-h-screen overflow-x-clip bg-slate-950 text-slate-300 selection:bg-indigo-400/30 selection:text-white">
      <SiteNav />

      {/* ------------------------------------------------------------------ hero */}
      <section className="relative pt-32 pb-20 sm:pt-40 lg:pb-28">
        <div className="aa-grid pointer-events-none absolute inset-0" aria-hidden="true" />
        <div className="pointer-events-none absolute inset-0 overflow-hidden" aria-hidden="true">
          <div className="aa-blob absolute -top-40 left-[8%] h-[34rem] w-[34rem] rounded-full bg-indigo-600/25 blur-3xl" />
          <div className="aa-blob aa-blob-slow absolute -top-24 right-[4%] h-[30rem] w-[30rem] rounded-full bg-cyan-500/15 blur-3xl" />
          <div className="aa-blob absolute top-[45%] left-[40%] h-[22rem] w-[22rem] rounded-full bg-violet-600/20 blur-3xl" />
        </div>

        <div className="relative mx-auto grid max-w-6xl items-center gap-14 px-5 lg:grid-cols-[1.05fr_1fr]">
          <div>
            <p className="aa-fade-up inline-flex items-center gap-2 rounded-full border border-white/10 bg-white/5 px-3 py-1 text-xs font-medium text-slate-300 backdrop-blur">
              <span className="relative flex h-2 w-2">
                <span className="aa-ping absolute inline-flex h-full w-full rounded-full bg-emerald-400" />
                <span className="relative inline-flex h-2 w-2 rounded-full bg-emerald-400" />
              </span>
              Built for agencies in Bangladesh · Free to start
            </p>
            <h1 className="aa-fade-up mt-6 text-[2.6rem] leading-[1.05] font-semibold tracking-tight text-white sm:text-6xl" style={{ animationDelay: "80ms" }}>
              Promises kept.<br />Work matched.<br /><span className="aa-text-gradient">Nothing lost.</span>
            </h1>
            <p className="aa-fade-up mt-6 max-w-xl text-lg leading-relaxed text-slate-400" style={{ animationDelay: "160ms" }}>
              AgentAxis AI helps agency teams turn client messages into clear commitments, give each task to the right
              free person, hand work over safely when someone is away, and remember why every decision was made.
            </p>
            <div className="aa-fade-up mt-9" style={{ animationDelay: "240ms" }}>
              <HeroActions />
            </div>
            <p className="aa-fade-up mt-5 text-sm text-slate-500" style={{ animationDelay: "320ms" }}>
              No card needed. The free plan covers a team of five.
            </p>
          </div>

          <div className="aa-fade-up lg:pl-4" style={{ animationDelay: "200ms" }}>
            <StoryDemo />
          </div>
        </div>
      </section>

      {/* ------------------------------------------------------------- trust strip */}
      <section className="relative border-y border-white/5 bg-white/[0.015]">
        <div className="mx-auto grid max-w-6xl gap-6 px-5 py-8 sm:grid-cols-2 lg:grid-cols-4">
          {[
            { icon: ChipIcon, title: "No paid AI services", text: "AI runs on your own computer" },
            { icon: ShieldIcon, title: "Your data stays yours", text: "Runs on your own server" },
            { icon: KeyIcon, title: "Invite with one key", text: "One-time keys, roles you control" },
            { icon: UsersIcon, title: "Made for small teams", text: "Free for up to 5 people" },
          ].map((item, i) => (
            <Reveal key={item.title} delay={i * 80} className="flex items-center gap-3">
              <span className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-white/5 text-indigo-300 ring-1 ring-white/10">
                <item.icon className="h-5 w-5" />
              </span>
              <div>
                <p className="text-sm font-medium text-white">{item.title}</p>
                <p className="text-sm text-slate-500">{item.text}</p>
              </div>
            </Reveal>
          ))}
        </div>
      </section>

      {/* ---------------------------------------------------------------- features */}
      <section id="features" className="relative scroll-mt-20 py-24 sm:py-32">
        <div className="mx-auto max-w-6xl px-5">
          <SectionHeading
            eyebrow="What AgentAxis does"
            title={<>Five things agencies <span className="aa-text-gradient">lose sleep over</span>, handled</>}
            text="Every label says honestly what you can use today and what is on the way."
          />
          <div className="mt-14 grid gap-4 md:grid-cols-6">
            {FEATURES.map((f, i) => (
              <Reveal key={f.name} delay={i * 90} className={f.span}>
                <SpotlightCard>
                  <div className="flex items-start justify-between gap-3">
                    <span className="flex h-11 w-11 items-center justify-center rounded-xl bg-gradient-to-br from-indigo-400/20 to-cyan-300/10 text-indigo-200 ring-1 ring-white/10">
                      <f.icon className="h-5 w-5" />
                    </span>
                    <span className={cx("rounded-full px-2.5 py-1 text-[11px] font-medium ring-1", STATUS_STYLE[f.status])}>{STATUS_LABEL[f.status]}</span>
                  </div>
                  <h3 className="mt-5 text-lg font-semibold text-white">{f.name}</h3>
                  <p className="mt-2 text-[15px] leading-relaxed text-slate-400">{f.text}</p>
                </SpotlightCard>
              </Reveal>
            ))}
          </div>
        </div>
      </section>

      {/* ------------------------------------------------------------ how it works */}
      <section id="how" className="relative scroll-mt-20 border-t border-white/5 py-24 sm:py-32">
        <div className="pointer-events-none absolute inset-x-0 top-0 h-px bg-gradient-to-r from-transparent via-indigo-400/40 to-transparent" aria-hidden="true" />
        <div className="mx-auto max-w-6xl px-5">
          <SectionHeading eyebrow="How it works" title="From sign-up to finished work in three steps" text="All of this works today." />
          <div className="relative mt-16">
          <div className="absolute top-6 right-[16%] left-[16%] hidden h-px bg-gradient-to-r from-indigo-400/0 via-indigo-400/40 to-indigo-400/0 md:block" aria-hidden="true" />
          <ol className="relative grid gap-10 md:grid-cols-3 md:gap-6">
            {STEPS.map((s, i) => (
              <li key={s.title} className="relative">
                <Reveal delay={i * 140} className="flex flex-col items-center text-center">
                  <span className="relative flex h-12 w-12 items-center justify-center rounded-2xl border border-indigo-300/30 bg-slate-900 text-base font-semibold text-indigo-200 shadow-[0_0_30px_-6px_rgb(129_140_248/0.6)]">
                    {i + 1}
                  </span>
                  <h3 className="mt-5 text-lg font-semibold text-white">{s.title}</h3>
                  <p className="mt-2 max-w-xs text-[15px] leading-relaxed text-slate-400">{s.text}</p>
                </Reveal>
              </li>
            ))}
          </ol>
          </div>
          <Reveal delay={200} className="mx-auto mt-16 max-w-3xl">
            <p className="text-center text-xs font-semibold uppercase tracking-[0.16em] text-slate-500">Already in AgentAxis</p>
            <div className="mt-4 flex flex-wrap justify-center gap-2">
              {TODAY.map((t) => (
                <span key={t} className="inline-flex items-center gap-1.5 rounded-full border border-white/10 bg-white/[0.03] px-3 py-1 text-sm text-slate-300">
                  <CheckIcon className="h-3.5 w-3.5 text-emerald-300" />{t}
                </span>
              ))}
            </div>
          </Reveal>
        </div>
      </section>

      {/* -------------------------------------------------------- handover preview */}
      <section className="relative overflow-hidden border-t border-white/5 py-24 sm:py-32">
        <div className="aa-blob pointer-events-none absolute -right-40 top-10 h-[28rem] w-[28rem] rounded-full bg-indigo-600/15 blur-3xl" aria-hidden="true" />
        <div className="relative mx-auto grid max-w-6xl items-center gap-14 px-5 lg:grid-cols-2">
          <Reveal>
            <span className={cx("rounded-full px-2.5 py-1 text-[11px] font-medium ring-1", STATUS_STYLE.soon)}>Coming soon · Handover AI</span>
            <h2 className="mt-5 text-3xl font-semibold tracking-tight text-white sm:text-4xl">
              Someone is off sick.<br /><span className="aa-text-gradient">The work doesn&apos;t stop.</span>
            </h2>
            <p className="mt-5 text-base leading-relaxed text-slate-400">
              AgentAxis finds a backup who is free and has done similar work, and hands them everything in one place: the
              approved script, the latest version, the unfinished steps and the deadline the client was promised. The
              backup confirms, and ownership moves with a record of why.
            </p>
            <ul className="mt-6 space-y-2.5 text-[15px] text-slate-300">
              {["Backups chosen by availability, workload, skills and past work", "Nothing changes owner until the backup confirms", "If nobody is free, the manager sees exactly why"].map((t) => (
                <li key={t} className="flex gap-2.5"><CheckIcon className="mt-0.5 h-5 w-5 shrink-0 text-indigo-300" />{t}</li>
              ))}
            </ul>
          </Reveal>

          <Reveal delay={150}>
            <div className="relative rounded-3xl border border-white/10 bg-slate-900/70 p-6 shadow-2xl shadow-indigo-950/50 backdrop-blur">
              <div className="flex items-center justify-between gap-3">
                <div>
                  <p className="text-xs font-semibold uppercase tracking-[0.14em] text-slate-500">Handover pack</p>
                  <p className="mt-1 text-lg font-semibold text-white">Training video for Brightline Foods</p>
                </div>
                <HandoverIcon className="h-7 w-7 text-indigo-300" />
              </div>
              <div className="mt-5 flex items-center gap-3 rounded-2xl bg-white/[0.04] p-3 ring-1 ring-white/10">
                <span className="flex h-9 w-9 items-center justify-center rounded-full bg-gradient-to-br from-indigo-400 to-cyan-300 text-xs font-bold text-slate-950">RA</span>
                <ArrowIcon className="h-4 w-4 text-slate-500" />
                <span className="flex h-9 w-9 items-center justify-center rounded-full bg-gradient-to-br from-violet-400 to-indigo-300 text-xs font-bold text-slate-950">TI</span>
                <p className="min-w-0 text-sm text-slate-300">
                  <span className="font-medium text-white">Rafi</span> is away until Thursday. Backup:{" "}
                  <span className="font-medium text-white">Tania</span>, free and edited three similar videos.
                </p>
              </div>
              <ul className="mt-4 space-y-2">
                {HANDOVER_ITEMS.map((item) => (
                  <li key={item.label} className="flex items-center gap-3 rounded-xl px-2 py-1.5">
                    <span className="flex h-6 w-6 shrink-0 items-center justify-center rounded-md bg-emerald-400/15 text-emerald-300"><CheckIcon className="h-3.5 w-3.5" /></span>
                    <p className="min-w-0 text-sm"><span className="text-slate-100">{item.label}</span> <span className="text-slate-500">· {item.note}</span></p>
                  </li>
                ))}
              </ul>
              <div className="mt-5 flex items-center justify-between gap-3 border-t border-white/10 pt-4">
                <p className="text-xs text-slate-500">Tania confirms before anything changes</p>
                <span className="rounded-full bg-white px-3.5 py-1.5 text-xs font-semibold text-slate-950">Confirm ownership</span>
              </div>
            </div>
          </Reveal>
        </div>
      </section>

      {/* ----------------------------------------------------------------- pricing */}
      <section id="pricing" className="relative scroll-mt-20 border-t border-white/5 py-24 sm:py-32">
        <div className="mx-auto max-w-6xl px-5">
          <SectionHeading eyebrow="Pricing" title="Start free. Grow when your team does." text="Prices in Bangladeshi taka, per workspace, per month." />
          <div className="mt-14 grid gap-5 lg:grid-cols-3">
            {PLANS.map((plan, i) => (
              <Reveal key={plan.name} delay={i * 100}>
                <div className={cx(
                  "relative flex h-full flex-col rounded-3xl border p-7 transition duration-300 hover:-translate-y-1 motion-reduce:hover:translate-y-0",
                  plan.featured
                    ? "border-indigo-300/40 bg-gradient-to-b from-indigo-500/15 to-slate-900/60 shadow-[0_20px_60px_-20px_rgb(99_102_241/0.6)]"
                    : "border-white/10 bg-white/[0.03] hover:border-white/20",
                )}>
                  {plan.featured && (
                    <span className="absolute -top-3 left-7 rounded-full bg-gradient-to-r from-indigo-400 to-cyan-300 px-3 py-1 text-[11px] font-semibold text-slate-950">
                      Best for one team
                    </span>
                  )}
                  <h3 className="text-lg font-semibold text-white">{plan.name}</h3>
                  <p className="mt-1 text-sm text-slate-400">{plan.blurb}</p>
                  <p className="mt-6 flex items-baseline gap-1.5">
                    <span className="text-sm font-medium text-slate-400">BDT</span>
                    <span className="text-4xl font-semibold tracking-tight text-white">{plan.price}</span>
                    <span className="text-sm text-slate-500">/ month</span>
                  </p>
                  <ul className="mt-6 flex-1 space-y-2.5 text-sm">
                    {plan.items.map((item) => (
                      <li key={item} className="flex gap-2.5 text-slate-300"><CheckIcon className="mt-0.5 h-4 w-4 shrink-0 text-indigo-300" />{item}</li>
                    ))}
                  </ul>
                  <Link href="/signup" className={cx(
                    "mt-8 inline-flex items-center justify-center rounded-full px-5 py-2.5 text-sm font-semibold transition duration-200 active:scale-[0.98]",
                    plan.featured ? "bg-white text-slate-950 hover:bg-indigo-50" : "border border-white/15 bg-white/5 text-white hover:border-white/30 hover:bg-white/10",
                  )}>
                    {plan.price === "0" ? "Start free" : `Start with ${plan.name}`}
                  </Link>
                </div>
              </Reveal>
            ))}
          </div>
          <Reveal className="mt-8 text-center text-sm text-slate-500">
            Online payment is not available yet. Every workspace starts on Free; paid plans are switched on with a licence code from the AgentAxis team.
          </Reveal>
        </div>
      </section>

      {/* --------------------------------------------------------------- final CTA */}
      <section className="relative px-5 pb-24 sm:pb-32">
        <Reveal className="relative mx-auto max-w-5xl overflow-hidden rounded-[2rem] border border-white/10 bg-gradient-to-br from-indigo-600/30 via-slate-900 to-cyan-600/20 px-6 py-16 text-center sm:px-16">
          <div className="aa-grid pointer-events-none absolute inset-0 opacity-60" aria-hidden="true" />
          <div className="relative">
            <h2 className="text-3xl font-semibold tracking-tight text-white sm:text-4xl">Your team&apos;s promises deserve a system.</h2>
            <p className="mx-auto mt-4 max-w-xl text-base text-slate-300">Set up a workspace in a minute, invite your team with a key, and give your next task to the right person.</p>
            <div className="mt-8 flex justify-center"><CtaAction /></div>
          </div>
        </Reveal>
      </section>

      {/* ------------------------------------------------------------------ footer */}
      <footer className="border-t border-white/5">
        <div className="mx-auto flex max-w-6xl flex-col items-center justify-between gap-4 px-5 py-8 text-sm text-slate-500 sm:flex-row">
          <div className="flex items-center gap-2.5">
            <LogoMark className="h-6 w-6" gradientId="aa-logo-footer" />
            <span>© 2026 AgentAxis AI · Made for agencies in Bangladesh</span>
          </div>
          <div className="flex gap-5">
            <a href="#features" className="transition hover:text-slate-300">Features</a>
            <a href="#pricing" className="transition hover:text-slate-300">Pricing</a>
            <Link href="/login" className="transition hover:text-slate-300">Log in</Link>
            <Link href="/signup" className="transition hover:text-slate-300">Sign up</Link>
          </div>
        </div>
      </footer>
    </div>
  );
}
