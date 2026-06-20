"use client";

import { useState, type FormEvent, type ReactNode } from "react";

import { Button } from "@/shared/components/ui/Button";
import { Label } from "@/shared/components/ui/Label";
import { Textarea } from "@/shared/components/ui/Textarea";
import { checkboxClassName } from "@/shared/lib/control-styles";
import { listToText, parseList } from "@/shared/lib/list";

import { saveGoals } from "../../../api/profile.actions";
import type { Goals } from "../../../types/profile.types";

interface GoalsFormProps {
  goals: Goals;
}

type Status =
  | { kind: "idle" }
  | { kind: "saving" }
  | { kind: "saved" }
  | { kind: "error"; message: string };

const listHint = "One per line, or comma-separated.";

interface RequirementProps {
  field: string;
  required: boolean;
}

/** A small Required/Optional marker rendered next to a goals field's label. */
function Requirement({ field, required }: RequirementProps) {
  return (
    <span
      data-testid={`goals-${field}-requirement`}
      className={`rounded-full px-2 py-0.5 text-[11px] font-medium ${
        required ? "bg-accent-soft text-accent-text" : "bg-inset text-muted"
      }`}
    >
      {required ? "Required" : "Optional"}
    </span>
  );
}

interface LabelledFieldProps {
  htmlFor: string;
  label: string;
  field: string;
  required: boolean;
  hint?: string;
  children: ReactNode;
}

/** A labelled field with a Required/Optional marker on the same row as the label. */
function LabelledField({ htmlFor, label, field, required, hint, children }: LabelledFieldProps) {
  return (
    <div className="space-y-1.5">
      <div className="flex items-center justify-between">
        <Label htmlFor={htmlFor}>{label}</Label>
        <Requirement field={field} required={required} />
      </div>
      {hint ? <p className="text-xs text-muted">{hint}</p> : null}
      {children}
    </div>
  );
}

export function GoalsForm({ goals }: GoalsFormProps) {
  const [targetRoles, setTargetRoles] = useState(listToText(goals.targetRoles));
  const [avoidRoles, setAvoidRoles] = useState(listToText(goals.avoidRoles));
  const [priorities, setPriorities] = useState(listToText(goals.priorities));
  const [dealBreakers, setDealBreakers] = useState(listToText(goals.dealBreakers));
  const [allowExceptions, setAllowExceptions] = useState(goals.allowStrategicExceptions);
  const [notes, setNotes] = useState(goals.notes ?? "");
  const [status, setStatus] = useState<Status>({ kind: "idle" });

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setStatus({ kind: "saving" });

    const result = await saveGoals({
      targetRoles: parseList(targetRoles),
      avoidRoles: parseList(avoidRoles),
      priorities: parseList(priorities),
      dealBreakers: parseList(dealBreakers),
      allowStrategicExceptions: allowExceptions,
      notes: notes.trim() ? notes.trim() : undefined,
    });

    if (result.ok) {
      setStatus({ kind: "saved" });
    } else {
      setStatus({ kind: "error", message: result.error });
    }
  }

  return (
    <form data-testid="goals-form" onSubmit={handleSubmit} className="space-y-5">
      <LabelledField htmlFor="goals-target-roles" label="Target roles" field="target-roles" required hint={listHint}>
        <Textarea
          id="goals-target-roles"
          data-testid="goals-target-roles"
          rows={3}
          value={targetRoles}
          onChange={(e) => setTargetRoles(e.target.value)}
          placeholder="Solution Architect, Cloud Architect"
        />
      </LabelledField>

      <LabelledField htmlFor="goals-avoid-roles" label="Roles to avoid" field="avoid-roles" required={false} hint={listHint}>
        <Textarea
          id="goals-avoid-roles"
          data-testid="goals-avoid-roles"
          rows={3}
          value={avoidRoles}
          onChange={(e) => setAvoidRoles(e.target.value)}
          placeholder="Pure sales, Support L1"
        />
      </LabelledField>

      <LabelledField htmlFor="goals-priorities" label="Priorities" field="priorities" required={false} hint={listHint}>
        <Textarea
          id="goals-priorities"
          data-testid="goals-priorities"
          rows={3}
          value={priorities}
          onChange={(e) => setPriorities(e.target.value)}
          placeholder="remote, growth, mentorship"
        />
      </LabelledField>

      <LabelledField htmlFor="goals-deal-breakers" label="Deal-breakers" field="deal-breakers" required={false} hint={listHint}>
        <Textarea
          id="goals-deal-breakers"
          data-testid="goals-deal-breakers"
          rows={3}
          value={dealBreakers}
          onChange={(e) => setDealBreakers(e.target.value)}
          placeholder="on-site only, no visa support"
        />
      </LabelledField>

      <div className="flex items-start gap-2">
        <input
          id="goals-allow-exceptions"
          data-testid="goals-allow-exceptions"
          type="checkbox"
          className={`mt-1 ${checkboxClassName}`}
          checked={allowExceptions}
          onChange={(e) => setAllowExceptions(e.target.checked)}
        />
        <label htmlFor="goals-allow-exceptions" className="text-sm text-fg-soft">
          Allow strategic exceptions
          <span className="block text-xs text-muted">
            Surface exceptional opportunities even if they fall outside the targets above.
          </span>
        </label>
      </div>

      <LabelledField htmlFor="goals-notes" label="Notes" field="notes" required={false} hint="Free-form context for the copilot.">
        <Textarea
          id="goals-notes"
          data-testid="goals-notes"
          rows={3}
          value={notes}
          onChange={(e) => setNotes(e.target.value)}
          placeholder="Anything else the copilot should weigh."
        />
      </LabelledField>

      <div className="flex items-center gap-3">
        <Button type="submit" data-testid="goals-submit" disabled={status.kind === "saving"}>
          {status.kind === "saving" ? "Saving…" : "Save goals"}
        </Button>
        {status.kind === "saved" ? (
          <span data-testid="goals-success" className="text-sm font-medium text-good">
            Goals saved.
          </span>
        ) : null}
        {status.kind === "error" ? (
          <span data-testid="goals-error" className="text-sm text-bad">
            {status.message}
          </span>
        ) : null}
      </div>
    </form>
  );
}
