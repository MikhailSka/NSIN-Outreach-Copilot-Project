"use client";

import { useRouter } from "next/navigation";
import { useState, type FormEvent } from "react";

import { Button } from "@/shared/components/ui/Button";
import { Field } from "@/shared/components/ui/Field";
import { Input } from "@/shared/components/ui/Input";
import { Modal } from "@/shared/components/ui/Modal";
import { Select, type SelectOption } from "@/shared/components/ui/Select";
import { Textarea } from "@/shared/components/ui/Textarea";

import { addMessage } from "../../../api/tracking.actions";
import type { Direction } from "../../../types/tracking.types";

interface AddMessageModalProps {
  conversationId: string;
  open: boolean;
  onClose: () => void;
}

type State =
  | { kind: "idle" }
  | { kind: "saving" }
  | { kind: "error"; message: string };

const directionOptions: SelectOption[] = [
  { value: "inbound", label: "Inbound (received)" },
  { value: "outbound", label: "Outbound (sent)" },
];

/** Turn a date-input value (YYYY-MM-DD) into an ISO timestamp the backend accepts. */
function toIso(date: string): string | undefined {
  const trimmed = date.trim();
  if (trimmed.length === 0) return undefined;
  // Anchor to midday UTC so the calendar day is preserved across time zones.
  return `${trimmed}T12:00:00Z`;
}

/**
 * FR-09 add-message modal. Appends a verbatim thread message — inbound or
 * outbound — via the `addMessage` Server Action, with an optional date. On
 * success the modal closes; the backend recomputes needs_response and the thread
 * refreshes through revalidation. Errors are surfaced inline; the modal stays open.
 */
export function AddMessageModal({ conversationId, open, onClose }: AddMessageModalProps) {
  const router = useRouter();
  const [direction, setDirection] = useState<Direction>("inbound");
  const [body, setBody] = useState("");
  const [sentAt, setSentAt] = useState("");
  const [state, setState] = useState<State>({ kind: "idle" });

  const canSubmit = body.trim().length > 0 && state.kind !== "saving";

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!canSubmit) return;

    setState({ kind: "saving" });
    const result = await addMessage(conversationId, {
      direction,
      body: body.trim(),
      sentAt: toIso(sentAt),
    });

    if (result.ok) {
      setBody("");
      setSentAt("");
      setState({ kind: "idle" });
      router.refresh(); // surface the appended message + recomputed needs_response
      onClose();
    } else {
      setState({ kind: "error", message: result.error });
    }
  }

  return (
    <Modal open={open} onClose={onClose} title="Add a message">
      <form data-testid="add-message-form" onSubmit={handleSubmit} className="space-y-4">
        <div className="grid gap-4 sm:grid-cols-2">
          <Field htmlFor="add-message-direction" label="Direction">
            <Select
              data-testid="add-message-direction"
              aria-label="Direction"
              options={directionOptions}
              value={direction}
              onChange={(value) => setDirection(value as Direction)}
            />
          </Field>

          <Field htmlFor="add-message-sent-at" label="Date (optional)">
            <Input
              id="add-message-sent-at"
              data-testid="add-message-sent-at"
              type="date"
              value={sentAt}
              onChange={(e) => setSentAt(e.target.value)}
            />
          </Field>
        </div>

        <Field htmlFor="add-message-body" label="Message">
          <Textarea
            id="add-message-body"
            data-testid="add-message-body"
            rows={6}
            value={body}
            onChange={(e) => setBody(e.target.value)}
            placeholder="Paste the message exactly as it was sent or received."
          />
        </Field>

        <div className="flex items-center justify-end gap-3">
          {state.kind === "error" ? (
            <span data-testid="add-message-error" className="mr-auto text-sm text-bad">
              {state.message}
            </span>
          ) : null}
          <Button type="button" variant="secondary" onClick={onClose}>
            Cancel
          </Button>
          <Button type="submit" data-testid="add-message-submit" disabled={!canSubmit}>
            {state.kind === "saving" ? "Adding…" : "Add message"}
          </Button>
        </div>
      </form>
    </Modal>
  );
}
