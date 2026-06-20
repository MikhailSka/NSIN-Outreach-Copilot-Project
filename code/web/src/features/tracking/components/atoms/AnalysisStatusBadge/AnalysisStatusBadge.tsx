import { Badge } from "@/shared/components/ui/Badge";
import { Spinner } from "@/shared/components/ui/Spinner";

import type { AnalysisStatusBadgeProps } from "./AnalysisStatusBadge.types";

/**
 * Presentational cue for the ADR-006 async-pipeline status. Renders an "Analyzing…"
 * badge with a small spinner while a background pass runs, a subtle "Analysis failed —
 * re-run" hint on failure, and NOTHING when ready (the normal artefacts are shown
 * instead). Pure atom — no app-component dependencies beyond the shared Badge/Spinner.
 */
export function AnalysisStatusBadge({
  status,
  "data-testid": testId = "analysis-status-badge",
}: AnalysisStatusBadgeProps) {
  if (status === "analyzing") {
    return (
      <Badge tone="indigo" data-testid={testId} title="Analysis in progress">
        <Spinner className="mr-1 h-3 w-3" />
        Analyzing…
      </Badge>
    );
  }

  if (status === "failed") {
    return (
      <Badge
        tone="amber"
        data-testid={testId}
        title="The background analysis failed — re-run it"
      >
        Analysis failed — re-run
      </Badge>
    );
  }

  // "ready": no badge — the normal artefacts speak for the conversation.
  return null;
}
