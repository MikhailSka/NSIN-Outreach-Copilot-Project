import type { ReactNode } from "react";

import { Label } from "../Label";

interface FieldProps {
  /** The id of the control this field labels (wires label htmlFor → control id). */
  htmlFor: string;
  label: string;
  /** Optional helper / hint text shown under the label. */
  hint?: string;
  children: ReactNode;
}

/** A labelled form field: <Label> + optional hint + the control passed as children. */
export function Field({ htmlFor, label, hint, children }: FieldProps) {
  return (
    <div className="space-y-1.5">
      <Label htmlFor={htmlFor}>{label}</Label>
      {hint ? <p className="text-xs leading-relaxed text-muted">{hint}</p> : null}
      {children}
    </div>
  );
}
