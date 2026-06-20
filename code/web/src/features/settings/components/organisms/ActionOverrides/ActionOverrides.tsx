"use client";

import { useCallback, useEffect, useMemo, useState } from "react";

import { Button } from "@/shared/components/ui/Button";

import { listModels, saveSettings } from "../../../api/settings.actions";
import { ACTION_LABELS } from "../../../lib/action-labels";
import {
  ACTION_IDS,
  type ActionId,
  type ActionOverrideInput,
  type Settings,
} from "../../../types/settings.types";
import {
  ActionOverrideEditor,
  type ActionDraft,
} from "../../molecules/ActionOverrideEditor";
import type { ModelPickerState } from "../../molecules/ModelPicker";

import type { ActionOverridesProps } from "./ActionOverrides.types";

type DraftMap = Record<ActionId, ActionDraft>;

type SaveState =
  | { kind: "idle" }
  | { kind: "saving" }
  | { kind: "saved" }
  | { kind: "nochange" }
  | { kind: "error"; message: string };

/** Build the initial draft map from the persisted per-action overrides. */
function initialDrafts(settings: Settings): DraftMap {
  const drafts = {} as DraftMap;
  for (const id of ACTION_IDS) {
    const persisted = settings.actionConfig[id];
    drafts[id] = {
      // Pre-fill the pinned model so the dropdown reflects what's saved; the
      // prompt text is never returned, so the textarea always starts empty.
      model: persisted?.model ?? "",
      customModel: false,
      prompt: "",
      promptDirty: false,
    };
  }
  return drafts;
}

/**
 * Diff one action's draft against its persisted override into the sparse keys to
 * send (FR-14). Returns `null` when nothing changed for the action (so it's
 * omitted from the payload, leaving the stored value untouched).
 *
 * - model: a changed pinned model is sent; clearing a previously-pinned model
 *   sends `""` (revert to default); no change is omitted.
 * - prompt: only when the user edited it — a non-empty value is sent; emptying a
 *   previously-set prompt sends `""` (revert to default); an untouched/empty prompt
 *   is omitted (the API never returned the text, so we never resend it blindly).
 */
function diffAction(
  draft: ActionDraft,
  persisted: Settings["actionConfig"][ActionId],
): ActionOverrideInput | null {
  const override: ActionOverrideInput = {};

  const draftModel = draft.model.trim();
  const persistedModel = persisted?.model ?? "";
  if (draftModel !== persistedModel) {
    // Either pin a new model, or clear a previously-pinned one with "".
    override.model = draftModel;
  }

  if (draft.promptDirty) {
    const draftPrompt = draft.prompt;
    const promptWasSet = Boolean(persisted?.promptSet);
    if (draftPrompt.trim().length > 0) {
      override.prompt = draftPrompt;
    } else if (promptWasSet) {
      override.prompt = ""; // clear the stored template → built-in default
    }
    // empty + not previously set → no-op, omit
  }

  return Object.keys(override).length > 0 ? override : null;
}

/**
 * FR-14 / ADR-015 per-action override surface. Renders one
 * {@link ActionOverrideEditor} per canonical AI action so EACH action can pin its
 * own model (defaulting to the global default) and/or override its prompt template.
 * The model dropdown is fed by the same live `/settings/models` discovery as the
 * global setting (fetched once here, for the global provider, and shared).
 *
 * A single Save assembles ONE sparse `action_config` map: only actions whose draft
 * differs from what's persisted are included, and within each only the changed keys —
 * an emptied model/prompt is sent as `""` to revert just that key, so the backend can
 * drop an emptied override back to the global default. Actions left untouched are
 * omitted entirely, so saving never disturbs them.
 */
export function ActionOverrides({ settings }: ActionOverridesProps) {
  const [drafts, setDrafts] = useState<DraftMap>(() => initialDrafts(settings));
  const [saveState, setSaveState] = useState<SaveState>({ kind: "idle" });

  // Shared model discovery for the global provider (the per-action dropdown source).
  const [models, setModels] = useState<string[]>([]);
  const [modelsState, setModelsState] = useState<ModelPickerState>("idle");
  const [modelsError, setModelsError] = useState<string | null>(null);

  const loadModels = useCallback(async () => {
    setModelsState("loading");
    setModelsError(null);
    const result = await listModels(settings.llmProvider);
    if (result.ok) {
      setModels(result.models);
      setModelsState("idle");
    } else {
      setModels([]);
      setModelsState("error");
      setModelsError(result.error);
    }
  }, [settings.llmProvider]);

  useEffect(() => {
    void loadModels();
  }, [loadModels]);

  const patchDraft = useCallback((id: ActionId, patch: Partial<ActionDraft>) => {
    setDrafts((prev) => ({ ...prev, [id]: { ...prev[id], ...patch } }));
    setSaveState({ kind: "idle" });
  }, []);

  // The sparse payload built from the current drafts (also tells us if anything changed).
  const pendingConfig = useMemo(() => {
    const config: Partial<Record<ActionId, ActionOverrideInput>> = {};
    for (const id of ACTION_IDS) {
      const override = diffAction(drafts[id], settings.actionConfig[id]);
      if (override) config[id] = override;
    }
    return config;
  }, [drafts, settings.actionConfig]);

  const changedCount = Object.keys(pendingConfig).length;

  async function handleSave() {
    if (changedCount === 0) {
      setSaveState({ kind: "nochange" });
      return;
    }
    setSaveState({ kind: "saving" });
    const result = await saveSettings({ actionConfig: pendingConfig });
    if (result.ok) {
      setSaveState({ kind: "saved" });
    } else {
      setSaveState({ kind: "error", message: result.error });
    }
  }

  const disabled = saveState.kind === "saving";

  return (
    <div data-testid="action-overrides" className="space-y-5">
      <p className="text-sm leading-relaxed text-muted">
        Each AI action uses the{" "}
        <span className="font-medium text-fg-soft">
          global default ({settings.llmProvider} / {settings.llmModel})
        </span>{" "}
        unless you override it below. Pin a different model or a custom prompt for any
        single action; leave an action untouched to keep using the default.
      </p>

      <div className="space-y-4">
        {ACTION_IDS.map((id) => (
          <ActionOverrideEditor
            key={id}
            actionId={id}
            label={ACTION_LABELS[id].label}
            description={ACTION_LABELS[id].description}
            defaultModel={settings.llmModel}
            persisted={settings.actionConfig[id]}
            draft={drafts[id]}
            onChange={(patch) => patchDraft(id, patch)}
            models={models}
            modelsState={modelsState}
            modelsError={modelsError}
            onRefreshModels={() => void loadModels()}
            disabled={disabled}
          />
        ))}
      </div>

      <div className="flex flex-wrap items-center gap-3">
        <Button
          type="button"
          data-testid="save-action-overrides"
          onClick={handleSave}
          disabled={disabled}
        >
          {saveState.kind === "saving" ? "Saving…" : "Save per-action settings"}
        </Button>
        {changedCount > 0 && saveState.kind !== "saving" ? (
          <span data-testid="action-overrides-pending" className="text-xs text-muted">
            {changedCount} unsaved change{changedCount === 1 ? "" : "s"}
          </span>
        ) : null}
        {saveState.kind === "saved" ? (
          <span data-testid="action-overrides-saved" className="text-sm font-medium text-good">
            Saved.
          </span>
        ) : null}
        {saveState.kind === "nochange" ? (
          <span data-testid="action-overrides-nochange" className="text-sm text-muted">
            No changes to save.
          </span>
        ) : null}
        {saveState.kind === "error" ? (
          <span data-testid="action-overrides-error" className="text-sm text-bad">
            {saveState.message}
          </span>
        ) : null}
      </div>
    </div>
  );
}
