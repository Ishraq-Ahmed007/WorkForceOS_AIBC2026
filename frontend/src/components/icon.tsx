import type { ReactNode } from "react";

const paths = {
  dashboard: <><rect x="3" y="3" width="7" height="7" rx="1.3" /><rect x="14" y="3" width="7" height="7" rx="1.3" /><rect x="3" y="14" width="7" height="7" rx="1.3" /><rect x="14" y="14" width="7" height="7" rx="1.3" /></>,
  projects: <><path d="M3 7a2 2 0 0 1 2-2h5l2 2h7a2 2 0 0 1 2 2v9a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2Z" /><path d="M3 10h18" /></>,
  tasks: <><rect x="4" y="4" width="16" height="17" rx="2" /><path d="m7 9 1.4 1.4L11 8m2 2h4m-10 6h10" /></>,
  people: <><circle cx="9" cy="8" r="3" /><path d="M3 20v-2a4 4 0 0 1 4-4h4a4 4 0 0 1 4 4v2m1-15a3 3 0 0 1 0 6m1.5 3a4 4 0 0 1 3.5 4v2" /></>,
  agent: <><rect x="4" y="7" width="16" height="13" rx="3" /><path d="M12 3v4M2 12v3m20-3v3M9 12h.01M15 12h.01M9 16h6" /></>,
  evaluation: <><path d="M4 3v17h17M8 15l4-5 3 2 5-6" /><path d="M16 6h4v4" /></>,
  memory: <><path d="M4 5v15a2 2 0 0 1 2-2h14V3H6a2 2 0 0 0-2 2Zm0 15a2 2 0 0 0 2 2h14M8 8h8m-8 4h6" /></>,
  audit: <><path d="M12 22s7-3 7-10V5l-7-3-7 3v7c0 7 7 10 7 10Z" /><path d="m9 12 2 2 4-4" /></>,
  approval: <><circle cx="12" cy="12" r="9" /><path d="M12 7v5l3 2" /></>,
  activity: <path d="M2 12h4l3-7 4 14 3-7h6" />,
  plus: <path d="M12 5v14M5 12h14" />,
  arrow: <path d="M5 12h14m-6-6 6 6-6 6" />,
  chevron: <path d="m7 10 5 5 5-5" />,
  menu: <path d="M4 6h16M4 12h16M4 18h16" />,
  close: <path d="m6 6 12 12M18 6 6 18" />,
  sun: <><circle cx="12" cy="12" r="4" /><path d="M12 2v2m0 16v2M2 12h2m16 0h2M5 5l1.5 1.5m11 11L19 19M19 5l-1.5 1.5m-11 11L5 19" /></>,
  moon: <path d="M20.8 15.3A9 9 0 0 1 8.7 3.2 9 9 0 1 0 20.8 15.3Z" />,
  system: <><rect x="3" y="4" width="18" height="13" rx="2" /><path d="M8 21h8m-4-4v4" /></>,
  check: <path d="m5 12 4 4L19 6" />,
  play: <path d="m8 5 11 7-11 7Z" />,
  pause: <><path d="M8 5v14M16 5v14" strokeWidth="3" /></>,
  next: <><path d="m5 6 9 6-9 6ZM18 6v12" /></>,
  file: <><path d="M6 3h8l5 5v13H6ZM14 3v6h5M9 13h7m-7 4h5" /></>,
  save: <><path d="M4 4h13l3 3v13H4ZM8 4v5h8V4M8 20v-7h8v7" /></>,
  search: <><circle cx="11" cy="11" r="6" /><path d="m16 16 4 4" /></>,
} satisfies Record<string, ReactNode>;

export type IconName = keyof typeof paths;

export function Icon({ name, size = 18 }: { name: IconName; size?: number }) {
  return (
    <svg aria-hidden="true" width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.65" strokeLinecap="round" strokeLinejoin="round">
      {paths[name]}
    </svg>
  );
}
