"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";

import { Button } from "@/shared/components/ui/Button";
import { ConfirmDialog } from "@/shared/components/ui/ConfirmDialog";

import { deleteConversation } from "../../../api/tracking.actions";

interface DeleteConversationProps {
  conversationId: string;
}

type State =
  | { kind: "idle" }
  | { kind: "deleting" }
  | { kind: "error"; message: string };

/**
 * FR-18 delete control: a destructive button that opens a confirm dialog
 * ("permanently deletes … can't be undone") before calling the
 * `deleteConversation` Server Action. On confirm + success the user is navigated
 * back to the pipeline list and the route tree is refreshed (the row is gone).
 * Cancel closes the dialog without deleting; an error keeps the dialog open and
 * is surfaced inline.
 */
export function DeleteConversation({ conversationId }: DeleteConversationProps) {
  const router = useRouter();
  const [open, setOpen] = useState(false);
  const [state, setState] = useState<State>({ kind: "idle" });

  function openDialog() {
    setState({ kind: "idle" });
    setOpen(true);
  }

  function closeDialog() {
    if (state.kind === "deleting") return; // don't dismiss mid-delete
    setOpen(false);
  }

  async function handleConfirm() {
    setState({ kind: "deleting" });
    const result = await deleteConversation(conversationId);
    if (result.ok) {
      setOpen(false);
      // Leave the now-deleted detail route for the list, then refresh so the
      // server components re-fetch and the row disappears.
      router.push("/conversations");
      router.refresh();
    } else {
      setState({ kind: "error", message: result.error });
    }
  }

  return (
    <div className="flex flex-wrap items-center gap-3">
      <Button
        type="button"
        variant="destructive"
        data-testid="delete-conversation-button"
        onClick={openDialog}
      >
        Delete conversation
      </Button>

      <ConfirmDialog
        open={open}
        title="Delete this conversation?"
        confirmLabel="Delete permanently"
        busyLabel="Deleting…"
        busy={state.kind === "deleting"}
        error={state.kind === "error" ? state.message : null}
        onConfirm={handleConfirm}
        onCancel={closeDialog}
        testId="delete-conversation"
      >
        This permanently deletes the conversation and its messages. This can&apos;t be
        undone.
      </ConfirmDialog>
    </div>
  );
}
