import { AppShell } from "@/components/app-shell";

// Every page of the app (log in, sign up, the workspace pages) is wrapped in the
// app shell, which checks the login and draws the navigation. The landing page
// (app/page.tsx) is outside this group, so it is rendered ahead of time and never waits for the login check.
export default function AppLayout({ children }: { children: React.ReactNode }) {
  return <AppShell>{children}</AppShell>;
}
