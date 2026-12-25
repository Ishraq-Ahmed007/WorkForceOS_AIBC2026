"use client";

// The command palette: press Ctrl+K (⌘K on a Mac) or "/" anywhere in the app, type, press Enter.
// It goes to any page, project or person, and runs common actions (new project, switch
// workspace, theme, log out). Only what the member may do is listed.
// Shortcuts without the palette: G then H/I/P/T/E/M/S/A jumps to Home/Inbox/Projects/Tasks/People/
// Memory/Settings/Audit log.

import { useRouter } from "next/navigation";
import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState } from "react";

import {
  BoardIcon, CornerDownLeftIcon, FolderIcon, GearIcon, HomeIcon, InboxIcon, KeyIcon, LogOutIcon, MemoryIcon, MonitorIcon,
  MoonIcon, PlusIcon, SearchIcon, ShieldIcon, SunIcon, UserIcon, UsersIcon,
} from "@/components/icons";
import { useSession } from "@/components/session-provider";
import { useToast } from "@/components/toaster";
import { Avatar, Kbd, cx } from "@/components/ui";
import { useTheme } from "@/lib/theme";
import type { EmployeeSummary, ProjectSummary } from "@/lib/types";
import { useApi } from "@/lib/use-api";

interface Command {
  id: string;
  group: string;
  label: string;
  hint?: string;
  keywords?: string;
  icon: React.ReactNode;
  shortcut?: string;
  run: () => void | Promise<void>;
}

/** Pages reachable with "G then <key>"; also the "Go to" group of the palette. */
export const GO_TO: { key: string; href: string; label: string; icon: React.ReactNode; permission?: string; keywords?: string }[] = [
  { key: "h", href: "/dashboard", label: "Home", icon: <HomeIcon />, keywords: "dashboard overview" },
  { key: "i", href: "/inbox", label: "Inbox", icon: <InboxIcon />, permission: "promises.manage", keywords: "promisedesk client message commitments" },
  { key: "p", href: "/projects", label: "Projects", icon: <FolderIcon /> },
  { key: "t", href: "/tasks", label: "Tasks", icon: <BoardIcon />, keywords: "board work" },
  { key: "e", href: "/employees", label: "People", icon: <UsersIcon />, keywords: "employees team skills" },
  { key: "m", href: "/memory", label: "Memory", icon: <MemoryIcon />, keywords: "lessons knowledge" },
  { key: "a", href: "/audit", label: "Audit log", icon: <ShieldIcon />, permission: "audit.view", keywords: "history security" },
  { key: "s", href: "/settings", label: "Settings", icon: <GearIcon />, keywords: "workspace" },
];

const PaletteContext = createContext<{ open: () => void }>({ open: () => {} });

export function usePalette() {
  return useContext(PaletteContext);
}

function isTyping(target: EventTarget | null) {
  const el = target as HTMLElement | null;
  if (!el) return false;
  return el.isContentEditable || ["INPUT", "TEXTAREA", "SELECT"].includes(el.tagName);
}

function score(command: Command, query: string) {
  if (!query) return 1;
  const label = command.label.toLowerCase();
  const text = `${label} ${command.keywords ?? ""} ${command.hint ?? ""}`.toLowerCase();
  if (label.startsWith(query)) return 4;
  if (label.split(/\s+/).some((w) => w.startsWith(query))) return 3;
  if (text.includes(query)) return 2;
  return query.split(/\s+/).every((part) => text.includes(part)) ? 1 : 0;
}

export function CommandPalette({ children }: { children: React.ReactNode }) {
  const router = useRouter();
  const toast = useToast();
  const { me, session, workspaceId, can, switchWorkspace, logout } = useSession();
  const { dark, setTheme } = useTheme();
  const dialog = useRef<HTMLDialogElement>(null);
  const input = useRef<HTMLInputElement>(null);
  const list = useRef<HTMLDivElement>(null);
  const [isOpen, setIsOpen] = useState(false);
  const [query, setQuery] = useState("");
  const [active, setActive] = useState(0);
  // Projects and people are fetched the first time the palette opens, then refreshed on each open.
  const [wanted, setWanted] = useState(false);
  const fetched = useRef(false);
  const projects = useApi<ProjectSummary[]>(wanted ? "/api/projects" : null);
  const people = useApi<EmployeeSummary[]>(wanted ? "/api/employees" : null);
  const { reload: reloadProjects } = projects;
  const { reload: reloadPeople } = people;

  const open = useCallback(() => {
    if (dialog.current?.open) return;
    setQuery("");
    setActive(0);
    setIsOpen(true);
    if (fetched.current) {
      reloadProjects();
      reloadPeople();
    }
    fetched.current = true;
    setWanted(true);
    dialog.current?.showModal();
  }, [reloadProjects, reloadPeople]);

  const close = useCallback(() => dialog.current?.close(), []);

  // Global keys: Ctrl/⌘+K toggles, "/" opens, "G then <key>" jumps to a page.
  useEffect(() => {
    let pendingG = 0;
    const onKey = (e: KeyboardEvent) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        if (dialog.current?.open) close();
        else open();
        return;
      }
      if (e.ctrlKey || e.metaKey || e.altKey || isTyping(e.target) || dialog.current?.open) return;
      if (e.key === "/") {
        e.preventDefault();
        open();
        return;
      }
      const key = e.key.toLowerCase();
      if (pendingG && Date.now() - pendingG < 1200) {
        pendingG = 0;
        const target = GO_TO.find((g) => g.key === key && (!g.permission || can(g.permission)));
        if (target) {
          e.preventDefault();
          router.push(target.href);
        }
        return;
      }
      pendingG = key === "g" ? Date.now() : 0;
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [open, close, router, can]);

  const commands = useMemo<Command[]>(() => {
    const out: Command[] = [];
    for (const g of GO_TO) {
      if (g.permission && !can(g.permission)) continue;
      out.push({ id: `go-${g.href}`, group: "Go to", label: g.label, keywords: g.keywords, icon: g.icon, shortcut: `G ${g.key.toUpperCase()}`,
        run: () => router.push(g.href) });
    }
    out.push(
      { id: "go-members", group: "Go to", label: "Members and invites", keywords: "settings invite key team", icon: <UsersIcon />,
        run: () => router.push("/settings/members") },
      { id: "go-roles", group: "Go to", label: "Roles and permissions", keywords: "settings", icon: <KeyIcon />, run: () => router.push("/settings/roles") },
      { id: "go-plan", group: "Go to", label: "Plan and usage", keywords: "settings licence upgrade billing", icon: <GearIcon />,
        run: () => router.push("/settings/plan") },
      { id: "go-account", group: "Go to", label: "Your account", keywords: "password profile", icon: <UserIcon />, run: () => router.push("/account") },
    );

    if (can("projects.manage")) {
      out.push({ id: "new-project", group: "Actions", label: "New project", keywords: "create add", icon: <PlusIcon />,
        run: () => router.push("/projects?new=1") });
    }
    if (can("members.invite")) {
      out.push({ id: "invite", group: "Actions", label: "Invite someone", keywords: "key member add people", icon: <KeyIcon />,
        run: () => router.push("/settings/members") });
    }
    out.push(
      dark
        ? { id: "theme-light", group: "Actions", label: "Use the light theme", keywords: "mode appearance", icon: <SunIcon />, run: () => setTheme("light") }
        : { id: "theme-dark", group: "Actions", label: "Use the dark theme", keywords: "mode appearance night", icon: <MoonIcon />, run: () => setTheme("dark") },
      { id: "theme-system", group: "Actions", label: "Theme: follow this computer", keywords: "system mode appearance", icon: <MonitorIcon />,
        run: () => setTheme("system") },
      { id: "workspace-new", group: "Actions", label: "Create or join a workspace", keywords: "new invite key", icon: <PlusIcon />,
        run: () => router.push("/welcome") },
      { id: "logout", group: "Actions", label: "Log out", keywords: "sign out exit", icon: <LogOutIcon />,
        run: async () => {
          await logout();
          router.push("/login");
        } },
    );

    for (const w of session?.workspaces ?? []) {
      if (w.id === workspaceId) continue;
      out.push({ id: `ws-${w.id}`, group: "Switch workspace", label: w.name, keywords: "workspace switch", hint: `${w.plan} plan`,
        icon: <Avatar name={w.name} size="xs" shape="square" className="rounded-md" />,
        run: async () => {
          await switchWorkspace(w.id);
          router.push("/dashboard");
          toast({ title: `Switched to ${w.name}`, tone: "info" });
        } });
    }

    for (const p of projects.data ?? []) {
      out.push({ id: `project-${p.id}`, group: "Projects", label: p.title, hint: p.status === "completed" ? "Completed" : `${p.open_task_count} open tasks`,
        keywords: "project", icon: <FolderIcon />,
        run: () => router.push(`/projects/${p.id}`, { transitionTypes: ["nav-forward"] }) });
    }
    for (const e of people.data ?? []) {
      out.push({ id: `person-${e.id}`, group: "People", label: e.name, hint: e.title,
        keywords: `${e.title} ${e.department} ${e.skills.map((s) => s.name).join(" ")}`, icon: <Avatar name={e.name} size="xs" />,
        run: () => router.push(`/employees/${e.id}`, { transitionTypes: ["nav-forward"] }) });
    }
    return out;
  }, [can, router, dark, setTheme, logout, session, workspaceId, switchWorkspace, toast, projects.data, people.data]);

  // Projects and people appear once you type; the rest is always listed.
  const results = useMemo(() => {
    const q = query.trim().toLowerCase();
    const groups = new Map<string, { command: Command; score: number }[]>();
    for (const c of commands) {
      if (!q && (c.group === "Projects" || c.group === "People")) continue;
      const s = score(c, q);
      if (s === 0) continue;
      const g = groups.get(c.group) ?? [];
      g.push({ command: c, score: s });
      groups.set(c.group, g);
    }
    return [...groups.entries()].map(([group, items]) => ({
      group,
      items: items.sort((a, b) => b.score - a.score).slice(0, q ? 6 : 12).map((i) => i.command),
    }));
  }, [commands, query]);
  const flat = useMemo(() => results.flatMap((g) => g.items), [results]);
  const current = flat[Math.min(active, flat.length - 1)];

  useEffect(() => {
    if (!current) return;
    list.current?.querySelector(`[data-id="${CSS.escape(current.id)}"]`)?.scrollIntoView({ block: "nearest" });
  }, [current]);

  const run = (c: Command) => {
    close();
    void c.run();
  };

  const onInputKey = (e: React.KeyboardEvent) => {
    if (e.key === "ArrowDown" || e.key === "ArrowUp") {
      e.preventDefault();
      if (flat.length === 0) return;
      const step = e.key === "ArrowDown" ? 1 : -1;
      setActive((i) => (Math.min(i, flat.length - 1) + step + flat.length) % flat.length);
    } else if (e.key === "Enter" && current) {
      e.preventDefault();
      run(current);
    }
  };

  const value = useMemo(() => ({ open }), [open]);
  const loadingData = wanted && query.trim() && (projects.loading || people.loading) && !projects.data;

  return (
    <PaletteContext.Provider value={value}>
      {children}
      <dialog
        ref={dialog}
        aria-label="Command palette"
        onClose={() => setIsOpen(false)}
        onClick={(e) => {
          if (e.target === dialog.current) close(); // a click on the dimmed backdrop
        }}
        className="aa-dialog m-0 mx-auto mt-[12vh] w-[min(640px,calc(100vw-2rem))] max-w-none overflow-hidden rounded-2xl border border-line bg-surface p-0 text-fg shadow-pop"
      >
        {isOpen && (
          <div>
            <div className="flex items-center gap-3 border-b border-line px-4">
              <SearchIcon className="h-4.5 w-4.5 shrink-0 text-fg-3" />
              <input
                ref={input}
                autoFocus
                value={query}
                onChange={(e) => {
                  setQuery(e.target.value);
                  setActive(0);
                }}
                onKeyDown={onInputKey}
                placeholder="Search pages, projects, people and actions…"
                role="combobox"
                aria-expanded="true"
                aria-controls="palette-list"
                aria-autocomplete="list"
                aria-activedescendant={current ? `palette-${current.id}` : undefined}
                className="h-14 min-w-0 flex-1 bg-transparent text-[15px] text-fg placeholder:text-fg-3 focus:outline-none"
              />
              <Kbd>Esc</Kbd>
            </div>

            <div ref={list} id="palette-list" role="listbox" aria-label="Results" className="max-h-[min(60vh,440px)] overflow-y-auto p-2">
              {flat.length === 0 && (
                <p className="px-3 py-10 text-center text-sm text-fg-3">
                  {loadingData ? "Searching…" : <>Nothing matches “{query}”.</>}
                </p>
              )}
              {results.map((g) => (
                <div key={g.group} role="group" aria-labelledby={`palette-group-${g.group}`} className="mb-1.5 last:mb-0">
                  <p id={`palette-group-${g.group}`} className="px-3 pb-1 pt-2 text-[11px] font-semibold uppercase tracking-wider text-fg-3">
                    {g.group}
                  </p>
                  {g.items.map((c) => {
                    const selected = c === current;
                    return (
                      <div
                        key={c.id}
                        id={`palette-${c.id}`}
                        data-id={c.id}
                        role="option"
                        aria-selected={selected}
                        onMouseMove={() => setActive(flat.indexOf(c))}
                        onClick={() => run(c)}
                        className={cx(
                          "flex cursor-pointer items-center gap-3 rounded-lg px-3 py-2 text-sm transition-colors duration-100",
                          selected ? "bg-brand-soft text-fg" : "text-fg-2",
                        )}
                      >
                        <span className={cx("flex h-5 w-5 shrink-0 items-center justify-center", selected ? "text-brand-ink" : "text-fg-3")}>
                          {c.icon}
                        </span>
                        <span className="min-w-0 flex-1 truncate">{c.label}</span>
                        {c.hint && <span className="truncate text-xs text-fg-3">{c.hint}</span>}
                        {c.shortcut && (
                          <span className="hidden items-center gap-1 sm:flex">
                            {c.shortcut.split(" ").map((k) => <Kbd key={k}>{k}</Kbd>)}
                          </span>
                        )}
                        {selected && <CornerDownLeftIcon className="h-3.5 w-3.5 shrink-0 text-brand-ink" />}
                      </div>
                    );
                  })}
                </div>
              ))}
            </div>

            <div className="flex flex-wrap items-center gap-x-4 gap-y-1 border-t border-line bg-surface-2 px-4 py-2.5 text-xs text-fg-3">
              <span className="flex items-center gap-1"><Kbd>↑</Kbd><Kbd>↓</Kbd> move</span>
              <span className="flex items-center gap-1"><Kbd>Enter</Kbd> open</span>
              <span className="flex items-center gap-1"><Kbd>G</Kbd> then <Kbd>P</Kbd> jumps to Projects</span>
              {me && <span className="ml-auto hidden truncate sm:block">{me.organization.name}</span>}
            </div>
          </div>
        )}
      </dialog>
    </PaletteContext.Provider>
  );
}
