import { PageHeading } from "@/shared/components/PageHeading";
import { getDocuments, getGoals, ProfileSetup } from "@/features/profile";

export const metadata = {
  title: "Setup · Outreach Copilot",
};

export default async function SetupPage() {
  const [documents, goals] = await Promise.all([getDocuments(), getGoals()]);

  return (
    <main className="mx-auto max-w-3xl px-6 py-8 md:px-10 md:py-10">
      <PageHeading
        title="Setup"
        description="Give the copilot your documents and what you're looking for. These ground every draft."
      />
      <ProfileSetup documents={documents} goals={goals} />
    </main>
  );
}
