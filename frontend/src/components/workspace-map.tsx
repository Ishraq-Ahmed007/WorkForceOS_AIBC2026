import Link from "next/link";

import { Icon, type IconName } from "@/components/icon";

const routes = [
  { key: "people", label: "Employees", icon: "people", href: "/employees", path: "M138 62H162Q169 62 174 67L202 90Q209 96 219 96H247" },
  { key: "agents", label: "AI agents", icon: "agent", href: "/agents", path: "M138 182H163Q170 182 176 176L205 151Q212 146 220 146H247" },
  { key: "approvals", label: "Approvals", icon: "approval", href: "#approvals", path: "M313 96H339Q349 96 357 89L384 68Q392 62 399 62H422" },
  { key: "memory", label: "Memory", icon: "memory", href: "/memory", path: "M313 146H340Q349 146 356 152L382 175Q391 182 399 182H422" },
] satisfies { key: string; label: string; icon: IconName; href: string; path: string }[];

export function WorkspaceMap() {
  return (
    <nav className="workspace-map" aria-label="Workspace navigation map">
      <div className="map-plane">
        <svg className="map-drawing" viewBox="0 0 560 246" aria-hidden="true">
          <defs>
            <linearGradient id="chip-top" x1="0%" y1="5%" x2="100%" y2="100%">
              <stop stopColor="#b4a6ff" /><stop offset=".46" stopColor="#8973f2" /><stop offset="1" stopColor="#5466ce" />
            </linearGradient>
            <linearGradient id="chip-edge"><stop stopColor="#4d46ac" /><stop offset=".54" stopColor="#9b88ff" /><stop offset="1" stopColor="#53549c" /></linearGradient>
          </defs>
          <ellipse className="chip-footprint" cx="280" cy="149" rx="84" ry="38" />
          {routes.map((route) => (
            <g key={route.key} className={`map-wire wire-${route.key}`}>
              <path className="wire-track" d={route.path} />
              <path className="wire-packet" d={route.path} pathLength="100" />
            </g>
          ))}
          <g className="map-chip">
            <path d="m208 125 72-39 72 39v6l-72 40-72-40Z" fill="#252948" stroke="#7773b3" />
            <path d="m208 125 72-39 72 39-72 40Z" fill="#363a67" stroke="#7773b3" />
            <path d="m208 111 72-39 72 39v7l-72 40-72-40Z" fill="#414378" stroke="#a4a2e0" />
            <path d="m208 111 72-39 72 39-72 40Z" fill="#4b4c8d" stroke="#989ad5" />
            <path d="m208 96 72-39 72 39v7l-72 40-72-40Z" fill="url(#chip-edge)" stroke="#c5b9ff" />
            <path d="m208 96 72-39 72 39-72 40Z" fill="url(#chip-top)" stroke="#ddd6ff" strokeWidth="1.4" />
            <g fill="none" stroke="#fff" strokeWidth="4.2" strokeLinecap="round" strokeLinejoin="round">
              <path d="m254 93 16-9 8 4m-15 10 12 7 28-15m-31 20 11 6 23-13" />
            </g>
          </g>
        </svg>
        {routes.map((route) => (
          <Link key={route.key} href={route.href} className={`map-link map-${route.key}`}><Icon name={route.icon} size={16} />{route.label}</Link>
        ))}
        <Link href="/tasks" className="map-core-link" aria-label="Open task board"><span>Task board</span></Link>
      </div>
    </nav>
  );
}
