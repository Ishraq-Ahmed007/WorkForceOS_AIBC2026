"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { Suspense, ViewTransition } from "react";

import { cx } from "@/components/ui";

const TABS = [
  { href: "/settings", label: "Workspace" },
  { href: "/settings/members", label: "Members & invites" },
  { href: "/settings/roles", label: "Roles" },
  { href: "/settings/plan", label: "Plan" },
];

function Tabs({ pathname }: { pathname: string | null }) {
  return (
    <nav className="mb-7 flex gap-1 overflow-x-auto border-b border-line" aria-label="Settings">
      {TABS.map((t) => {
        const active = pathname === t.href;
        return (
          <Link
            key={t.href}
            href={t.href}
            aria-current={active ? "page" : undefined}
            className={cx(
              "relative whitespace-nowrap rounded-t-lg px-3 pb-2.5 pt-2 text-sm font-medium transition-colors",
              "focus-visible:outline-2 focus-visible:outline-brand",
              active ? "text-fg" : "text-fg-3 hover:text-fg",
            )}
          >
            {t.label}
            {/* The underline glides to the chosen tab (a shared view transition). */}
            {active && (
              <ViewTransition name="settings-tab" share="morph" default="none">
                <span className="absolute inset-x-2 -bottom-px h-0.5 rounded-full bg-brand" aria-hidden="true" />
              </ViewTransition>
            )}
          </Link>
        );
      })}
    </nav>
  );
}

function ActiveTabs() {
  return <Tabs pathname={usePathname()} />;
}

export function SettingsNav() {
  return (
    <Suspense fallback={<Tabs pathname={null} />}>
      <ActiveTabs />
    </Suspense>
  );
}
