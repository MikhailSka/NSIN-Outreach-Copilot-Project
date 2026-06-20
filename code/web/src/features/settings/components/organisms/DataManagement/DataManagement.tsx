"use client";

import { useState } from "react";

import { Badge } from "@/shared/components/ui/Badge";
import { Button } from "@/shared/components/ui/Button";
import { ConfirmDialog } from "@/shared/components/ui/ConfirmDialog";

import { clearApiKey, resetHistory } from "../../../api/settings.actions";
import type {
  ClearKeyResult,
  ResetHistoryResult,
} from "../../../types/settings.types";

import type { DataManagementProps } from "./DataManagement.types";

type ResetState =
  | { kind: "idle" }
  | { kind: "confirming" }
  | { kind: "running" }
  | { kind: "done"; result: ResetHistoryResult }
  | { kind: "error"; message: string };

type ClearState =
  | { kind: "idle" }
  | { kind: "confirming" }
  | { kind: "running" }
  | { kind: "done"; result: ClearKeyResult }
  | { kind: "error"; message: string };

/**
 * FR-18 data-management surface: destructive controls, each behind a
 * {@link ConfirmDialog} that names the consequence before it runs.
 *
 * - **Reset history** — wipes all conversations & contacts (keeps profile, goals,
 *   settings); on success the route tree is revalidated by the action.
 * - **Clear stored API key** — nulls the active cloud provider's key (Gemini); on
 *   success the key shows as unset (the page revalidates).
 *
 * The third FR-18 control — **Remove installed model** — lives next to the FR-16
 * Download/pull control in {@link ProviderSettings} (Ollama only), where the live
 * model list it operates on is already discovered.
 */
export function DataManagement({ settings }: DataManagementProps) {
  const [resetState, setResetState] = useState<ResetState>({ kind: "idle" });
  const [clearState, setClearState] = useState<ClearState>({ kind: "idle" });

  // --- Reset history -------------------------------------------------------
  async function handleResetConfirm() {
    setResetState({ kind: "running" });
    const result = await resetHistory();
    if (result.ok) {
      setResetState({ kind: "done", result });
    } else {
      setResetState({ kind: "error", message: result.error });
    }
  }

  // --- Clear API key -------------------------------------------------------
  async function handleClearConfirm() {
    setClearState({ kind: "running" });
    const result = await clearApiKey("gemini");
    if (result.ok) {
      setClearState({ kind: "done", result });
    } else {
      setClearState({ kind: "error", message: result.error ?? "Could not clear the key." });
    }
  }

  const resetBusy = resetState.kind === "running";
  const clearBusy = clearState.kind === "running";

  return (
    <div data-testid="data-management" className="space-y-6 text-sm">
      {/* Reset history */}
      <div className="space-y-2">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <p className="font-medium text-fg">Reset history</p>
            <p className="text-xs leading-relaxed text-muted">
              Delete all conversations &amp; contacts. Your profile, goals, and settings
              stay; you&apos;ll re-import to repopulate.
            </p>
          </div>
          <Button
            type="button"
            variant="destructive"
            data-testid="reset-history-button"
            onClick={() => setResetState({ kind: "confirming" })}
          >
            Reset history
          </Button>
        </div>
        {resetState.kind === "done" && resetState.result.ok ? (
          <p data-testid="reset-history-result" className="text-xs font-medium text-good">
            History reset — removed {resetState.result.counts.conversations}{" "}
            conversation(s) and {resetState.result.counts.contacts} contact(s).
          </p>
        ) : null}
      </div>

      <hr className="border-line" />

      {/* Clear stored API key */}
      <div className="space-y-2">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <p className="font-medium text-fg">Clear stored API key</p>
            <p className="text-xs leading-relaxed text-muted">
              Remove the Gemini API key saved on this machine. Analysis that needs it
              will stop until you enter a key again.
            </p>
          </div>
          <div className="flex items-center gap-2">
            {settings.geminiKeySet ? (
              <Badge tone="green" data-testid="clear-key-status">
                Gemini key set
              </Badge>
            ) : (
              <Badge tone="slate" data-testid="clear-key-status">
                No key stored
              </Badge>
            )}
            <Button
              type="button"
              variant="destructive"
              data-testid="clear-key-button"
              onClick={() => setClearState({ kind: "confirming" })}
              disabled={!settings.geminiKeySet}
            >
              Clear key
            </Button>
          </div>
        </div>
        {clearState.kind === "done" ? (
          <p data-testid="clear-key-result" className="text-xs font-medium text-good">
            {clearState.result.cleared
              ? "Gemini key cleared — it now shows as unset."
              : "No stored key to clear."}
          </p>
        ) : null}
      </div>

      {/* Reset-history confirm */}
      <ConfirmDialog
        open={resetState.kind === "confirming" || resetBusy}
        testId="reset-history-confirm-dialog"
        title="Reset all history?"
        confirmLabel="Reset history"
        busyLabel="Resetting…"
        busy={resetBusy}
        error={resetState.kind === "error" ? resetState.message : null}
        onConfirm={handleResetConfirm}
        onCancel={() => setResetState({ kind: "idle" })}
      >
        This permanently deletes <span className="font-medium text-fg">all</span>{" "}
        conversations and contacts. Your profile, goals, and settings (provider, keys,
        Gmail connection) are kept — but you&apos;ll need to re-import your messages. This
        can&apos;t be undone.
      </ConfirmDialog>

      {/* Clear-key confirm */}
      <ConfirmDialog
        open={clearState.kind === "confirming" || clearBusy}
        testId="clear-key-confirm-dialog"
        title="Clear the stored API key?"
        confirmLabel="Clear key"
        busyLabel="Clearing…"
        busy={clearBusy}
        error={clearState.kind === "error" ? clearState.message : null}
        onConfirm={handleClearConfirm}
        onCancel={() => setClearState({ kind: "idle" })}
      >
        This removes the <span className="font-medium text-fg">Gemini</span> API
        key saved on this machine. Any AI action using Gemini will stop working until you
        enter a key again. Your conversations and settings are otherwise untouched.
      </ConfirmDialog>
    </div>
  );
}
