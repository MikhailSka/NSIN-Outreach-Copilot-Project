"use client";

import { useRouter } from "next/navigation";
import { useState, type FormEvent } from "react";

import { Button } from "@/shared/components/ui/Button";
import { Field } from "@/shared/components/ui/Field";
import { Textarea } from "@/shared/components/ui/Textarea";

import { applyAiEdit, proposeAiEdit } from "../../../api/tracking.actions";
import { PatchOpPreview } from "../../molecules/PatchOpPreview";
import type { AiEditProposal, PatchOp } from "../../../types/tracking.types";

interface AiEditPanelProps {
  conversationId: string;
}

type State =
  | { kind: "idle" }
  | { kind: "proposing" }
  | { kind: "proposed"; patch: PatchOp[] }
  | { kind: "refused"; reason: string }
  | { kind: "applying"; patch: PatchOp[] }
  | { kind: "applied" }
  | { kind: "error"; message: string };

/**
 * Default a refusal message when the backend returns `grounded=false` with no
 * reason (it always sends one, but never trust the wire — NFR-06).
 */
function refusalText(proposal: AiEditProposal): string {
  const reason = proposal.refusalReason?.trim();
  return reason && reason.length > 0
    ? reason
    : "That edit can't be made from this conversation.";
}

/**
 * FR-19 AI-assisted edit organism. The user writes a plain-language instruction
 * (plus optional pasted context); submitting calls `proposeAiEdit` (preview only,
 * persists nothing). The result is EITHER a grounded patch — rendered as a
 * before/after preview per op with Confirm / Discard — OR a refusal (grounded=false)
 * showing the reason with no apply path (NFR-06). Confirm calls `applyAiEdit` with
 * the exact patch and refreshes the conversation; Discard clears the proposal.
 * Nothing is ever applied until the user confirms.
 */
export function AiEditPanel({ conversationId }: AiEditPanelProps) {
  const router = useRouter();
  const [instruction, setInstruction] = useState("");
  const [context, setContext] = useState("");
  const [state, setState] = useState<State>({ kind: "idle" });

  const busy = state.kind === "proposing" || state.kind === "applying";
  const canSubmit = instruction.trim().length > 0 && !busy;

  /** Clear any proposal/result so the form is ready for a fresh instruction. */
  function discard() {
    setState({ kind: "idle" });
  }

  async function handlePropose(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!canSubmit) return;

    setState({ kind: "proposing" });
    const result = await proposeAiEdit(conversationId, {
      instruction: instruction.trim(),
      context: context.trim() ? context.trim() : undefined,
    });

    if (!result.ok) {
      setState({ kind: "error", message: result.error });
      return;
    }
    const { proposal } = result;
    if (!proposal.grounded || proposal.proposedPatch.length === 0) {
      setState({ kind: "refused", reason: refusalText(proposal) });
      return;
    }
    setState({ kind: "proposed", patch: proposal.proposedPatch });
  }

  async function handleConfirm(patch: PatchOp[]) {
    setState({ kind: "applying", patch });
    const result = await applyAiEdit(conversationId, patch);
    if (!result.ok) {
      // Keep the patch visible so the user can retry or discard.
      setState({ kind: "error", message: result.error });
      return;
    }
    setState({ kind: "applied" });
    setInstruction("");
    setContext("");
    router.refresh(); // surface the applied change across the workspace
  }

  const patch =
    state.kind === "proposed" || state.kind === "applying" ? state.patch : null;

  return (
    <div data-testid="ai-edit-panel" className="space-y-4">
      <form onSubmit={handlePropose} className="space-y-4">
        <Field
          htmlFor="ai-edit-instruction"
          label="Instruction"
          hint="Describe the change in plain language — e.g. “tighten the company summary” or “add a note that they prefer B2B”."
        >
          <Textarea
            id="ai-edit-instruction"
            data-testid="ai-edit-instruction"
            rows={3}
            value={instruction}
            onChange={(e) => setInstruction(e.target.value)}
            placeholder="What would you like to change?"
          />
        </Field>

        <Field
          htmlFor="ai-edit-context"
          label="Context (optional)"
          hint="Paste any grounding the edit should use — a job link, a recruiter snippet."
        >
          <Textarea
            id="ai-edit-context"
            data-testid="ai-edit-context"
            rows={2}
            value={context}
            onChange={(e) => setContext(e.target.value)}
            placeholder="Optional supporting text."
          />
        </Field>

        <div className="flex items-center gap-3">
          <Button type="submit" data-testid="ai-edit-submit" disabled={!canSubmit}>
            {state.kind === "proposing" ? "Thinking…" : "Propose edit"}
          </Button>
          {state.kind === "applied" ? (
            <span data-testid="ai-edit-applied" className="text-sm font-medium text-good">
              Applied.
            </span>
          ) : null}
          {state.kind === "error" ? (
            <span data-testid="ai-edit-error" className="text-sm text-bad">
              {state.message}
            </span>
          ) : null}
        </div>
      </form>

      {/* Refusal — grounded=false: show the reason, offer NO apply path (NFR-06). */}
      {state.kind === "refused" ? (
        <div
          data-testid="ai-edit-refusal"
          className="rounded-[10px] border border-[rgba(251,191,36,0.3)] bg-warn-soft p-3"
        >
          <p className="text-xs font-semibold uppercase tracking-wide text-warn">
            No edit proposed
          </p>
          <p data-testid="ai-edit-refusal-reason" className="mt-1 text-sm text-warn">
            {state.reason}
          </p>
        </div>
      ) : null}

      {/* Proposed patch — preview each op, then Confirm / Discard. */}
      {patch ? (
        <div data-testid="ai-edit-preview" className="space-y-3 border-t border-line pt-4">
          <p className="text-xs font-semibold uppercase tracking-wide text-muted">
            Proposed change ({patch.length} {patch.length === 1 ? "edit" : "edits"})
          </p>

          <div className="space-y-2">
            {patch.map((op, index) => (
              <PatchOpPreview key={index} op={op} index={index} />
            ))}
          </div>

          <div className="flex items-center gap-3">
            <Button
              type="button"
              data-testid="ai-edit-confirm"
              onClick={() => handleConfirm(patch)}
              disabled={state.kind === "applying"}
            >
              {state.kind === "applying" ? "Applying…" : "Confirm"}
            </Button>
            <Button
              type="button"
              variant="secondary"
              data-testid="ai-edit-discard"
              onClick={discard}
              disabled={state.kind === "applying"}
            >
              Discard
            </Button>
          </div>
        </div>
      ) : null}
    </div>
  );
}
