import { SettingsNav } from "@/components/settings-nav";
import { PageHeader } from "@/components/ui";

// The settings title and tabs stay in place; only the tab's content below them changes
// (each settings page wraps its content in <Page>, which animates).
export default function SettingsLayout({ children }: { children: React.ReactNode }) {
  return (
    <div className="mx-auto w-full max-w-5xl">
      <PageHeader title="Settings" subtitle="Your workspace, its members and roles, and your plan." />
      <SettingsNav />
      {children}
    </div>
  );
}
