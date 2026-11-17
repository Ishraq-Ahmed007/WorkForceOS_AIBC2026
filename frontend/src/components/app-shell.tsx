"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { Suspense } from "react";

import { useSession } from "@/components/session-provider";
import { Badge, cx } from "@/components/ui";
import type { DemoUserKey } from "@/lib/types";

const NAV = [
  { href: "/", label: "Dashboard" },
  { href: "/projects", label: "Projects" },
  { href: "/tasks", label: "Tasks" },
  { href: "/evaluations", label: "Evaluations" },
  { href: "/memory", label: "Memory" },
  { href: "/employees", label: "Employees" },
  { href: "/agents", label: "AI Agents" },
];

// Not built yet; shown greyed out so the roadmap is visible.
const COMING = ["Audit log"];

function isActive(pathname: string | null, href: string) {
  if (pathname === null) return false;
  return href === "/" ? pathname === "/" : pathname.startsWith(href);
}

function NavLinks({ pathname }: { pathname: string | null }) {
  return NAV.map((item) => (
    <Link
      key={item.href}
      href={item.href}
      className={cx(
        "whitespace-nowrap rounded-lg px-3 py-2 text-sm font-medium",
        isActive(pathname, item.href) ? "bg-slate-800 text-white" : "hover:bg-slate-800/60 hover:text-white",
      )}
    >
      {item.label}
    </Link>
  ));
}

// usePathname() reads the URL, which isn't known while prerendering dynamic
// routes like /employees/[id]; Next.js requires a Suspense boundary for it.
function ActiveNavLinks() {
  return <NavLinks pathname={usePathname()} />;
}

export function AppShell({ children }: { children: React.ReactNode }) {
  const { demoUser, setDemoUser, me, error } = useSession();

  return (
    <div className="flex min-h-screen flex-col md:flex-row">
      <aside className="border-b border-slate-200 bg-slate-900 text-slate-300 md:w-60 md:shrink-0 md:border-b-0 md:border-r">
        <div className="px-5 py-5">
          <p className="text-lg font-semibold text-white">WorkforceOS</p>
          <p className="text-xs text-slate-400">Human + AI workforce</p>
        </div>
        <nav className="flex gap-1 overflow-x-auto px-3 pb-3 md:flex-col md:pb-0" aria-label="Main">
          <Suspense fallback={<NavLinks pathname={null} />}>
            <ActiveNavLinks />
          </Suspense>
          <div className="mt-4 hidden md:block">
            <p className="px-3 pb-1 text-[11px] font-semibold uppercase tracking-wider text-slate-500">Coming next</p>
            {COMING.map((label) => (
              <span key={label} className="block cursor-not-allowed px-3 py-1.5 text-sm text-slate-500">
                {label}
              </span>
            ))}
          </div>
        </nav>
      </aside>

      <div className="flex min-w-0 flex-1 flex-col">
        <header className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-200 bg-white px-4 py-3 md:px-8">
          <div className="flex min-w-0 items-center gap-3">
            <p className="truncate text-sm font-semibold text-slate-800">{me?.organization.name ?? "…"}</p>
            {me?.demo_ai_mode && (
              <Badge
                tone="violet"
                title={`Rule/template-based output, not a language model. Reason: ${me.ai?.reason ?? "demo mode selected"}.`}
              >
                Demo AI mode
              </Badge>
            )}
          </div>
          <label className="flex items-center gap-2 text-sm text-slate-600">
            <span className="hidden sm:inline">Viewing as</span>
            <select
              value={demoUser}
              onChange={(e) => setDemoUser(e.target.value as DemoUserKey)}
              className="rounded-lg border border-slate-300 bg-white px-2 py-1.5 text-sm font-medium text-slate-800"
              aria-label="Demo user"
            >
              <option value="manager">Manager: Elena Petrova</option>
              <option value="employee">Employee: Aisha Okonkwo</option>
            </select>
          </label>
        </header>

        <main className="flex-1 px-4 py-6 md:px-8">
          {error && (
            <div className="mb-4 rounded-lg border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-800">{error}</div>
          )}
          {children}
        </main>

        <footer className="border-t border-slate-200 px-4 py-3 text-xs text-slate-400 md:px-8">
          Demo security only. The user switcher is not production authentication.
        </footer>
      </div>
    </div>
  );
}
