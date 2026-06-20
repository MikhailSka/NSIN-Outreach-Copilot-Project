import { humanize } from "../../../lib/labels";
import type { PatchOp } from "../../../types/tracking.types";

interface PatchOpPreviewProps {
  op: PatchOp;
  /** Index within the patch — used to build stable test ids. */
  index: number;
}

/** Human label for what a single op targets (e.g. "Brief · company summary"). */
function opLabel(op: PatchOp): string {
  if (op.target === "brief") {
    return op.field ? `Brief · ${humanize(op.field)}` : "Brief";
  }
  if (op.target === "field") {
    return op.field ? `Field · ${humanize(op.field)}` : "Field";
  }
  if (op.target === "message") {
    return "New message";
  }
  return "Note";
}

/**
 * Read-only before/after preview of one FR-19 patch op. Shows the target/field,
 * the current value (`before`) struck through, and the proposed value (`after`).
 * A new-message append has no meaningful `before`, so only the new value is shown.
 */
export function PatchOpPreview({ op, index }: PatchOpPreviewProps) {
  const isAppend = op.op === "append";
  const hasBefore = op.before.trim().length > 0;

  return (
    <div
      data-testid={`ai-edit-op-${index}`}
      className="rounded-[10px] border border-line bg-inset p-3"
    >
      <p
        data-testid={`ai-edit-op-${index}-target`}
        className="mb-2 text-xs font-semibold uppercase tracking-wide text-muted"
      >
        {opLabel(op)}
      </p>

      {!isAppend && hasBefore ? (
        <div className="mb-2">
          <p className="mb-0.5 text-[11px] font-medium uppercase tracking-wide text-muted-soft">
            Before
          </p>
          <p
            data-testid={`ai-edit-op-${index}-before`}
            className="whitespace-pre-wrap text-sm text-muted line-through"
          >
            {op.before}
          </p>
        </div>
      ) : null}

      <div>
        <p className="mb-0.5 text-[11px] font-medium uppercase tracking-wide text-good">
          {isAppend ? "Adds" : "After"}
        </p>
        <p
          data-testid={`ai-edit-op-${index}-after`}
          className="whitespace-pre-wrap text-sm font-medium text-fg"
        >
          {op.after}
        </p>
      </div>
    </div>
  );
}
