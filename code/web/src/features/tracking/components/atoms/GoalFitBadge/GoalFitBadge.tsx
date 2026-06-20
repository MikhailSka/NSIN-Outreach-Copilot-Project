import { Badge } from "@/shared/components/ui/Badge";
import { goalFitTone } from "@/shared/lib/badge-tones";

import type { GoalFit } from "../../../types/tracking.types";

interface GoalFitBadgeProps {
  verdict: GoalFit;
  "data-testid"?: string;
}

const labels: Record<GoalFit, string> = {
  on_target: "on target",
  below_target: "below target",
  off_target: "off target",
};

/** A coloured badge for a goal-fit verdict (FR-08): on→green, below→amber, off→red. */
export function GoalFitBadge({ verdict, "data-testid": testId }: GoalFitBadgeProps) {
  return (
    <Badge tone={goalFitTone(verdict)} data-testid={testId}>
      {labels[verdict]}
    </Badge>
  );
}
