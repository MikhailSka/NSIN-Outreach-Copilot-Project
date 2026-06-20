"use client";

import { useState } from "react";

import { Button } from "@/shared/components/ui/Button";
import { Field } from "@/shared/components/ui/Field";
import { ModelRunMenu } from "@/shared/components/ui/ModelRunMenu";
import { Select, type SelectOption } from "@/shared/components/ui/Select";
import { Spinner } from "@/shared/components/ui/Spinner";

import type { DraftTone } from "../../../types/drafting.types";

import type { ToneRegenerateProps } from "./ToneRegenerate.types";

const toneOptions: SelectOption[] = [
  { value: "warm_professional", label: "Warm professional" },
  { value: "formal", label: "Formal" },
  { value: "casual", label: "Casual" },
];

/**
 * FR-07 tone + regenerate control: a tone <select> and a Regenerate button. The
 * selected tone and the in-flight / error states are owned by the parent
 * organism (`DraftReview`); this molecule just renders them and reports intent.
 */
export function ToneRegenerate({
  tone,
  onRegenerate,
  pending,
  error,
}: ToneRegenerateProps) {
  const [selected, setSelected] = useState<DraftTone>(tone);

  return (
    <div data-testid="draft-tone-regenerate" className="space-y-3">
      <div className="flex flex-wrap items-end gap-3">
        <div className="min-w-[12rem] flex-1">
          <Field htmlFor="draft-tone" label="Tone">
            <Select
              data-testid="draft-tone"
              aria-label="Tone"
              options={toneOptions}
              value={selected}
              disabled={pending}
              onChange={(value) => setSelected(value as DraftTone)}
            />
          </Field>
        </div>
        {pending ? (
          <Button
            type="button"
            variant="secondary"
            data-testid="draft-regenerate"
            disabled
          >
            <Spinner /> Regenerating…
          </Button>
        ) : (
          // ▾ regenerates on a SPECIFIC model (FR-14); the main button uses the default.
          <ModelRunMenu
            label="Regenerate"
            data-testid="draft-regenerate-menu"
            onRun={(override) => onRegenerate(selected, override)}
          />
        )}
      </div>
      {error ? (
        <div
          data-testid="draft-regenerate-error"
          role="alert"
          className="flex items-start gap-2 rounded-[12px] border border-bad/40 bg-bad/10 px-3.5 py-2.5 text-sm text-bad"
        >
          <svg
            width="18"
            height="18"
            viewBox="0 0 24 24"
            fill="none"
            stroke="currentColor"
            strokeWidth="2"
            strokeLinecap="round"
            strokeLinejoin="round"
            className="mt-px shrink-0"
            aria-hidden="true"
          >
            <circle cx="12" cy="12" r="10" />
            <line x1="12" y1="8" x2="12" y2="12" />
            <line x1="12" y1="16" x2="12.01" y2="16" />
          </svg>
          <span>
            <strong className="font-semibold">Regenerate didn’t replace the draft.</strong>{" "}
            {error}
          </span>
        </div>
      ) : null}
    </div>
  );
}
