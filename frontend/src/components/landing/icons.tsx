// Small line icons for the landing page (no icon library needed). They inherit the text colour.

type IconProps = { className?: string };

function Svg({ className = "h-5 w-5", children }: IconProps & { children: React.ReactNode }) {
  return (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={1.7} strokeLinecap="round"
      strokeLinejoin="round" className={className} aria-hidden="true">
      {children}
    </svg>
  );
}

/** The AgentAxis mark. Pass a unique gradientId when it appears more than once on a page. */
export function LogoMark({ className = "h-8 w-8", gradientId }: IconProps & { gradientId: string }) {
  return (
    <svg viewBox="0 0 32 32" className={className} aria-hidden="true">
      <defs>
        <linearGradient id={gradientId} x1="0" y1="0" x2="1" y2="1">
          <stop offset="0" stopColor="#818cf8" />
          <stop offset="0.55" stopColor="#a78bfa" />
          <stop offset="1" stopColor="#22d3ee" />
        </linearGradient>
      </defs>
      <rect width="32" height="32" rx="9" fill={`url(#${gradientId})`} />
      <path d="M9.5 23 16 9l6.5 14M12 17.6h8" stroke="white" strokeWidth="2.4" fill="none"
        strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  );
}

export const InboxIcon = (p: IconProps) => (
  <Svg {...p}><path d="M4 13h4l1.5 2.5h5L16 13h4" /><path d="M5.5 5h13L21 13v5a1 1 0 0 1-1 1H4a1 1 0 0 1-1-1v-5z" /></Svg>
);
export const MatchIcon = (p: IconProps) => (
  <Svg {...p}><circle cx="9" cy="8" r="3" /><path d="M3.5 19a5.5 5.5 0 0 1 11 0" /><path d="m16 11 2 2 4-4" /></Svg>
);
export const RelayIcon = (p: IconProps) => (
  <Svg {...p}><path d="M4 7h11l-3-3" /><path d="M20 17H9l3 3" /><circle cx="19" cy="7" r="1.5" /><circle cx="5" cy="17" r="1.5" /></Svg>
);
export const HandoverIcon = (p: IconProps) => (
  <Svg {...p}><path d="M7 10V7a5 5 0 0 1 10 0v3" /><rect x="4" y="10" width="16" height="10" rx="2" /><path d="m10 15 1.5 1.5L14.5 13" /></Svg>
);
export const MemoryIcon = (p: IconProps) => (
  <Svg {...p}><path d="M12 5a3 3 0 0 0-5.8 1A3 3 0 0 0 4 11a3 3 0 0 0 2 5 3 3 0 0 0 6 1z" /><path d="M12 5a3 3 0 0 1 5.8 1A3 3 0 0 1 20 11a3 3 0 0 1-2 5 3 3 0 0 1-6 1" /></Svg>
);
export const CheckIcon = (p: IconProps) => (
  <Svg {...p}><path d="m5 12.5 4.5 4.5L19 7.5" /></Svg>
);
export const ArrowIcon = (p: IconProps) => (
  <Svg {...p}><path d="M5 12h14" /><path d="m13 6 6 6-6 6" /></Svg>
);
export const ShieldIcon = (p: IconProps) => (
  <Svg {...p}><path d="M12 3 5 6v5c0 4.5 3 8 7 10 4-2 7-5.5 7-10V6z" /><path d="m9 12 2 2 4-4" /></Svg>
);
export const ChipIcon = (p: IconProps) => (
  <Svg {...p}><rect x="7" y="7" width="10" height="10" rx="2" /><path d="M10 3v4M14 3v4M10 17v4M14 17v4M3 10h4M3 14h4M17 10h4M17 14h4" /></Svg>
);
export const KeyIcon = (p: IconProps) => (
  <Svg {...p}><circle cx="8" cy="14" r="4" /><path d="m11 11 9-9M17 5l2 2M15 7l2 2" /></Svg>
);
export const UsersIcon = (p: IconProps) => (
  <Svg {...p}><circle cx="9" cy="8" r="3" /><path d="M3.5 19a5.5 5.5 0 0 1 11 0" /><path d="M16 5.5a3 3 0 0 1 0 5M18 14a5 5 0 0 1 3 5" /></Svg>
);
