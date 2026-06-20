"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";

import { Button } from "@/shared/components/ui/Button";

import { archiveConversation } from "../../../api/tracking.actions";

interface ArchiveButtonProps {
  conversationId: string;
}

type State =
  | { kind: "idle" }
  | { kind: "archiving" }
  | { kind: "archived" }
  | { kind: "error"; message: string };

/**
 * Archive a conversation (status=closed) via the `archiveConversation` Server
 * Action. Shows a confirmation on success and surfaces the API error (including
 * the 422 close-without-outcome message) inline.
 */
export function ArchiveButton({ conversationId }: ArchiveButtonProps) {
  const router = useRouter();
  const [state, setState] = useState<State>({ kind: "idle" });

  async function handleArchive() {
    setState({ kind: "archiving" });
    const result = await archiveConversation(conversationId);
    if (result.ok) {
      setState({ kind: "archived" });
      router.refresh(); // reflect the closed status across the page
    } else {
      setState({ kind: "error", message: result.error });
    }
  }

  return (
    <div className="flex flex-wrap items-center gap-3">
      <Button
        type="button"
        variant="secondary"
        data-testid="archive-button"
        onClick={handleArchive}
        disabled={state.kind === "archiving"}
      >
        {state.kind === "archiving" ? "Archiving…" : "Archive"}
      </Button>
      {state.kind === "archived" ? (
        <span data-testid="archive-confirm" className="text-sm font-medium text-good">
          Archived.
        </span>
      ) : null}
      {state.kind === "error" ? (
        <span data-testid="archive-error" className="text-sm text-bad">
          {state.message}
        </span>
      ) : null}
    </div>
  );
}
