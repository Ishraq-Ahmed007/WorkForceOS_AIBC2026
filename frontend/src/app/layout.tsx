import type { Metadata } from "next";

import { AppShell } from "@/components/app-shell";
import { SessionProvider } from "@/components/session-provider";

import { themeBootstrap } from "@/lib/theme";

import "./globals.css";
import "./dashboard.css";
import "./workspace.css";

export const metadata: Metadata = {
  title: "WorkForceOS",
  description: "AI operating system for human and AI workforces",
};

// System fonts only: no font download, so the demo also works offline.
export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html lang="en" className="h-full antialiased" suppressHydrationWarning>
      <head>
        <script dangerouslySetInnerHTML={{ __html: themeBootstrap }} />
      </head>
      <body className="min-h-full">
        <SessionProvider>
          <AppShell>{children}</AppShell>
        </SessionProvider>
      </body>
    </html>
  );
}
