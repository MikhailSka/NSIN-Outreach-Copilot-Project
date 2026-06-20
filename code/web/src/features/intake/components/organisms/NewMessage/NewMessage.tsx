import { Card } from "@/shared/components/ui/Card";

import { PasteForm } from "../../molecules/PasteForm";

/**
 * FR-03 manual intake surface. Server component shell composing the client PasteForm.
 */
export function NewMessage() {
  return (
    <div className="space-y-6" data-testid="new-message">
      <Card title="Paste an inbound message">
        <p className="mb-4 text-sm leading-relaxed text-muted">
          Drop in a recruiter message you received on LinkedIn, by email, or anywhere else.
          The copilot will start a conversation you can act on from the pipeline.
        </p>
        <PasteForm />
      </Card>
    </div>
  );
}
