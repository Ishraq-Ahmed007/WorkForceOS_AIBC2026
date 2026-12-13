import type { Metadata, Viewport } from "next";

import { SessionProvider } from "@/components/session-provider";
import { THEME_SCRIPT } from "@/lib/theme-script";
import { TRANSITION_GUARD_SCRIPT } from "@/lib/transition-guard";

import "./globals.css";

export const metadata: Metadata = {
  title: "AgentAxis AI",
  description: "For agencies: keep client promises, match work to the right person, hand work over safely and remember why.",
};

export const viewport: Viewport = {
  themeColor: [
    { media: "(prefers-color-scheme: light)", color: "#f5f6fa" },
    { media: "(prefers-color-scheme: dark)", color: "#090b11" },
  ],
};

// System fonts only: no font download, so the app also works offline.
// The session is shared by the public landing page (/) and the app ((app)/layout.tsx).
// THEME_SCRIPT applies the saved light/dark choice before the first paint (no white flash);
// it changes <html>'s class, hence suppressHydrationWarning on that one element.
// TRANSITION_GUARD_SCRIPT silences one harmless browser message (see lib/transition-guard.ts).
export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html lang="en" className="h-full antialiased" data-scroll-behavior="smooth" suppressHydrationWarning>
      <head>
        <script dangerouslySetInnerHTML={{ __html: `${THEME_SCRIPT};${TRANSITION_GUARD_SCRIPT}` }} />
      </head>
      <body className="min-h-full">
        <SessionProvider>{children}</SessionProvider>
      </body>
    </html>
  );
}
