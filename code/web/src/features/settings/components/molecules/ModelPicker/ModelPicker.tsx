"use client";

import { Input } from "@/shared/components/ui/Input";
import { Label } from "@/shared/components/ui/Label";
import { Select, type SelectOption } from "@/shared/components/ui/Select";
import { Spinner } from "@/shared/components/ui/Spinner";

import type { ModelPickerProps } from "./ModelPicker.types";

/** Sentinel <option> value for "type a model not in the list". */
const CUSTOM = "__custom__";

/**
 * Model chooser for a provider: a dropdown of discovered models plus a "Custom…"
 * escape hatch for anything not listed, a Refresh control to re-fetch the list,
 * and inline loading/error feedback. Fully controlled — the parent owns `value`
 * and the model list; selecting "Custom…" clears the value so the free-text
 * input is ready to type. When no models are available (empty list / unreachable
 * provider) it degrades to a plain text input so a model can always be entered.
 */
export function ModelPicker({
  models,
  value,
  onChange,
  onRefresh,
  state,
  error,
  disabled = false,
}: ModelPickerProps) {
  const hasOptions = models.length > 0;
  const valueIsKnown = models.includes(value);
  // Show the free-text input when there are no options, or when the current
  // value is a custom one (not among the discovered models).
  const showCustomInput = !hasOptions || !valueIsKnown;
  const selectValue = valueIsKnown ? value : CUSTOM;
  // The label points at whichever control is the primary editable one.
  const controlId = showCustomInput ? "model-input" : "model-select";

  function handleSelect(next: string) {
    // Picking "Custom…" clears the field so the input is empty to type into;
    // picking a real model selects it.
    onChange(next === CUSTOM ? "" : next);
  }

  const modelOptions: SelectOption[] = [
    ...models.map((m) => ({ value: m, label: m })),
    { value: CUSTOM, label: "Custom…" },
  ];

  return (
    <div className="space-y-1.5">
      <div className="flex items-center justify-between gap-2">
        <Label htmlFor={controlId}>Model</Label>
        <button
          type="button"
          data-testid="refresh-models"
          onClick={onRefresh}
          disabled={disabled || state === "loading"}
          className="inline-flex items-center gap-1.5 text-xs font-medium text-accent-text transition-colors hover:text-accent disabled:cursor-not-allowed disabled:opacity-50"
        >
          {state === "loading" ? (
            <Spinner className="h-3.5 w-3.5" />
          ) : null}
          {state === "loading" ? "Loading…" : "Refresh models"}
        </button>
      </div>

      {hasOptions ? (
        <Select
          data-testid="model-select"
          aria-label="Model"
          options={modelOptions}
          value={selectValue}
          disabled={disabled}
          onChange={(value) => handleSelect(value)}
        />
      ) : null}

      {showCustomInput ? (
        <Input
          id="model-input"
          data-testid="model-input"
          value={value}
          disabled={disabled}
          onChange={(e) => onChange(e.target.value)}
          placeholder="e.g. qwen2.5, gemini-1.5-flash"
        />
      ) : null}

      {state === "error" && error ? (
        <p data-testid="models-error" className="text-xs text-warn">
          {error} You can still type a model name above.
        </p>
      ) : null}
    </div>
  );
}
