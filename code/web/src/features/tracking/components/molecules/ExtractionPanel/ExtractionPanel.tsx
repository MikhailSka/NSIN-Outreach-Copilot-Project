"use client";

import { useRouter } from "next/navigation";
import { useState, type FormEvent } from "react";

import { Badge } from "@/shared/components/ui/Badge";
import { Button } from "@/shared/components/ui/Button";
import { Field } from "@/shared/components/ui/Field";
import { Input } from "@/shared/components/ui/Input";
import { Select, type SelectOption } from "@/shared/components/ui/Select";
import { Textarea } from "@/shared/components/ui/Textarea";

import { editExtraction } from "../../../api/tracking.actions";
import {
  employmentTypeLabels,
  remoteLabels,
  seniorityLabels,
} from "../../../lib/labels";
import type {
  EmploymentType,
  Extraction,
  ExtractionPatch,
  RemoteMode,
  Seniority,
} from "../../../types/tracking.types";

interface ExtractionPanelProps {
  conversationId: string;
  extraction: Extraction | null;
}

type State =
  | { kind: "idle" }
  | { kind: "saving" }
  | { kind: "error"; message: string };

const seniorityValues = Object.keys(seniorityLabels) as Seniority[];
const employmentValues = Object.keys(employmentTypeLabels) as EmploymentType[];
const remoteValues = Object.keys(remoteLabels) as RemoteMode[];

const seniorityOptions: SelectOption[] = seniorityValues.map((value) => ({
  value,
  label: seniorityLabels[value],
}));
const employmentOptions: SelectOption[] = employmentValues.map((value) => ({
  value,
  label: employmentTypeLabels[value],
}));
const remoteOptions: SelectOption[] = remoteValues.map((value) => ({
  value,
  label: remoteLabels[value],
}));

/** Render a value, falling back to an em dash when missing. */
function show(value: string | null | undefined): string {
  return value && value.length > 0 ? value : "—";
}

/** Split a comma-separated list into trimmed, non-empty items. */
function parseList(value: string): string[] {
  return value
    .split(",")
    .map((item) => item.trim())
    .filter((item) => item.length > 0);
}

/** A labelled read-only field for the summary view. */
function ReadField({ label, value }: { label: string; value: string }) {
  return (
    <div>
      <dt className="text-xs font-medium uppercase tracking-wide text-muted">{label}</dt>
      <dd className="text-sm text-fg-soft">{value}</dd>
    </div>
  );
}

interface EditState {
  hiringCompany: string;
  recruiterCompany: string;
  roleTitle: string;
  recruiterName: string;
  seniority: Seniority | "";
  employmentType: EmploymentType | "";
  location: string;
  remote: RemoteMode | "";
  compensation: string;
  summary: string;
  techStack: string;
  keyPoints: string;
}

/** Seed the edit form from the persisted extraction. */
function seed(extraction: Extraction): EditState {
  return {
    hiringCompany: extraction.hiringCompany ?? "",
    recruiterCompany: extraction.recruiterCompany ?? "",
    roleTitle: extraction.roleTitle ?? "",
    recruiterName: extraction.recruiterName ?? "",
    seniority: extraction.seniority ?? "",
    employmentType: extraction.employmentType ?? "",
    location: extraction.location ?? "",
    remote: extraction.remote ?? "",
    compensation: extraction.compensation ?? "",
    summary: extraction.summary ?? "",
    techStack: extraction.techStack.join(", "),
    keyPoints: extraction.keyPoints.join(", "),
  };
}

/**
 * FR-05 extracted-details surface. Shows the structured fields and, behind an
 * Edit affordance, an inline form that PATCHes only the changed fields via
 * `editExtraction` (letting the user fix e.g. an "Unknown company"). An "edited"
 * marker is shown once the extraction has been hand-edited.
 */
export function ExtractionPanel({ conversationId, extraction }: ExtractionPanelProps) {
  const router = useRouter();
  const [editing, setEditing] = useState(false);
  const [form, setForm] = useState<EditState | null>(null);
  const [state, setState] = useState<State>({ kind: "idle" });

  if (extraction === null) {
    return (
      <p data-testid="extraction-empty" className="text-sm text-muted">
        No extracted details yet — click Analyze to pull structured fields from the thread.
      </p>
    );
  }

  function startEditing() {
    if (extraction === null) return;
    setForm(seed(extraction));
    setState({ kind: "idle" });
    setEditing(true);
  }

  function update<K extends keyof EditState>(key: K, value: EditState[K]) {
    setForm((prev) => (prev ? { ...prev, [key]: value } : prev));
  }

  /** Build a patch containing only the fields the user actually changed. */
  function diff(next: EditState, current: Extraction): ExtractionPatch {
    const patch: ExtractionPatch = {};
    if (next.hiringCompany !== (current.hiringCompany ?? "")) {
      patch.hiringCompany = next.hiringCompany;
    }
    if (next.recruiterCompany !== (current.recruiterCompany ?? "")) {
      patch.recruiterCompany = next.recruiterCompany;
    }
    if (next.roleTitle !== (current.roleTitle ?? "")) patch.roleTitle = next.roleTitle;
    if (next.recruiterName !== (current.recruiterName ?? "")) {
      patch.recruiterName = next.recruiterName;
    }
    if (next.seniority !== (current.seniority ?? "")) {
      patch.seniority = next.seniority ? next.seniority : null;
    }
    if (next.employmentType !== (current.employmentType ?? "")) {
      patch.employmentType = next.employmentType ? next.employmentType : null;
    }
    if (next.location !== (current.location ?? "")) patch.location = next.location;
    if (next.remote !== (current.remote ?? "")) {
      patch.remote = next.remote ? next.remote : null;
    }
    if (next.compensation !== (current.compensation ?? "")) {
      patch.compensation = next.compensation;
    }
    if (next.summary !== (current.summary ?? "")) patch.summary = next.summary;
    if (next.techStack !== current.techStack.join(", ")) {
      patch.techStack = parseList(next.techStack);
    }
    if (next.keyPoints !== current.keyPoints.join(", ")) {
      patch.keyPoints = parseList(next.keyPoints);
    }
    return patch;
  }

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (form === null || extraction === null) return;

    const patch = diff(form, extraction);
    if (Object.keys(patch).length === 0) {
      setEditing(false);
      return;
    }

    setState({ kind: "saving" });
    const result = await editExtraction(conversationId, patch);
    if (result.ok) {
      setState({ kind: "idle" });
      setEditing(false);
      router.refresh(); // reflect the saved fields in the read view
    } else {
      setState({ kind: "error", message: result.error });
    }
  }

  if (editing && form !== null) {
    return (
      <form data-testid="extraction-form" onSubmit={handleSubmit} className="space-y-4">
        <div className="grid gap-4 sm:grid-cols-2">
          <Field htmlFor="extraction-hiring-company" label="Hiring company">
            <Input
              id="extraction-hiring-company"
              data-testid="extraction-hiring-company"
              value={form.hiringCompany}
              onChange={(e) => update("hiringCompany", e.target.value)}
              placeholder="e.g. Brownells Europe"
            />
          </Field>
          <Field htmlFor="extraction-role-title" label="Role title">
            <Input
              id="extraction-role-title"
              data-testid="extraction-role-title"
              value={form.roleTitle}
              onChange={(e) => update("roleTitle", e.target.value)}
            />
          </Field>
          <Field htmlFor="extraction-recruiter-name" label="Recruiter name">
            <Input
              id="extraction-recruiter-name"
              data-testid="extraction-recruiter-name"
              value={form.recruiterName}
              onChange={(e) => update("recruiterName", e.target.value)}
            />
          </Field>
          <Field htmlFor="extraction-recruiter-company" label="Recruiter company">
            <Input
              id="extraction-recruiter-company"
              data-testid="extraction-recruiter-company"
              value={form.recruiterCompany}
              onChange={(e) => update("recruiterCompany", e.target.value)}
            />
          </Field>
          <Field htmlFor="extraction-seniority" label="Seniority">
            <Select
              data-testid="extraction-seniority"
              aria-label="Seniority"
              options={seniorityOptions}
              placeholder="—"
              value={form.seniority}
              onChange={(value) => update("seniority", value as Seniority | "")}
            />
          </Field>
          <Field htmlFor="extraction-employment-type" label="Employment type">
            <Select
              data-testid="extraction-employment-type"
              aria-label="Employment type"
              options={employmentOptions}
              placeholder="—"
              value={form.employmentType}
              onChange={(value) =>
                update("employmentType", value as EmploymentType | "")
              }
            />
          </Field>
          <Field htmlFor="extraction-location" label="Location">
            <Input
              id="extraction-location"
              data-testid="extraction-location"
              value={form.location}
              onChange={(e) => update("location", e.target.value)}
            />
          </Field>
          <Field htmlFor="extraction-remote" label="Remote">
            <Select
              data-testid="extraction-remote"
              aria-label="Remote"
              options={remoteOptions}
              placeholder="—"
              value={form.remote}
              onChange={(value) => update("remote", value as RemoteMode | "")}
            />
          </Field>
          <Field htmlFor="extraction-compensation" label="Compensation">
            <Input
              id="extraction-compensation"
              data-testid="extraction-compensation"
              value={form.compensation}
              onChange={(e) => update("compensation", e.target.value)}
            />
          </Field>
        </div>

        <Field htmlFor="extraction-tech-stack" label="Tech stack" hint="Comma-separated.">
          <Input
            id="extraction-tech-stack"
            data-testid="extraction-tech-stack"
            value={form.techStack}
            onChange={(e) => update("techStack", e.target.value)}
            placeholder="Azure, Terraform, Kubernetes"
          />
        </Field>

        <Field htmlFor="extraction-key-points" label="Key points" hint="Comma-separated.">
          <Input
            id="extraction-key-points"
            data-testid="extraction-key-points"
            value={form.keyPoints}
            onChange={(e) => update("keyPoints", e.target.value)}
          />
        </Field>

        <Field htmlFor="extraction-summary" label="Summary">
          <Textarea
            id="extraction-summary"
            data-testid="extraction-summary"
            rows={3}
            value={form.summary}
            onChange={(e) => update("summary", e.target.value)}
          />
        </Field>

        <div className="flex items-center gap-3">
          <Button type="submit" data-testid="extraction-save" disabled={state.kind === "saving"}>
            {state.kind === "saving" ? "Saving…" : "Save details"}
          </Button>
          <Button type="button" variant="secondary" onClick={() => setEditing(false)}>
            Cancel
          </Button>
          {state.kind === "error" ? (
            <span data-testid="extraction-error" className="text-sm text-bad">
              {state.message}
            </span>
          ) : null}
        </div>
      </form>
    );
  }

  return (
    <div data-testid="extraction-panel" className="space-y-4">
      <div className="flex items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          {extraction.editedByUser ? (
            <Badge tone="neutral" data-testid="extraction-edited-badge">
              Edited
            </Badge>
          ) : null}
        </div>
        <Button
          type="button"
          variant="secondary"
          data-testid="edit-extraction"
          onClick={startEditing}
        >
          Edit
        </Button>
      </div>

      <dl className="grid gap-4 sm:grid-cols-2">
        <ReadField label="Hiring company" value={show(extraction.hiringCompany)} />
        <ReadField label="Role title" value={show(extraction.roleTitle)} />
        <ReadField label="Recruiter" value={show(extraction.recruiterName)} />
        <ReadField label="Recruiter company" value={show(extraction.recruiterCompany)} />
        <ReadField
          label="Seniority"
          value={extraction.seniority ? seniorityLabels[extraction.seniority] : "—"}
        />
        <ReadField
          label="Employment type"
          value={
            extraction.employmentType
              ? employmentTypeLabels[extraction.employmentType]
              : "—"
          }
        />
        <ReadField label="Location" value={show(extraction.location)} />
        <ReadField
          label="Remote"
          value={extraction.remote ? remoteLabels[extraction.remote] : "—"}
        />
        <ReadField label="Compensation" value={show(extraction.compensation)} />
      </dl>

      {extraction.techStack.length > 0 ? (
        <div>
          <h4 className="text-xs font-semibold uppercase tracking-wide text-muted">
            Tech stack
          </h4>
          <p data-testid="extraction-tech-stack-list" className="text-sm text-fg-soft">
            {extraction.techStack.join(", ")}
          </p>
        </div>
      ) : null}

      {extraction.keyPoints.length > 0 ? (
        <div>
          <h4 className="text-xs font-semibold uppercase tracking-wide text-muted">
            Key points
          </h4>
          <ul className="mt-1 list-disc space-y-1 pl-5 text-sm text-fg-soft">
            {extraction.keyPoints.map((point, index) => (
              <li key={index}>{point}</li>
            ))}
          </ul>
        </div>
      ) : null}

      {extraction.summary ? (
        <p className="text-sm text-fg-soft">{extraction.summary}</p>
      ) : null}
    </div>
  );
}
