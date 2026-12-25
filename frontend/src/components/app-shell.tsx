"use client";

// The frame around every page of the app (the landing page at / has its own).
//  * /login and /signup: a split screen with the AgentAxis story on the left, no navigation.
//  * /welcome: create or join a workspace (logged in, no workspace needed).
//  * everything else: needs a workspace. Slack-like layout: a rail of the account's
//    workspaces, the workspace's navigation, a top bar with search (Ctrl+K), and the page.

import Link from "next/link";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { Suspense, ViewTransition, useEffect, useRef, useState } from "react";

import { CommandPalette, usePalette } from "@/components/command-palette";
import { ConfirmProvider } from "@/components/confirm";
import {
  BoardIcon, CheckIcon, FolderIcon, GearIcon, HomeIcon, InboxIcon, LogOutIcon, LogoMark, MatchIcon, MemoryIcon, MenuIcon, MoonIcon,
  PlusIcon, SearchIcon, ShieldIcon, SparkIcon, SunIcon, UsersIcon, XIcon,
} from "@/components/icons";
import { useSession } from "@/components/session-provider";
import { Toaster } from "@/components/toaster";
import { Avatar, Button, Kbd, Notice, Spinner, cx } from "@/components/ui";
import { internalHref } from "@/lib/links";
import { useTheme } from "@/lib/theme";

const PUBLIC_PATHS = ["/login", "/signup"];
const ONBOARDING_PATHS = ["/welcome", "/account"];

type NavItem = { href: string; label: string; icon: React.ReactNode; permission?: string };
const NAV_GROUPS: { label: string; items: NavItem[] }[] = [
  { label: "Work", items: [
    { href: "/dashboard", label: "Home", icon: <HomeIcon /> },
    { href: "/inbox", label: "Inbox", icon: <InboxIcon />, permission: "promises.manage" },
    { href: "/projects", label: "Projects", icon: <FolderIcon /> },
    { href: "/tasks", label: "Tasks", icon: <BoardIcon /> },
  ] },
  { label: "Team", items: [
    { href: "/employees", label: "People", icon: <UsersIcon /> },
    { href: "/memory", label: "Memory", icon: <MemoryIcon /> },
  ] },
  { label: "Workspace", items: [
    { href: "/audit", label: "Audit log", icon: <ShieldIcon />, permission: "audit.view" },
    { href: "/settings", label: "Settings", icon: <GearIcon /> },
  ] },
];

function isActive(pathname: string | null, href: string) {
  if (pathname === null) return false;
  return pathname === href || pathname.startsWith(`${href}/`);
}

// ------------------------------------------------------------------ navigation
function Nav({ pathname, pill }: { pathname: string | null; pill: boolean }) {
  const { can } = useSession();
  return (
    <>
      {NAV_GROUPS.map((group) => {
        const items = group.items.filter((i) => !i.permission || can(i.permission));
        if (items.length === 0) return null;
        return (
          <div key={group.label} className="mb-5">
            <p className="px-3 pb-1.5 text-[11px] font-semibold uppercase tracking-wider text-fg-3">{group.label}</p>
            <div className="space-y-0.5">
              {items.map((item) => {
                const active = isActive(pathname, item.href);
                return (
                  <Link
                    key={item.href}
                    href={item.href}
                    aria-current={active ? "page" : undefined}
                    className={cx(
                      "group relative flex items-center gap-2.5 rounded-lg px-3 py-2 text-sm font-medium transition-colors duration-150",
                      "focus-visible:outline-2 focus-visible:outline-brand",
                      active ? "text-fg" : "text-fg-2 hover:bg-surface-3 hover:text-fg",
                    )}
                  >
                    {/* The highlight glides from the old item to the new one (a shared view transition). */}
                    {active && (
                      pill ? (
                        <ViewTransition name="nav-pill" share="morph" default="none">
                          <span className="absolute inset-0 rounded-lg bg-brand-soft ring-1 ring-inset ring-brand-line/60" aria-hidden="true" />
                        </ViewTransition>
                      ) : (
                        <span className="absolute inset-0 rounded-lg bg-brand-soft ring-1 ring-inset ring-brand-line/60" aria-hidden="true" />
                      )
                    )}
                    <span className={cx("relative transition-colors", active ? "text-brand-ink" : "text-fg-3 group-hover:text-fg-2")}>
                      {item.icon}
                    </span>
                    <span className="relative">{item.label}</span>
                  </Link>
                );
              })}
            </div>
          </div>
        );
      })}
    </>
  );
}

// usePathname() reads the URL, which isn't known while prerendering dynamic
// routes like /employees/[id]; Next.js requires a Suspense boundary for it.
function ActiveNav({ pill }: { pill: boolean }) {
  return <Nav pathname={usePathname()} pill={pill} />;
}

function SidebarContent({ pill, onNavigate }: { pill: boolean; onNavigate?: () => void }) {
  const { me } = useSession();
  return (
    <div className="flex h-full flex-col" onClick={(e) => {
      if (onNavigate && (e.target as HTMLElement).closest("a")) onNavigate();
    }}>
      <div className="px-4 pb-4 pt-5">
        <p className="truncate text-[15px] font-semibold tracking-tight text-fg" title={me?.organization.name}>{me?.organization.name}</p>
        <Link
          href="/settings/plan"
          className="mt-1 inline-flex items-center gap-1.5 rounded-full border border-line bg-surface-2 px-2 py-0.5 text-[11px] font-medium text-fg-3 transition-colors hover:border-brand-line hover:text-brand-ink"
        >
          <span className="h-1.5 w-1.5 rounded-full bg-ok" aria-hidden="true" />
          {me?.plan.name} plan
        </Link>
      </div>
      <nav className="flex-1 overflow-y-auto px-2.5" aria-label="Main">
        <Suspense fallback={<Nav pathname={null} pill={false} />}>
          <ActiveNav pill={pill} />
        </Suspense>
      </nav>
      <AccountCard />
    </div>
  );
}

function AccountCard() {
  const { session, logout } = useSession();
  const router = useRouter();
  if (!session) return null;
  return (
    <div className="flex items-center gap-1 border-t border-line p-2.5">
      <Link href="/account" className="flex min-w-0 flex-1 items-center gap-2.5 rounded-lg px-2 py-1.5 transition-colors hover:bg-surface-3 focus-visible:outline-2 focus-visible:outline-brand">
        <Avatar name={session.account.name} size="md" />
        <span className="min-w-0">
          <span className="block truncate text-sm font-medium text-fg">{session.account.name}</span>
          <span className="block truncate text-xs text-fg-3">{session.account.email}</span>
        </span>
      </Link>
      <button
        type="button"
        aria-label="Log out"
        title="Log out"
        onClick={async () => { await logout(); router.push("/login"); }}
        className="rounded-lg p-2 text-fg-3 transition-colors hover:bg-surface-3 hover:text-fg focus-visible:outline-2 focus-visible:outline-brand"
      >
        <LogOutIcon />
      </button>
    </div>
  );
}

// ------------------------------------------------------------------ workspace rail
function WorkspaceRail() {
  const { session, workspaceId, switchWorkspace } = useSession();
  const router = useRouter();
  const [busy, setBusy] = useState<number | null>(null);
  const go = async (id: number) => {
    if (id === workspaceId) return;
    setBusy(id);
    try {
      await switchWorkspace(id);
      router.push("/dashboard");
    } finally {
      setBusy(null);
    }
  };
  return (
    <div className="hidden w-[68px] shrink-0 flex-col items-center gap-2 border-r border-white/5 bg-[#0b0d14] py-4 md:sticky md:top-0 md:flex md:h-screen"
      aria-label="Your workspaces" role="navigation">
      <Link href="/" title="AgentAxis AI home page" aria-label="AgentAxis AI home page"
        className="mb-2 rounded-xl transition-transform hover:scale-105 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-indigo-300">
        <LogoMark className="h-9 w-9" gradientId="rail-logo" />
      </Link>
      <span className="mb-1 h-px w-8 bg-white/10" aria-hidden="true" />
      {session?.workspaces.map((w) => {
        const active = w.id === workspaceId;
        return (
          <div key={w.id} className="group relative flex w-full justify-center">
            <span
              aria-hidden="true"
              className={cx(
                "absolute left-0 top-1/2 w-1 -translate-y-1/2 rounded-r-full bg-white transition-all duration-200",
                active ? "h-8" : "h-0 group-hover:h-4",
              )}
            />
            <button
              type="button"
              onClick={() => go(w.id)}
              title={w.name}
              aria-label={`Open workspace ${w.name}`}
              aria-current={active ? "true" : undefined}
              disabled={busy !== null}
              className={cx(
                "relative transition-all duration-200 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-indigo-300",
                active ? "" : "opacity-70 hover:opacity-100",
              )}
            >
              <Avatar name={w.name} size="lg" shape="custom" className={cx("transition-[border-radius] duration-200", active ? "rounded-[14px] shadow-lg shadow-indigo-500/20" : "rounded-[20px] group-hover:rounded-[14px]")} />
              {busy === w.id && <span className="absolute inset-0 flex items-center justify-center rounded-[14px] bg-black/40 text-white"><Spinner /></span>}
            </button>
          </div>
        );
      })}
      <Link
        href="/welcome"
        title="Create or join a workspace"
        aria-label="Create or join a workspace"
        className="flex h-10 w-10 items-center justify-center rounded-[20px] border border-dashed border-white/20 text-slate-400 transition-all duration-200 hover:rounded-[14px] hover:border-emerald-400/60 hover:bg-emerald-400/10 hover:text-emerald-300 focus-visible:outline-2 focus-visible:outline-indigo-300"
      >
        <PlusIcon />
      </Link>
    </div>
  );
}

// ------------------------------------------------------------------ top bar
function ThemeToggle() {
  const { dark, setTheme } = useTheme();
  const label = dark ? "Switch to the light theme" : "Switch to the dark theme";
  return (
    <button
      type="button"
      onClick={() => setTheme(dark ? "light" : "dark")}
      aria-label={label}
      title={label}
      className="relative flex h-9 w-9 items-center justify-center overflow-hidden rounded-lg border border-line bg-surface text-fg-2 shadow-card transition-colors hover:text-fg focus-visible:outline-2 focus-visible:outline-brand"
    >
      <SunIcon className={cx("absolute h-4.5 w-4.5 transition-all duration-300", dark ? "rotate-90 scale-0 opacity-0" : "rotate-0 scale-100 opacity-100")} />
      <MoonIcon className={cx("absolute h-4.5 w-4.5 transition-all duration-300", dark ? "rotate-0 scale-100 opacity-100" : "-rotate-90 scale-0 opacity-0")} />
    </button>
  );
}

function TopBar({ onMenu }: { onMenu: () => void }) {
  const { me } = useSession();
  const { open } = usePalette();
  return (
    <header className="sticky top-0 z-30 flex h-14 items-center gap-3 border-b border-line bg-canvas/80 px-4 backdrop-blur-md sm:px-6 lg:px-10"
      style={{ viewTransitionName: "app-topbar" }}>
      <button type="button" onClick={onMenu} aria-label="Open the menu"
        className="-ml-1 rounded-lg p-2 text-fg-2 hover:bg-surface-3 focus-visible:outline-2 focus-visible:outline-brand md:hidden">
        <MenuIcon className="h-5 w-5" />
      </button>
      <button
        type="button"
        onClick={open}
        className="group flex h-9 min-w-0 flex-1 items-center gap-2.5 rounded-xl border border-line bg-surface px-3 text-sm text-fg-3 shadow-card transition-colors hover:border-line-strong hover:text-fg-2 focus-visible:outline-2 focus-visible:outline-brand sm:max-w-md"
      >
        <SearchIcon className="h-4 w-4 shrink-0" />
        <span className="truncate">Search or jump to…</span>
        <span className="ml-auto hidden items-center gap-1 sm:flex"><Kbd>Ctrl</Kbd><Kbd>K</Kbd></span>
      </button>
      <div className="ml-auto flex items-center gap-2">
        {me?.demo_ai_mode && (
          <span
            title={`AI features use built-in rules, not a language model. Reason: ${me.ai?.reason ?? "rules mode selected"}.`}
            className="hidden items-center gap-1.5 rounded-full border border-ai-line bg-ai-soft px-2.5 py-1 text-xs font-medium text-ai-ink sm:inline-flex"
          >
            <SparkIcon className="h-3.5 w-3.5" />
            Built-in AI rules
          </span>
        )}
        {me?.ai?.mode === "llm" && (
          <span
            title={`Client messages are read by ${me.ai.model} ${me.ai.active_provider === "gemini" ? "(Google, online)" : "on this computer"}. Code checks every answer and a person confirms every date.`}
            className="hidden items-center gap-1.5 rounded-full border border-ai-line bg-ai-soft px-2.5 py-1 text-xs font-medium text-ai-ink sm:inline-flex"
          >
            <SparkIcon className="h-3.5 w-3.5" />
            {me.ai.active_provider === "gemini" ? "Gemini AI" : "Local AI"}
          </span>
        )}
        <ThemeToggle />
      </div>
    </header>
  );
}

/** The menu on phones: the sidebar slides in as a native modal dialog (focus stays inside, Esc closes). */
function MobileMenu({ dialogRef }: { dialogRef: React.RefObject<HTMLDialogElement | null> }) {
  const pathname = usePathname();
  useEffect(() => {
    dialogRef.current?.close(); // a link was followed
  }, [pathname, dialogRef]);
  return (
    <dialog
      ref={dialogRef}
      aria-label="Menu"
      onClick={(e) => {
        if (e.target === dialogRef.current) dialogRef.current?.close();
      }}
      className="aa-dialog m-0 h-dvh max-h-none w-[300px] max-w-[85vw] border-r border-line bg-surface p-0 text-fg shadow-pop md:hidden"
    >
      <button type="button" onClick={() => dialogRef.current?.close()} aria-label="Close the menu"
        className="absolute right-3 top-4 z-10 rounded-lg p-1.5 text-fg-3 hover:bg-surface-3 hover:text-fg">
        <XIcon />
      </button>
      <SidebarContent pill={false} onNavigate={() => dialogRef.current?.close()} />
    </dialog>
  );
}

function Shell({ children }: { children: React.ReactNode }) {
  const menu = useRef<HTMLDialogElement>(null);
  return (
    <CommandPalette>
      <div className="flex min-h-screen">
        <WorkspaceRail />
        <aside className="hidden w-64 shrink-0 border-r border-line bg-surface/70 md:sticky md:top-0 md:block md:h-screen"
          style={{ viewTransitionName: "app-sidebar" }}>
          <SidebarContent pill />
        </aside>
        <Suspense fallback={null}>
          <MobileMenu dialogRef={menu} />
        </Suspense>
        <div className="flex min-w-0 flex-1 flex-col">
          <TopBar onMenu={() => menu.current?.showModal()} />
          <main className="flex-1 px-4 py-6 sm:px-6 lg:px-10 lg:py-8">{children}</main>
        </div>
      </div>
    </CommandPalette>
  );
}

// ------------------------------------------------------------------ log in, sign up, welcome
const STORY = [
  { icon: <MatchIcon className="h-4.5 w-4.5" />, text: "Suggests the best free person for every task, and explains why." },
  { icon: <CheckIcon className="h-4.5 w-4.5" />, text: "A reviewer accepts the work; lessons are saved for next time." },
  { icon: <ShieldIcon className="h-4.5 w-4.5" />, text: "Each workspace is private; roles decide who sees and does what." },
];

function AuthFrame({ children }: { children: React.ReactNode }) {
  return (
    <div className="grid min-h-screen lg:grid-cols-[minmax(0,1.05fr)_minmax(0,1fr)]">
      <aside className="relative hidden flex-col justify-between overflow-hidden bg-slate-950 p-10 text-slate-300 lg:flex">
        <div className="aa-grid pointer-events-none absolute inset-0" aria-hidden="true" />
        <div className="aa-blob pointer-events-none absolute -left-24 -top-24 h-96 w-96 rounded-full bg-indigo-600/30 blur-3xl" aria-hidden="true" />
        <div className="aa-blob aa-blob-slow pointer-events-none absolute -bottom-32 right-0 h-[28rem] w-[28rem] rounded-full bg-violet-600/25 blur-3xl" aria-hidden="true" />
        <Link href="/" className="relative flex w-fit items-center gap-2.5 rounded-lg text-white focus-visible:outline-2 focus-visible:outline-indigo-300">
          <LogoMark className="h-9 w-9" gradientId="auth-logo" />
          <span className="text-lg font-semibold tracking-tight">AgentAxis AI</span>
        </Link>
        <div className="relative max-w-md">
          <h2 className="text-4xl font-semibold leading-tight tracking-tight text-white">
            Promises kept. <span className="aa-text-gradient">Work matched.</span> Nothing lost.
          </h2>
          <ul className="mt-8 space-y-4">
            {STORY.map((s, i) => (
              <li key={s.text} className="aa-fade-up flex items-start gap-3" style={{ animationDelay: `${150 + i * 120}ms` }}>
                <span className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg border border-white/10 bg-white/5 text-indigo-300">{s.icon}</span>
                <span className="pt-1.5 text-sm leading-relaxed">{s.text}</span>
              </li>
            ))}
          </ul>
        </div>
        <p className="relative text-xs text-slate-500">Free to start · Built for agencies in Bangladesh</p>
      </aside>
      <div className="flex flex-col items-center justify-center bg-canvas px-4 py-10">
        <Link href="/" className="mb-8 flex items-center gap-2.5 text-fg lg:hidden">
          <LogoMark className="h-8 w-8" gradientId="auth-logo-small" />
          <span className="text-lg font-semibold tracking-tight">AgentAxis AI</span>
        </Link>
        <div className="aa-rise w-full max-w-md">{children}</div>
      </div>
    </div>
  );
}

/** The card the log-in, sign-up and welcome forms sit in. */
export function AuthCard({ title, subtitle, children }: { title: string; subtitle?: React.ReactNode; children: React.ReactNode }) {
  return (
    <div className="rounded-2xl border border-line bg-surface p-7 shadow-lift">
      <h1 className="text-xl font-semibold tracking-tight text-fg">{title}</h1>
      {subtitle && <p className="mt-1.5 text-sm leading-relaxed text-fg-3">{subtitle}</p>}
      <div className="mt-6">{children}</div>
    </div>
  );
}

function Splash({ label = "Loading your workspace…" }: { label?: string }) {
  return (
    <div role="status" className="flex min-h-screen flex-col items-center justify-center gap-4 bg-canvas">
      <span className="aa-pulse rounded-xl"><LogoMark className="h-11 w-11" gradientId="splash-logo" /></span>
      <p className="text-sm text-fg-3">{label}</p>
    </div>
  );
}

function Gate({ children }: { children: React.ReactNode }) {
  const { status, error, refresh } = useSession();
  const pathname = usePathname();
  const router = useRouter();
  // where to go after logging in (set when a signed-out visit was sent to /login)
  const next = internalHref(useSearchParams().get("next"));
  const isPublic = PUBLIC_PATHS.includes(pathname);
  const isOnboarding = ONBOARDING_PATHS.includes(pathname);

  useEffect(() => {
    if (status === "anonymous" && !isPublic) {
      router.replace(pathname ? `/login?next=${encodeURIComponent(pathname)}` : "/login");
    } else if (status === "no-workspace" && !isPublic && !isOnboarding) {
      router.replace("/welcome");
    } else if ((status === "ready" || status === "no-workspace") && isPublic) {
      router.replace(status === "ready" ? (next ?? "/dashboard") : "/welcome");
    }
  }, [status, isPublic, isOnboarding, pathname, next, router]);

  if (status === "offline") {
    return (
      <AuthFrame>
        <Notice tone="bad" title="Can't reach the AgentAxis server">
          <p>{error}</p>
          <Button variant="secondary" size="sm" onClick={() => void refresh()} className="mt-3">Try again</Button>
        </Notice>
      </AuthFrame>
    );
  }
  if (isPublic || (isOnboarding && status === "no-workspace")) {
    return status === "loading" ? <Splash label="Loading…" /> : <AuthFrame>{children}</AuthFrame>;
  }
  if (status !== "ready") return <Splash />;
  return <Shell>{children}</Shell>;
}

export function AppShell({ children }: { children: React.ReactNode }) {
  // usePathname() and useSearchParams() inside Gate need a Suspense boundary while prerendering.
  return (
    <Toaster>
      <ConfirmProvider>
        <Suspense fallback={<Splash label="Loading…" />}>
          <Gate>{children}</Gate>
        </Suspense>
      </ConfirmProvider>
    </Toaster>
  );
}
