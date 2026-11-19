"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { Suspense, useRef } from "react";

import { Icon, type IconName } from "@/components/icon";
import { useSession } from "@/components/session-provider";
import { ThemeControl } from "@/components/theme-control";
import { Badge } from "@/components/ui";
import { setMotionPaused, useMotionMode } from "@/lib/motion";
import type { DemoUserKey } from "@/lib/types";

type NavItem = { href: string; label: string; icon: IconName };

const WORK: NavItem[] = [
  { href: "/", label: "Overview", icon: "dashboard" },
  { href: "/projects", label: "Projects", icon: "projects" },
  { href: "/tasks", label: "Task board", icon: "tasks" },
];

const TEAM: NavItem[] = [
  { href: "/employees", label: "Employees", icon: "people" },
  { href: "/agents", label: "AI agents", icon: "agent" },
];

const RECORDS: NavItem[] = [
  { href: "/evaluations", label: "Evaluations", icon: "evaluation" },
  { href: "/memory", label: "Memory", icon: "memory" },
];

const AUDIT: NavItem = { href: "/audit", label: "Audit log", icon: "audit" };

function NavGroups({ pathname, isManager, onNavigate }: { pathname: string | null; isManager: boolean; onNavigate: () => void }) {
  const groups = [
    { label: "Workspace", items: WORK },
    { label: "Workforce", items: TEAM },
    { label: "Records", items: isManager ? [...RECORDS, AUDIT] : RECORDS },
  ];

  return (
    <nav aria-label="Workspace" className="shell-nav">
      {groups.map((group) => (
        <div className="nav-group" key={group.label}>
          <p>{group.label}</p>
          {group.items.map(({ href, label, icon }) => {
            const active = pathname === href || (href !== "/" && !!pathname?.startsWith(`${href}/`));
            return (
              <Link key={href} href={href} aria-current={active ? "page" : undefined} onClick={onNavigate}>
                <Icon name={icon} />
                <span>{label}</span>
              </Link>
            );
          })}
        </div>
      ))}
    </nav>
  );
}

function ActiveNav(props: { isManager: boolean; onNavigate: () => void }) {
  return <NavGroups {...props} pathname={usePathname()} />;
}

function Brand({ onNavigate }: { onNavigate: () => void }) {
  return (
    <Link href="/" className="shell-brand" onClick={onNavigate}>
      <span className="brand-mark" aria-hidden="true"><i /><i /><i /></span>
      <span>WorkForce<span>OS</span></span>
    </Link>
  );
}

function MotionControl() {
  const mode = useMotionMode();
  const label = mode === "reduced" ? "Animations reduced by device settings"
    : mode === "paused" ? "Resume animations" : "Pause animations";
  return (
    <button type="button" className="shell-icon-button motion-control" title={label}
      aria-label={label} disabled={mode === "reduced"} onClick={() => setMotionPaused(mode === "full")}>
      <Icon name={mode === "full" ? "pause" : "play"} size={15} />
    </button>
  );
}

export function AppShell({ children }: { children: React.ReactNode }) {
  const { demoUser, setDemoUser, me, error } = useSession();
  const isManager = me?.user.role === "manager";
  const drawer = useRef<HTMLDialogElement>(null);
  const closeDrawer = () => drawer.current?.close();
  const navProps = { isManager, onNavigate: closeDrawer };
  const organization = me?.organization.name ?? "WorkForceOS";
  const initials = me?.user.name.split(/\s+/).slice(0, 2).map((word) => word[0]).join("") ?? "WF";

  const sidebar = (
    <>
      <Brand onNavigate={closeDrawer} />
      <Suspense fallback={<NavGroups pathname={null} {...navProps} />}>
        <ActiveNav {...navProps} />
      </Suspense>
      <div className="shell-profile">
        <span className="shell-avatar" aria-hidden="true">{initials}</span>
        <div>
          <strong>{me?.user.name ?? "Demo workspace"}</strong>
          {me && <small>{me.user.role === "manager" ? "Demo manager" : "Demo employee"}</small>}
        </div>
      </div>
    </>
  );

  return (
    <div className="workspace-shell">
      <a className="skip-link" href="#main-content">Skip to main content</a>
      <aside className="shell-sidebar">{sidebar}</aside>

      <dialog ref={drawer} className="shell-drawer" aria-label="Workspace navigation">
        <button type="button" className="shell-icon-button drawer-close" aria-label="Close navigation" onClick={closeDrawer}>
          <Icon name="close" />
        </button>
        {sidebar}
      </dialog>

      <div className="shell-main">
        <header className="shell-bar">
          <div className="shell-context">
            <button type="button" className="shell-icon-button mobile-menu" aria-label="Open navigation" onClick={() => drawer.current?.showModal()}>
              <Icon name="menu" />
            </button>
            <strong title={organization}>{organization}</strong>
            {me?.demo_ai_mode && <Badge tone="violet" title={me.ai?.reason ?? "Template-based demo"}>Demo AI</Badge>}
          </div>
          <div className="shell-controls">
            <MotionControl />
            <ThemeControl />
            <label className="shell-select shell-role">
              <Icon name="people" size={16} />
              <select value={demoUser} onChange={(event) => setDemoUser(event.target.value as DemoUserKey)} aria-label="Demo user">
                <option value="manager">Manager</option>
                <option value="employee">Employee</option>
              </select>
              <Icon name="chevron" size={13} />
            </label>
          </div>
        </header>
        <main id="main-content" className="workspace-main">
          {error && <p className="mb-4 rounded-lg border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-800" role="alert">{error}</p>}
          {children}
        </main>
      </div>
    </div>
  );
}
