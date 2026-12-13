"use client";

// The landing page's top bar and its call-to-action buttons. The buttons depend on
// whether the visitor is logged in: "Open <workspace>" for members, "Get started"
// and "Log in" for everyone else. Until the login check finishes they keep their
// space but stay hidden, so nothing jumps.

import Link from "next/link";
import { useEffect, useState } from "react";

import { useSession } from "@/components/session-provider";
import { cx } from "@/components/ui";

import { ArrowIcon, LogoMark } from "./icons";

export const primaryButton = cx(
  "group inline-flex items-center justify-center gap-2 rounded-full bg-white px-5 py-2.5 text-sm font-semibold text-slate-950",
  "shadow-[0_0_0_1px_rgb(255_255_255/0.1),0_10px_30px_-8px_rgb(129_140_248/0.7)] transition duration-200",
  "hover:bg-indigo-50 hover:shadow-[0_0_0_1px_rgb(255_255_255/0.2),0_14px_40px_-8px_rgb(129_140_248/0.9)]",
  "focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-indigo-300 active:scale-[0.98]",
);
export const secondaryButton = cx(
  "inline-flex items-center justify-center gap-2 rounded-full border border-white/15 bg-white/5 px-5 py-2.5 text-sm font-semibold text-white",
  "backdrop-blur transition duration-200 hover:border-white/30 hover:bg-white/10",
  "focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-indigo-300 active:scale-[0.98]",
);

type Entry =
  | { kind: "loading" | "guest" }
  | { kind: "member"; href: string; label: string };

function useEntry(): Entry {
  const { status, me } = useSession();
  if (status === "loading") return { kind: "loading" };
  if (status === "ready") return { kind: "member", href: "/dashboard", label: me ? `Open ${me.organization.name}` : "Open your workspace" };
  if (status === "no-workspace") return { kind: "member", href: "/welcome", label: "Finish setting up" };
  return { kind: "guest" }; // logged out, or the server can't be reached (the login page explains)
}

function Arrow() {
  return <ArrowIcon className="h-4 w-4 transition-transform duration-200 group-hover:translate-x-0.5" />;
}

/** The two buttons under the headline. */
export function HeroActions({ secondaryHref = "#how", secondaryLabel = "See how it works" }: { secondaryHref?: string; secondaryLabel?: string }) {
  const entry = useEntry();
  if (entry.kind === "member") {
    return (
      <div className="flex flex-wrap items-center gap-3">
        <Link href={entry.href} className={primaryButton}>{entry.label} <Arrow /></Link>
        <a href={secondaryHref} className={secondaryButton}>{secondaryLabel}</a>
      </div>
    );
  }
  return (
    <div className={cx("flex flex-wrap items-center gap-3 transition-opacity duration-300", entry.kind === "loading" && "invisible opacity-0")}
      aria-hidden={entry.kind === "loading" || undefined}>
      <Link href="/signup" className={primaryButton}>Create your free workspace <Arrow /></Link>
      <Link href="/login" className={secondaryButton}>Log in</Link>
    </div>
  );
}

/** One button for the closing call to action. */
export function CtaAction() {
  const entry = useEntry();
  if (entry.kind === "member") return <Link href={entry.href} className={primaryButton}>{entry.label} <Arrow /></Link>;
  return (
    <Link href="/signup" className={cx(primaryButton, entry.kind === "loading" && "invisible")} aria-hidden={entry.kind === "loading" || undefined}>
      Start free <Arrow />
    </Link>
  );
}

const LINKS = [
  { href: "#features", label: "Features" },
  { href: "#how", label: "How it works" },
  { href: "#pricing", label: "Pricing" },
];

export function SiteNav() {
  const entry = useEntry();
  const [scrolled, setScrolled] = useState(false);

  useEffect(() => {
    const onScroll = () => setScrolled(window.scrollY > 8);
    window.addEventListener("scroll", onScroll, { passive: true });
    return () => window.removeEventListener("scroll", onScroll);
  }, []);

  return (
    <header
      className={cx(
        "fixed inset-x-0 top-0 z-50 transition-all duration-300",
        scrolled ? "border-b border-white/10 bg-slate-950/75 backdrop-blur-xl" : "border-b border-transparent",
      )}
    >
      <nav className="mx-auto flex h-16 max-w-6xl items-center justify-between gap-6 px-5" aria-label="Main">
        <Link href="/" className="flex items-center gap-2.5 rounded-lg focus-visible:outline-2 focus-visible:outline-indigo-300">
          <LogoMark gradientId="aa-logo-nav" />
          <span className="text-[15px] font-semibold tracking-tight text-white">AgentAxis <span className="text-indigo-300">AI</span></span>
        </Link>
        <div className="hidden items-center gap-1 md:flex">
          {LINKS.map((l) => (
            <a key={l.href} href={l.href} className="rounded-full px-3.5 py-1.5 text-sm text-slate-300 transition hover:bg-white/5 hover:text-white">
              {l.label}
            </a>
          ))}
        </div>
        {entry.kind === "member" ? (
          <Link href={entry.href} className={cx(primaryButton, "px-4 py-2")}>{entry.label.length > 28 ? "Open workspace" : entry.label} <Arrow /></Link>
        ) : (
          <div className={cx("flex items-center gap-2", entry.kind === "loading" && "invisible")} aria-hidden={entry.kind === "loading" || undefined}>
            <Link href="/login" className="rounded-full px-3.5 py-2 text-sm font-medium text-slate-200 transition hover:text-white">Log in</Link>
            <Link href="/signup" className={cx(primaryButton, "px-4 py-2")}>Get started</Link>
          </div>
        )}
      </nav>
    </header>
  );
}
