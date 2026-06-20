"use client";

import { useEffect, useState } from "react";

import { Button } from "@/shared/components/ui/Button";
import { ConfirmDialog } from "@/shared/components/ui/ConfirmDialog";
import { Select, type SelectOption } from "@/shared/components/ui/Select";

import type { OllamaModelRemoveProps } from "./OllamaModelRemove.types";

/**
 * Remove an installed Ollama model (FR-18) — the mirror of {@link OllamaModelDownload},
 * shown next to it (Ollama only). Pick an installed tag from the live-discovered
 * list and Remove; a confirm dialog names the consequence (reclaims disk, drops the
 * tag) before the parent calls the remove action and refreshes the list. The parent
 * owns the in-flight flag and result so the dropdown updates once a removal succeeds.
 * When no models are installed it renders nothing — there's nothing to remove.
 */
export function OllamaModelRemove({
  models,
  onRemove,
  removing,
  result,
  disabled = false,
}: OllamaModelRemoveProps) {
  const [selected, setSelected] = useState("");
  const [confirmOpen, setConfirmOpen] = useState(false);

  // Keep the selection valid as the installed list changes (e.g. after a pull /
  // remove refresh): default to the first tag, and drop a selection that's gone.
  useEffect(() => {
    setSelected((prev) => (prev && models.includes(prev) ? prev : (models[0] ?? "")));
  }, [models]);

  if (models.length === 0) return null;

  const busy = removing || disabled;

  const modelOptions: SelectOption[] = models.map((m) => ({ value: m, label: m }));

  function openConfirm() {
    if (!selected) return;
    setConfirmOpen(true);
  }

  function handleConfirm() {
    onRemove(selected);
    setConfirmOpen(false);
  }

  return (
    <div
      data-testid="ollama-model-remove"
      className="glass space-y-2.5 rounded-[14px] p-4"
    >
      <p className="text-xs font-medium text-fg-soft">Remove an installed model</p>
      <div className="flex flex-wrap items-center gap-2">
        <div className="w-full max-w-xs">
          <Select
            data-testid="ollama-remove-select"
            aria-label="Installed model to remove"
            options={modelOptions}
            value={selected}
            disabled={busy}
            onChange={(value) => setSelected(value)}
          />
        </div>
        <Button
          type="button"
          variant="destructive"
          data-testid="ollama-remove"
          onClick={openConfirm}
          disabled={busy || selected.length === 0}
        >
          {removing ? "Removing…" : "Remove"}
        </Button>
      </div>

      {!removing && result ? (
        <p
          data-testid="ollama-remove-result"
          className={
            result.ok ? "text-xs font-medium text-good" : "text-xs text-bad"
          }
        >
          {result.ok
            ? `✓ Removed ${result.model}.`
            : `✗ ${result.error ?? "Remove failed."}`}
        </p>
      ) : null}

      <ConfirmDialog
        open={confirmOpen}
        testId="ollama-remove-confirm-dialog"
        title="Remove this model?"
        confirmLabel="Remove"
        busyLabel="Removing…"
        busy={removing}
        onConfirm={handleConfirm}
        onCancel={() => setConfirmOpen(false)}
      >
        This deletes <span className="font-medium text-fg">{selected}</span> from
        your local Ollama, reclaiming its disk space. You can download it again later. It
        won&apos;t affect any conversations.
      </ConfirmDialog>
    </div>
  );
}
