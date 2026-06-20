"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";

import { Button } from "@/shared/components/ui/Button";
import { ModelRunMenu, type ModelOverride } from "@/shared/components/ui/ModelRunMenu";
import { Spinner } from "@/shared/components/ui/Spinner";

import { analyzeConversation } from "../../../api/tracking.actions";

interface AnalyzeControlProps {
  conversationId: string;
  /** Whether an extraction already exists — drives Analyze vs Re-analyze + status. */
  hasExtraction: boolean;
  /**
   * Whether a background pass is already running (ADR-006). When true the button is
   * disabled and shows "Analyzing…" on load, before the user even clicks — the page's
   * AnalysisStatusWatcher refreshes the route when it finishes.
   */
  isAnalyzing?: boolean;
}

type State =
  | { kind: "idle" }
  | { kind: "starting" }
  | { kind: "scheduled" }
  | { kind: "error"; message: string };

/**
 * The analysis control bar (FR-05/06/07, ADR-006 asynchronous). The button SCHEDULES
 * the pipeline via `analyzeConversation`; the run happens on a background task, so on
 * success the control shows "Analyzing…" and the page's `AnalysisStatusWatcher` polls
 * and refreshes the route when it finishes. While the request to *start* it is in
 * flight the button is briefly disabled. The status line reads "Analyzing…" /
 * "Analyzed" / "Not analyzed".
 */
export function AnalyzeControl({
  conversationId,
  hasExtraction,
  isAnalyzing = false,
}: AnalyzeControlProps) {
  const router = useRouter();
  const [state, setState] = useState<State>({ kind: "idle" });

  // "Analyzing" once a pass is running server-side OR we just scheduled/are scheduling one.
  const analyzing =
    isAnalyzing || state.kind === "starting" || state.kind === "scheduled";

  async function handleAnalyze(override: ModelOverride | null) {
    setState({ kind: "starting" });
    const result = await analyzeConversation(conversationId, override);
    if (!result.ok) {
      setState({ kind: "error", message: result.error });
      return;
    }
    setState({ kind: "scheduled" });
    // Pull the persisted "analyzing" status into the open view; the watcher then
    // refreshes again when the background run flips it to "ready" / "failed".
    router.refresh();
  }

  return (
    <div className="flex flex-wrap items-center gap-3">
      {analyzing ? (
        <Button type="button" data-testid="analyze-button" disabled>
          <Spinner /> Analyzing…
        </Button>
      ) : (
        // The ▾ lets the user re-run on a SPECIFIC model (FR-14); the main button uses
        // the configured default. Disabled state falls back to the plain button above.
        <ModelRunMenu
          label={hasExtraction ? "Re-analyze" : "Analyze"}
          data-testid="analyze-menu"
          onRun={handleAnalyze}
        />
      )}

      <span
        data-testid="analysis-status"
        className="inline-flex items-center gap-1.5 text-sm text-muted"
      >
        <span
          aria-hidden="true"
          className={`h-2 w-2 rounded-full ${
            analyzing
              ? "bg-accent"
              : hasExtraction
                ? "bg-good"
                : "bg-muted-soft"
          }`}
        />
        {analyzing ? "Analyzing…" : hasExtraction ? "Analyzed" : "Not analyzed"}
      </span>

      {state.kind === "error" ? (
        <span data-testid="analysis-error" className="text-sm text-bad">
          {state.message}
        </span>
      ) : null}
    </div>
  );
}
