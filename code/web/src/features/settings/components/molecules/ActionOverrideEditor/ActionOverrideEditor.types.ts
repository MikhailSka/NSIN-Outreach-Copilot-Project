import type { ActionId, ActionOverrideView } from "../../../types/settings.types";
import type { ModelPickerState } from "../ModelPicker";

/**
 * The draft edit state for one action's override, owned by the parent grid so it
 * can build the single sparse `action_config` payload on save. All fields are the
 * user's current intent (not yet persisted):
 *
 * - `model` — the per-action model; `""` means "use the global default".
 * - `customModel` — whether the user chose "Custom…" (so the free-text model input
 *   shows even though `model` is momentarily empty), vs "(use global default)".
 * - `prompt` — the override template text; `""` means "use the built-in default".
 * - `promptDirty` — whether the user edited the prompt this session. Drives whether
 *   an empty prompt is sent as an explicit CLEAR (`""`) vs left untouched, since the
 *   API never returns the stored text to pre-fill the textarea.
 */
export interface ActionDraft {
  model: string;
  customModel: boolean;
  prompt: string;
  promptDirty: boolean;
}

export interface ActionOverrideEditorProps {
  /** The canonical action id this editor configures (ADR-015). */
  actionId: ActionId;
  /** Human label + one-line description for the action (a UI concern). */
  label: string;
  description: string;
  /** The global default model, shown as the "inherit" option's hint. */
  defaultModel: string;
  /** The persisted override (from `GET /settings`), or `undefined` when inheriting. */
  persisted: ActionOverrideView | undefined;
  /** The current draft edit state (controlled by the parent). */
  draft: ActionDraft;
  /** Patch this action's draft (merged into the parent's per-action draft map). */
  onChange: (patch: Partial<ActionDraft>) => void;
  /** Live-discovered models for the global provider (shared dropdown source). */
  models: string[];
  /** Loading/error state of {@link models}. */
  modelsState: ModelPickerState;
  /** Error text when the model catalog could not be read. */
  modelsError?: string | null;
  /** Re-fetch the model list. */
  onRefreshModels: () => void;
  /** Disable all controls (e.g. while saving). */
  disabled?: boolean;
}
