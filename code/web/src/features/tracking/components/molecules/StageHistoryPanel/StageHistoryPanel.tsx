import { stageLabels } from "../../../lib/labels";
import type { StageEvent } from "../../../types/tracking.types";

interface StageHistoryPanelProps {
  events: StageEvent[];
}

function formatWhen(value: string | null): string {
  if (!value) return "";
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? value : date.toLocaleString();
}

/** FR-10 stage history: the append-only timeline of stage transitions. */
export function StageHistoryPanel({ events }: StageHistoryPanelProps) {
  if (events.length === 0) {
    return (
      <p data-testid="stage-history-empty" className="text-sm text-muted">
        No stage changes recorded yet.
      </p>
    );
  }

  return (
    <ol data-testid="stage-history-panel" className="space-y-2 text-sm">
      {events.map((event) => (
        <li key={event.id} className="flex items-center gap-2 text-fg-soft">
          <span className="text-muted-soft">&rarr;</span>
          <span>
            {event.fromStage ? `${stageLabels[event.fromStage]} → ` : ""}
            <span className="font-medium text-fg">{stageLabels[event.toStage]}</span>
          </span>
          {event.at ? (
            <span className="ml-auto text-xs text-muted-soft">{formatWhen(event.at)}</span>
          ) : null}
        </li>
      ))}
    </ol>
  );
}
