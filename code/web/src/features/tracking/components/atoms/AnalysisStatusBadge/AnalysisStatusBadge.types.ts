import type { AnalysisStatus } from "../../../types/tracking.types";

export interface AnalysisStatusBadgeProps {
  /** The conversation's async-pipeline status (ADR-006). */
  status: AnalysisStatus;
  /** Optional test id override; defaults to "analysis-status-badge". */
  "data-testid"?: string;
}
