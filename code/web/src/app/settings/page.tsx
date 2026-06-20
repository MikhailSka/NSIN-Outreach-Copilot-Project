import { PageHeading } from "@/shared/components/PageHeading";
import { Card } from "@/shared/components/ui/Card";
import { Collapsible } from "@/shared/components/ui/Collapsible";
import {
  ActionOverrides,
  DataManagement,
  getSettings,
  GmailSettings,
  ProviderSettings,
} from "@/features/settings";

export const metadata = {
  title: "Settings · Outreach Copilot",
};

type ConnectFeedback = "connected" | "error" | null;

interface SettingsPageProps {
  searchParams: Promise<{ gmail?: string }>;
}

export default async function SettingsPage({ searchParams }: SettingsPageProps) {
  const [settings, sp] = await Promise.all([getSettings(), searchParams]);
  const connectFeedback: ConnectFeedback =
    sp.gmail === "connected" ? "connected" : sp.gmail === "error" ? "error" : null;

  return (
    <main data-testid="settings-page" className="mx-auto max-w-3xl px-6 py-8 md:px-10 md:py-10">
      <PageHeading
        title="Settings"
        description="Choose which AI provider powers analysis and connect optional Gmail auto-capture."
      />

      <div className="space-y-6">
        <Card title="AI provider">
          <ProviderSettings settings={settings} />
        </Card>

        {/* Secondary, power-user sections collapse by default so the page stays scannable. */}
        <Collapsible
          title="Per-action AI settings"
          subtitle="Override the provider, model, or prompt for each AI action."
          data-testid="section-action-overrides"
        >
          <ActionOverrides settings={settings} />
        </Collapsible>

        <Card title="Gmail auto-capture">
          <GmailSettings settings={settings} connectFeedback={connectFeedback} />
        </Card>

        <Collapsible
          title="Data management"
          subtitle="Reset history and manage stored data."
          data-testid="section-data-management"
        >
          <DataManagement settings={settings} />
        </Collapsible>
      </div>
    </main>
  );
}
