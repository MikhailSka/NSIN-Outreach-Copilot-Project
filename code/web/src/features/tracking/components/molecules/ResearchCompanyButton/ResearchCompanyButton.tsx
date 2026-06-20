"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";

import { Button } from "@/shared/components/ui/Button";
import { ModelRunMenu, type ModelOverride } from "@/shared/components/ui/ModelRunMenu";

import { researchCompany } from "../../../api/tracking.actions";

interface ResearchCompanyButtonProps {
  conversationId: string;
  /**
   * Render as the "re-research" affordance for a conversation that ALREADY has a brief
   * (just the button, no empty-state hint). Defaults to the first-research UI.
   */
  hasBrief?: boolean;
}

type State = { kind: "idle" } | { kind: "running" } | { kind: "error"; message: string };

/**
 * FR-06 / ADR-014 on-demand company research. The Gmail import extracts the role from
 * the email but deliberately does NOT research the company — that's a separate,
 * user-initiated step. The ▾ on the button (FR-14) re-runs the research on a SPECIFIC
 * model; the main button uses the configured default. With ``hasBrief`` it renders as a
 * compact "Re-research" control for a conversation that already has a brief.
 */
export function ResearchCompanyButton({
  conversationId,
  hasBrief = false,
}: ResearchCompanyButtonProps) {
  const router = useRouter();
  const [state, setState] = useState<State>({ kind: "idle" });

  async function handleResearch(override: ModelOverride | null) {
    setState({ kind: "running" });
    const result = await researchCompany(conversationId, override);
    if (result.ok) {
      router.refresh();
      setState({ kind: "idle" });
    } else {
      setState({ kind: "error", message: result.error });
    }
  }

  const control =
    state.kind === "running" ? (
      <Button type="button" variant="secondary" data-testid="research-company" disabled>
        Researching…
      </Button>
    ) : (
      <ModelRunMenu
        label={hasBrief ? "Re-research" : "Research company"}
        data-testid="research-menu"
        onRun={handleResearch}
      />
    );

  const error =
    state.kind === "error" ? (
      <p data-testid="research-error" className="text-xs text-bad">
        {state.message}
      </p>
    ) : null;

  if (hasBrief) {
    return (
      <div className="space-y-2">
        {control}
        {error}
      </div>
    );
  }

  return (
    <div className="space-y-2">
      <p data-testid="brief-empty" className="text-sm text-muted">
        No company brief yet — the import reads the role from the email; research the
        company as a separate step.
      </p>
      {control}
      {error}
    </div>
  );
}
