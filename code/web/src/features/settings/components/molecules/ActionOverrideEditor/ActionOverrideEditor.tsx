"use client";

import { Badge } from "@/shared/components/ui/Badge";
import { Button } from "@/shared/components/ui/Button";
import { Label } from "@/shared/components/ui/Label";
import { Select, type SelectOption } from "@/shared/components/ui/Select";
import { Spinner } from "@/shared/components/ui/Spinner";
import { Textarea } from "@/shared/components/ui/Textarea";
import { selectClassName } from "@/shared/lib/control-styles";

import type { ActionOverrideEditorProps } from "./ActionOverrideEditor.types";

/** Sentinel <option> value meaning "inherit the global default model". */
const INHERIT = "__inherit__";
/** Sentinel <option> value meaning "type a model not in the discovered list". */
const CUSTOM = "__custom__";

/**
 * Per-action provider/model/prompt override editor for ONE AI action (FR-14 /
 * ADR-015). Two controls:
 *
 * - **Model dropdown** — defaults to "(use global default)"; choosing a discovered
 *   model (live from the same `/settings/models` discovery as the global setting)
 *   or a custom tag pins it for just this action. The provider always follows the
 *   global default — only the model is overridable per action in this UI.
 * - **Prompt-override editor** — a textarea whose emptiness means "use the built-in
 *   default". Since the API never returns the stored template, a badge reports the
 *   persisted state (custom set vs default) and the textarea starts blank; typing
 *   replaces the template, "Clear override" reverts to the default.
 *
 * Fully controlled: the parent owns the draft and assembles the sparse payload.
 * An override row that ends up fully default sends nothing for this action (the
 * parent diffs), reverting it to the global default.
 */
export function ActionOverrideEditor({
  actionId,
  label,
  description,
  defaultModel,
  persisted,
  draft,
  onChange,
  models,
  modelsState,
  modelsError,
  onRefreshModels,
  disabled = false,
}: ActionOverrideEditorProps) {
  const hasModel = draft.model.trim().length > 0;
  const modelKnown = models.includes(draft.model);
  // Show the free-text input when a custom tag is pinned (not among the discovered
  // options), or the user picked "Custom…" and hasn't typed a value yet.
  const showCustomInput = (hasModel && !modelKnown) || (!hasModel && draft.customModel);
  // The dropdown sits on "(use global default)" only when nothing is pinned AND the
  // user hasn't chosen Custom; a known model selects itself; otherwise Custom.
  const selectValue = !hasModel && !draft.customModel ? INHERIT : modelKnown ? draft.model : CUSTOM;

  // The badge reflects the *persisted* override state (the source of truth the
  // user is changing), independent of the unsaved draft.
  const modelOverridden = Boolean(persisted?.model);
  const promptSet = Boolean(persisted?.promptSet);
  const overrides = modelOverridden || promptSet;

  function handleSelect(next: string) {
    if (next === INHERIT || next === CUSTOM) {
      // Both clear the pinned model: INHERIT means use the global default, and
      // CUSTOM empties the field so the free-text input is ready to type into.
      // (They differ only in which control then shows — see `showCustomInput`.)
      onChange({ model: "", customModel: next === CUSTOM });
    } else {
      onChange({ model: next, customModel: false });
    }
  }

  const promptInputId = `prompt-${actionId}`;

  const modelOptions: SelectOption[] = [
    { value: INHERIT, label: `(use global default — ${defaultModel})` },
    ...models.map((m) => ({ value: m, label: m })),
    { value: CUSTOM, label: "Custom…" },
  ];

  return (
    <div
      data-testid={`action-override-${actionId}`}
      className="glass space-y-4 rounded-[18px] p-5"
    >
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div>
          <p className="text-sm font-semibold text-fg">{label}</p>
          <p className="text-xs leading-relaxed text-muted">{description}</p>
        </div>
        {overrides ? (
          <Badge tone="indigo" data-testid={`action-override-badge-${actionId}`}>
            Overrides default
          </Badge>
        ) : (
          <Badge tone="slate" data-testid={`action-inherits-badge-${actionId}`}>
            Using default
          </Badge>
        )}
      </div>

      {/* Model override */}
      <div className="space-y-1.5">
        <div className="flex items-center justify-between gap-2">
          <Label htmlFor={showCustomInput ? `${promptInputId}-model-input` : `${promptInputId}-model-select`}>
            Model
          </Label>
          <button
            type="button"
            data-testid={`action-refresh-models-${actionId}`}
            onClick={onRefreshModels}
            disabled={disabled || modelsState === "loading"}
            className="inline-flex items-center gap-1.5 text-xs font-medium text-accent-text transition-colors hover:text-accent disabled:cursor-not-allowed disabled:opacity-50"
          >
            {modelsState === "loading" ? <Spinner className="h-3.5 w-3.5" /> : null}
            {modelsState === "loading" ? "Loading…" : "Refresh"}
          </button>
        </div>
        <Select
          data-testid={`action-model-select-${actionId}`}
          aria-label="Model"
          options={modelOptions}
          value={selectValue}
          disabled={disabled}
          onChange={(value) => handleSelect(value)}
        />
        {showCustomInput ? (
          <input
            id={`${promptInputId}-model-input`}
            data-testid={`action-model-input-${actionId}`}
            className={`${selectClassName} placeholder:text-muted-soft`}
            value={draft.model}
            disabled={disabled}
            onChange={(e) => onChange({ model: e.target.value })}
            placeholder="e.g. qwen2.5:1.5b"
          />
        ) : null}
        {modelsState === "error" && modelsError ? (
          <p
            data-testid={`action-models-error-${actionId}`}
            className="text-xs text-warn"
          >
            {modelsError} You can still type a model name.
          </p>
        ) : null}
      </div>

      {/* Prompt override */}
      <div className="space-y-1.5">
        <div className="flex items-center justify-between gap-2">
          <Label htmlFor={promptInputId}>Prompt override</Label>
          <span
            data-testid={`action-prompt-status-${actionId}`}
            className={`text-xs font-medium ${promptSet ? "text-accent-text" : "text-muted"}`}
          >
            {promptSet ? "Custom prompt set" : "Using built-in default"}
          </span>
        </div>
        <Textarea
          id={promptInputId}
          data-testid={`action-prompt-input-${actionId}`}
          rows={3}
          value={draft.prompt}
          disabled={disabled}
          onChange={(e) => onChange({ prompt: e.target.value, promptDirty: true })}
          placeholder={
            promptSet
              ? "A custom prompt is saved (not shown). Type to replace it, or clear it below."
              : "Leave blank to use the built-in prompt, or type a custom one to override it."
          }
        />
        <div className="flex items-center justify-between gap-2">
          <p className="text-xs leading-relaxed text-muted">
            The saved prompt text isn&apos;t shown for privacy. An empty box keeps the
            built-in default.
          </p>
          {promptSet || draft.prompt.length > 0 ? (
            <Button
              type="button"
              variant="ghost"
              data-testid={`action-prompt-clear-${actionId}`}
              onClick={() => onChange({ prompt: "", promptDirty: true })}
              disabled={disabled}
              className="shrink-0 px-2 py-1 text-xs"
            >
              Clear override
            </Button>
          ) : null}
        </div>
      </div>
    </div>
  );
}
