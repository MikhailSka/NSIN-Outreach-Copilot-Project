"use client";

import type { ReactNode } from "react";

import { Button, type ButtonVariant } from "../Button";
import { Modal } from "../Modal";

interface ConfirmDialogProps {
  /** Whether the dialog is visible. */
  open: boolean;
  /** Dialog heading (also the modal's accessible label). Phrase it as a question. */
  title: string;
  /**
   * The consequence text shown in the body — say plainly what the action does
   * and whether it can be undone, so the user can decide before confirming.
   */
  children: ReactNode;
  /** Label for the confirm button (e.g. "Reset history", "Remove"). */
  confirmLabel: string;
  /** Label shown on the confirm button while {@link busy}. Defaults to "Working…". */
  busyLabel?: string;
  /** Label for the cancel button. Defaults to "Cancel". */
  cancelLabel?: string;
  /** Visual variant of the confirm button. Defaults to "destructive". */
  confirmVariant?: ButtonVariant;
  /** Whether the confirmed action is in flight (disables both buttons + dismissal). */
  busy?: boolean;
  /** Optional error text from a failed confirm; keeps the dialog open. */
  error?: string | null;
  /** Run the action. */
  onConfirm: () => void;
  /** Close without acting (ignored while {@link busy}). */
  onCancel: () => void;
  /**
   * Stable id used to derive the data-testids for the dialog body, cancel, confirm
   * and error nodes (`{testId}-dialog` / `-cancel` / `-confirm` / `-error`).
   */
  testId: string;
}

/**
 * A confirm dialog that names the consequence of a destructive/irreversible
 * action before it runs. A thin, presentational wrapper over {@link Modal}: the
 * parent owns the open flag, the in-flight `busy` state, and the `error` so a
 * failed action keeps the dialog open with the message shown. While `busy` the
 * buttons are disabled and the modal won't dismiss (Escape / backdrop / Cancel),
 * so a half-finished action can't be abandoned. Reused by every FR-18 data
 * control (reset history, clear key, remove model) so the confirm UX is uniform.
 */
export function ConfirmDialog({
  open,
  title,
  children,
  confirmLabel,
  busyLabel = "Working…",
  cancelLabel = "Cancel",
  confirmVariant = "destructive",
  busy = false,
  error = null,
  onConfirm,
  onCancel,
  testId,
}: ConfirmDialogProps) {
  // Swallow the Modal's close intents (Escape / backdrop / X) while the action
  // is running, mirroring the established DeleteConversation behaviour.
  function handleClose() {
    if (busy) return;
    onCancel();
  }

  return (
    <Modal open={open} onClose={handleClose} title={title}>
      <div data-testid={`${testId}-dialog`} className="space-y-5">
        <div className="text-sm leading-relaxed text-muted">{children}</div>

        {error ? (
          <p data-testid={`${testId}-error`} className="text-sm text-bad">
            {error}
          </p>
        ) : null}

        <div className="flex items-center justify-end gap-3">
          <Button
            type="button"
            variant="secondary"
            data-testid={`${testId}-cancel`}
            onClick={handleClose}
            disabled={busy}
          >
            {cancelLabel}
          </Button>
          <Button
            type="button"
            variant={confirmVariant}
            data-testid={`${testId}-confirm`}
            onClick={onConfirm}
            disabled={busy}
          >
            {busy ? busyLabel : confirmLabel}
          </Button>
        </div>
      </div>
    </Modal>
  );
}
