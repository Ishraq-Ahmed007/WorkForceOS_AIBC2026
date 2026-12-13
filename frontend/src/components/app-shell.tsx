"use client";

// The frame around every page.
//  * /login and /signup: a simple centred card, no navigation.
//  * /welcome: create or join a workspace (logged in, no workspace needed).
//  * everything else: needs a workspace. Slack-like layout: a rail of the
//    account's workspaces, the workspace's navigation, and the page.

import Link from "next/link";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { Suspense, useEffect, useState } from "react";

import { useSession } from "@/components/session-provider";
import { Badge, cx } from "@/components/ui";
import { internalHref } from "@/lib/links";

const PUBLIC_PATHS = ["/login", "/signup"];
const ONBOARDING_PATHS = ["/welcome", "/account"];

type NavItem = { href: string; label: string; permission?: string };
const NAV_GROUPS: { label: string; items: NavItem[] }[] = [
  { label: "Work", items: [
    { href: "/", label: "Home" },
    { href: "/projects", label: "Projects" },
    { href: "/tasks", label: "Tasks" },
  ] },
  { label: "Team", items: [
    { href: "/employees", label: "People" },
    { href: "/agents", label: "AI agents" },
  ] },
  { label: "Knowledge", items: [
    { href: "/memory", label: "Memory" },
    { href: "/evaluations", label: "Evaluations" },
  ] },
  { label: "Workspace", items: [
    { href: "/audit", label: "Audit log", permission: "audit.view" },
    { href: "/settings", label: "Settings" },
  ] },
];

function isActive(pathname: string | null, href: string) {
  if (pathname === null) return false;
  return href === "/" ? pathname === "/" : pathname === href || pathname.startsWith(`${href}/`);
}

function initials(name: string) {
  return name.split(/\s+/).filter(Boolean).slice(0, 2).map((w) => w[0]?.toUpperCase()).join("") || "?";
}

function Nav({ pathname }: { pathname: string | null }) {
  const { can } = useSession();
  return (
    <>
      {NAV_GROUPS.map((group) => {
        const items = group.items.filter((i) => !i.permission || can(i.permission));
        if (items.length === 0) return null;
        return (
          <div key={group.label} className="md:mb-4">
            <p className="hidden px-3 pb-1 text-[11px] font-semibold uppercase tracking-wider text-slate-500 md:block">
              {group.label}
            </p>
            <div className="flex gap-1 md:flex-col">
              {items.map((item) => (
                <Link
                  key={item.href}
                  href={item.href}
                  className={cx(
                    "whitespace-nowrap rounded-lg px-3 py-1.5 text-sm font-medium",
                    isActive(pathname, item.href) ? "bg-slate-700 text-white" : "hover:bg-slate-800 hover:text-white",
                  )}
                >
                  {item.label}
                </Link>
              ))}
            </div>
          </div>
        );
      })}
    </>
  );
}

// usePathname() reads the URL, which isn't known while prerendering dynamic
// routes like /employees/[id]; Next.js requires a Suspense boundary for it.
function ActiveNav() {
  return <Nav pathname={usePathname()} />;
}

function WorkspaceRail() {
  const { session, workspaceId, switchWorkspace } = useSession();
  const router = useRouter();
  const [busy, setBusy] = useState<number | null>(null);
  const go = async (id: number) => {
    if (id === workspaceId) return;
    setBusy(id);
    try {
      await switchWorkspace(id);
      router.push("/");
    } finally {
      setBusy(null);
    }
  };
  return (
    <div className="hidden w-16 shrink-0 flex-col items-center gap-2 bg-slate-950 py-4 md:flex" aria-label="Your workspaces">
      {session?.workspaces.map((w) => (
        <button
          key={w.id}
          type="button"
          onClick={() => go(w.id)}
          title={w.name}
          aria-label={`Open workspace ${w.name}`}
          aria-current={w.id === workspaceId ? "true" : undefined}
          disabled={busy !== null}
          className={cx(
            "flex h-10 w-10 items-center justify-center rounded-xl text-sm font-semibold transition",
            w.id === workspaceId ? "bg-indigo-500 text-white ring-2 ring-white/70" : "bg-slate-800 text-slate-200 hover:rounded-2xl hover:bg-indigo-600",
          )}
        >
          {busy === w.id ? "…" : initials(w.name)}
        </button>
      ))}
      <Link
        href="/welcome"
        title="Create or join a workspace"
        aria-label="Create or join a workspace"
        className="flex h-10 w-10 items-center justify-center rounded-xl border border-dashed border-slate-600 text-lg text-slate-400 hover:border-indigo-400 hover:text-white"
      >
        +
      </Link>
    </div>
  );
}

function AccountMenu() {
  const { session, logout } = useSession();
  const router = useRouter();
  if (!session) return null;
  return (
    <div className="hidden border-t border-slate-800 px-3 py-3 md:block">
      <Link href="/account" className="block rounded-lg px-2 py-1.5 hover:bg-slate-800">
        <p className="truncate text-sm font-medium text-white">{session.account.name}</p>
        <p className="truncate text-xs text-slate-400">{session.account.email}</p>
      </Link>
      <button
        type="button"
        onClick={async () => { await logout(); router.push("/login"); }}
        className="mt-1 w-full rounded-lg px-2 py-1.5 text-left text-xs text-slate-400 hover:bg-slate-800 hover:text-white"
      >
        Log out
      </button>
    </div>
  );
}

function CenteredFrame({ children }: { children: React.ReactNode }) {
  return (
    <div className="flex min-h-screen flex-col items-center justify-center bg-slate-100 px-4 py-10">
      <Link href="/" className="mb-6 text-center">
        <p className="text-2xl font-semibold tracking-tight text-slate-900">AgentAxis AI</p>
        <p className="text-sm text-slate-500">People and AI agents, working as one team</p>
      </Link>
      <div className="w-full max-w-md">{children}</div>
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
      router.replace(pathname && pathname !== "/" ? `/login?next=${encodeURIComponent(pathname)}` : "/login");
    } else if (status === "no-workspace" && !isPublic && !isOnboarding) {
      router.replace("/welcome");
    } else if ((status === "ready" || status === "no-workspace") && isPublic) {
      router.replace(status === "ready" ? (next ?? "/") : "/welcome");
    }
  }, [status, isPublic, isOnboarding, pathname, next, router]);

  if (status === "offline") {
    return (
      <CenteredFrame>
        <div className="rounded-xl border border-rose-200 bg-white p-6 text-sm text-rose-800 shadow-sm">
          <p className="font-medium">Can&apos;t reach the AgentAxis server</p>
          <p className="mt-1 text-rose-700">{error}</p>
          <button type="button" onClick={() => void refresh()} className="mt-3 rounded-lg bg-rose-600 px-3 py-1.5 text-white">
            Try again
          </button>
        </div>
      </CenteredFrame>
    );
  }
  if (isPublic || (isOnboarding && status === "no-workspace")) {
    return status === "loading" ? <CenteredFrame><p className="text-center text-sm text-slate-500">Loading…</p></CenteredFrame>
      : <CenteredFrame>{children}</CenteredFrame>;
  }
  if (status !== "ready") {
    return <CenteredFrame><p className="text-center text-sm text-slate-500">Loading…</p></CenteredFrame>;
  }
  return <Shell>{children}</Shell>;
}

function Shell({ children }: { children: React.ReactNode }) {
  const { me } = useSession();
  return (
    <div className="flex min-h-screen flex-col md:flex-row">
      <WorkspaceRail />
      <aside className="flex flex-col border-b border-slate-800 bg-slate-900 text-slate-300 md:w-60 md:shrink-0 md:border-b-0">
        <div className="px-5 py-4">
          <p className="truncate text-base font-semibold text-white" title={me?.organization.name}>{me?.organization.name}</p>
          <p className="text-xs text-slate-400">
            AgentAxis AI · <Link href="/settings/plan" className="hover:text-white">{me?.plan.name} plan</Link>
          </p>
        </div>
        <nav className="flex flex-1 gap-1 overflow-x-auto px-3 pb-3 md:flex-col md:gap-0" aria-label="Main">
          <Suspense fallback={<Nav pathname={null} />}>
            <ActiveNav />
          </Suspense>
        </nav>
        <AccountMenu />
      </aside>

      <div className="flex min-w-0 flex-1 flex-col">
        <header className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-200 bg-white px-4 py-3 md:px-8">
          <p className="truncate text-sm text-slate-600">
            Signed in as <span className="font-medium text-slate-800">{me?.user.name}</span>
            {me?.user.is_owner && <span className="text-slate-400"> · owner</span>}
          </p>
          {me?.demo_ai_mode && (
            <Badge tone="violet" title={`AI features use built-in rules and templates, not a language model. Reason: ${me.ai?.reason ?? "rules mode selected"}.`}>
              Built-in AI rules
            </Badge>
          )}
        </header>
        <main className="flex-1 px-4 py-6 md:px-8">{children}</main>
      </div>
    </div>
  );
}

export function AppShell({ children }: { children: React.ReactNode }) {
  // usePathname() and useSearchParams() inside Gate need a Suspense boundary while prerendering.
  return (
    <Suspense fallback={<CenteredFrame><p className="text-center text-sm text-slate-500">Loading…</p></CenteredFrame>}>
      <Gate>{children}</Gate>
    </Suspense>
  );
}
