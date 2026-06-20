import { Card } from "@/shared/components/ui/Card";

import { DocumentList } from "../../molecules/DocumentList";
import { DocumentUpload } from "../../molecules/DocumentUpload";
import { GoalsForm } from "../../molecules/GoalsForm";
import type { Document, Goals } from "../../../types/profile.types";

interface ProfileSetupProps {
  documents: Document[];
  goals: Goals;
}

/**
 * FR-01 setup surface: lists every grounding document, lets the user upload more
 * (CV / cover letter / other) or delete them, and edit their goals. Server
 * component — composes client molecules at the leaves.
 */
export function ProfileSetup({ documents, goals }: ProfileSetupProps) {
  return (
    <div className="space-y-6" data-testid="profile-setup">
      <Card title="Your documents">
        <div className="space-y-5">
          <p data-testid="documents-requirement-note" className="text-sm text-muted">
            At least one document (your CV) is required — all documents ground the AI.
          </p>
          <DocumentList documents={documents} />
          <DocumentUpload />
        </div>
      </Card>

      <Card title="Goals & preferences">
        <GoalsForm goals={goals} />
      </Card>
    </div>
  );
}
