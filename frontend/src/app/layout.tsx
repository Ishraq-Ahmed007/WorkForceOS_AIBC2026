import type { Metadata } from "next";

import { SessionProvider } from "@/components/session-provider";

import "./globals.css";

export const metadata: Metadata = {
  title: "AgentAxis AI",
  description: "For agencies: keep client promises, match work to the right person, hand work over safely and remember why.",
};

// System fonts only: no font download, so the app also works offline.
// The session is shared by the public landing page (/) and the app ((app)/layout.tsx).
export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html lang="en" className="h-full antialiased" data-scroll-behavior="smooth">
      <body className="min-h-full">
        <SessionProvider>{children}</SessionProvider>
      </body>
    </html>
  );
}
