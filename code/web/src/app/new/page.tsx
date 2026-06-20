import { PageHeading } from "@/shared/components/PageHeading";
import { NewMessage } from "@/features/intake";

export const metadata = {
  title: "New message · Outreach Copilot",
};

export default function NewMessagePage() {
  return (
    <main className="mx-auto max-w-3xl px-6 py-8 md:px-10 md:py-10">
      <PageHeading
        title="New message"
        description="Paste an inbound recruiter message to start a tracked conversation."
      />
      <NewMessage />
    </main>
  );
}
