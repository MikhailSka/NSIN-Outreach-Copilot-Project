"use client";

import { useRouter } from "next/navigation";
import { useState, type FormEvent } from "react";

import { Button } from "@/shared/components/ui/Button";
import { Field } from "@/shared/components/ui/Field";
import { Select, type SelectOption } from "@/shared/components/ui/Select";

import { updateConversation } from "../../../api/tracking.actions";
import { stageLabels, statusLabels } from "../../../lib/labels";
import type {
  Conversation,
  ConversationOutcome,
  ConversationPatch,
  ConversationStage,
  ConversationStatus,
} from "../../../types/tracking.types";

interface ConversationControlsProps {
  conversation: Conversation;
}

type Status =
  | { kind: "idle" }
  | { kind: "saving" }
  | { kind: "saved" }
  | { kind: "error"; message: string };

const stageOptions: SelectOption[] = (
  Object.keys(stageLabels) as ConversationStage[]
).map((value) => ({ value, label: stageLabels[value] }));
const statusOptions: SelectOption[] = (
  Object.keys(statusLabels) as ConversationStatus[]
).map((value) => ({ value, label: statusLabels[value] }));
const outcomeOptions: SelectOption[] = [
  { value: "won", label: "Won" },
  { value: "lost", label: "Lost" },
];

/**
 * FR-09/FR-10 controls: change a conversation's stage / status / notes (and the
 * win/lost outcome when closing). Only changed fields are sent to
 * `updateConversation`; closing without an outcome surfaces the API's 422 inline.
 */
export function ConversationControls({ conversation }: ConversationControlsProps) {
  const router = useRouter();
  const [stage, setStage] = useState<ConversationStage>(conversation.stage);
  const [status, setStatus] = useState<ConversationStatus>(conversation.status);
  const [outcome, setOutcome] = useState<ConversationOutcome | "">(
    conversation.outcome ?? "",
  );
  const [save, setSave] = useState<Status>({ kind: "idle" });

  const isClosing = stage === "closed";

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();

    // Diff against the persisted conversation so we only PATCH what changed.
    const patch: ConversationPatch = {};
    if (stage !== conversation.stage) patch.stage = stage;
    if (status !== conversation.status) patch.status = status;
    if (isClosing && outcome) patch.outcome = outcome;

    setSave({ kind: "saving" });
    const result = await updateConversation(conversation.id, patch);
    if (result.ok) {
      setSave({ kind: "saved" });
      router.refresh(); // reflect the new stage / status / notes across the page
    } else {
      setSave({ kind: "error", message: result.error });
    }
  }

  return (
    <form
      data-testid="conversation-controls"
      onSubmit={handleSubmit}
      className="space-y-4"
    >
      <div className="grid gap-4 sm:grid-cols-2">
        <Field htmlFor="controls-stage" label="Stage">
          <Select
            data-testid="controls-stage"
            aria-label="Stage"
            options={stageOptions}
            value={stage}
            onChange={(value) => setStage(value as ConversationStage)}
          />
        </Field>

        <Field htmlFor="controls-status" label="Status">
          <Select
            data-testid="controls-status"
            aria-label="Status"
            options={statusOptions}
            value={status}
            onChange={(value) => setStatus(value as ConversationStatus)}
          />
        </Field>
      </div>

      {isClosing ? (
        <Field
          htmlFor="controls-outcome"
          label="Outcome"
          hint="Required to close a conversation."
        >
          <Select
            data-testid="controls-outcome"
            aria-label="Outcome"
            options={outcomeOptions}
            placeholder="Select an outcome…"
            value={outcome}
            onChange={(value) => setOutcome(value as ConversationOutcome | "")}
          />
        </Field>
      ) : null}

      <div className="flex items-center gap-3">
        <Button type="submit" data-testid="controls-save" disabled={save.kind === "saving"}>
          {save.kind === "saving" ? "Saving…" : "Save changes"}
        </Button>
        {save.kind === "saved" ? (
          <span data-testid="controls-success" className="text-sm font-medium text-good">
            Saved.
          </span>
        ) : null}
        {save.kind === "error" ? (
          <span data-testid="controls-error" className="text-sm text-bad">
            {save.message}
          </span>
        ) : null}
      </div>
    </form>
  );
}
