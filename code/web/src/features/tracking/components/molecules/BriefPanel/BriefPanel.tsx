"use client";

import { useRouter } from "next/navigation";
import { useState, type FormEvent } from "react";

import { Button } from "@/shared/components/ui/Button";
import { Field } from "@/shared/components/ui/Field";
import { Input } from "@/shared/components/ui/Input";
import { Textarea } from "@/shared/components/ui/Textarea";
import { listToText, parseList } from "@/shared/lib/list";

import { editBrief } from "../../../api/tracking.actions";
import type { Brief, BriefPatch } from "../../../types/tracking.types";
import { ResearchCompanyButton } from "../ResearchCompanyButton";

interface BriefPanelProps {
  conversationId: string;
  brief: Brief | null;
}

type State =
  | { kind: "idle" }
  | { kind: "saving" }
  | { kind: "error"; message: string };

const listHint = "One per line, or comma-separated.";

interface EditState {
  companySummary: string;
  companySize: string;
  news: string;
  positionRequirements: string;
  positionResponsibilities: string;
  relevanceNotes: string;
}

/** Seed the edit form from the persisted brief. */
function seed(brief: Brief): EditState {
  return {
    companySummary: brief.companySummary ?? "",
    companySize: brief.companySize ?? "",
    news: listToText(brief.news),
    positionRequirements: listToText(brief.positionRequirements),
    positionResponsibilities: listToText(brief.positionResponsibilities),
    relevanceNotes: brief.relevanceNotes ?? "",
  };
}

/**
 * FR-06 research brief: company summary, recent news, cited sources, position
 * requirements & responsibilities, and relevance notes. Behind an Edit
 * affordance (mirroring the Extraction panel), an inline form PATCHes only the
 * changed fields via `editBrief`, letting the user correct the AI's research.
 */
export function BriefPanel({ conversationId, brief }: BriefPanelProps) {
  const router = useRouter();
  const [editing, setEditing] = useState(false);
  const [form, setForm] = useState<EditState | null>(null);
  const [state, setState] = useState<State>({ kind: "idle" });

  if (brief === null) {
    return <ResearchCompanyButton conversationId={conversationId} />;
  }

  function startEditing() {
    if (brief === null) return;
    setForm(seed(brief));
    setState({ kind: "idle" });
    setEditing(true);
  }

  function update<K extends keyof EditState>(key: K, value: EditState[K]) {
    setForm((prev) => (prev ? { ...prev, [key]: value } : prev));
  }

  /** Build a patch containing only the fields the user actually changed. */
  function diff(next: EditState, current: Brief): BriefPatch {
    const patch: BriefPatch = {};
    if (next.companySummary !== (current.companySummary ?? "")) {
      patch.companySummary = next.companySummary;
    }
    if (next.companySize !== (current.companySize ?? "")) {
      patch.companySize = next.companySize;
    }
    if (next.news !== listToText(current.news)) {
      patch.news = parseList(next.news);
    }
    if (next.positionRequirements !== listToText(current.positionRequirements)) {
      patch.positionRequirements = parseList(next.positionRequirements);
    }
    if (next.positionResponsibilities !== listToText(current.positionResponsibilities)) {
      patch.positionResponsibilities = parseList(next.positionResponsibilities);
    }
    if (next.relevanceNotes !== (current.relevanceNotes ?? "")) {
      patch.relevanceNotes = next.relevanceNotes;
    }
    return patch;
  }

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (form === null || brief === null) return;

    const patch = diff(form, brief);
    if (Object.keys(patch).length === 0) {
      setEditing(false);
      return;
    }

    setState({ kind: "saving" });
    const result = await editBrief(conversationId, patch);
    if (result.ok) {
      setState({ kind: "idle" });
      setEditing(false);
      router.refresh(); // reflect the saved brief in the read view
    } else {
      setState({ kind: "error", message: result.error });
    }
  }

  if (editing && form !== null) {
    return (
      <form data-testid="brief-form" onSubmit={handleSubmit} className="space-y-4">
        <Field htmlFor="brief-company-summary" label="Company summary">
          <Textarea
            id="brief-company-summary"
            data-testid="brief-company-summary"
            rows={3}
            value={form.companySummary}
            onChange={(e) => update("companySummary", e.target.value)}
          />
        </Field>

        <Field htmlFor="brief-company-size" label="Company size">
          <Input
            id="brief-company-size"
            data-testid="brief-company-size"
            value={form.companySize}
            onChange={(e) => update("companySize", e.target.value)}
            placeholder="e.g. 200-500"
          />
        </Field>

        <Field htmlFor="brief-news" label="Recent news" hint={listHint}>
          <Textarea
            id="brief-news"
            data-testid="brief-news"
            rows={3}
            value={form.news}
            onChange={(e) => update("news", e.target.value)}
          />
        </Field>

        <Field
          htmlFor="brief-position-requirements"
          label="Position requirements"
          hint={listHint}
        >
          <Textarea
            id="brief-position-requirements"
            data-testid="brief-position-requirements"
            rows={3}
            value={form.positionRequirements}
            onChange={(e) => update("positionRequirements", e.target.value)}
          />
        </Field>

        <Field
          htmlFor="brief-position-responsibilities"
          label="Position responsibilities"
          hint={listHint}
        >
          <Textarea
            id="brief-position-responsibilities"
            data-testid="brief-position-responsibilities"
            rows={3}
            value={form.positionResponsibilities}
            onChange={(e) => update("positionResponsibilities", e.target.value)}
          />
        </Field>

        <Field htmlFor="brief-relevance-notes" label="Relevance notes">
          <Textarea
            id="brief-relevance-notes"
            data-testid="brief-relevance-notes"
            rows={2}
            value={form.relevanceNotes}
            onChange={(e) => update("relevanceNotes", e.target.value)}
          />
        </Field>

        <div className="flex items-center gap-3">
          <Button type="submit" data-testid="brief-save" disabled={state.kind === "saving"}>
            {state.kind === "saving" ? "Saving…" : "Save brief"}
          </Button>
          <Button type="button" variant="secondary" onClick={() => setEditing(false)}>
            Cancel
          </Button>
          {state.kind === "error" ? (
            <span data-testid="brief-error" className="text-sm text-bad">
              {state.message}
            </span>
          ) : null}
        </div>
      </form>
    );
  }

  return (
    <div data-testid="brief-panel" className="space-y-4 text-sm">
      <div className="flex items-start justify-between gap-2">
        <div>
          <h3 className="font-medium text-fg">{brief.researchedCompany}</h3>
          {brief.companySize ? (
            <p className="text-xs text-muted">{brief.companySize}</p>
          ) : null}
        </div>
        <div className="flex shrink-0 items-center gap-2">
          {/* Re-run research (FR-06), optionally on a specific model (FR-14). */}
          <ResearchCompanyButton conversationId={conversationId} hasBrief />
          <Button
            type="button"
            variant="secondary"
            data-testid="edit-brief"
            onClick={startEditing}
          >
            Edit
          </Button>
        </div>
      </div>

      {brief.companySummary ? (
        <p className="text-fg-soft">{brief.companySummary}</p>
      ) : null}

      {brief.news.length > 0 ? (
        <div>
          <h4 className="text-xs font-semibold uppercase tracking-wide text-muted">
            Recent news
          </h4>
          <ul className="mt-1 list-disc space-y-1 pl-5 text-fg-soft">
            {brief.news.map((item, index) => (
              <li key={index}>{item}</li>
            ))}
          </ul>
        </div>
      ) : null}

      {brief.positionRequirements.length > 0 ? (
        <div>
          <h4 className="text-xs font-semibold uppercase tracking-wide text-muted">
            Position requirements
          </h4>
          <ul className="mt-1 list-disc space-y-1 pl-5 text-fg-soft">
            {brief.positionRequirements.map((item, index) => (
              <li key={index}>{item}</li>
            ))}
          </ul>
        </div>
      ) : null}

      {brief.positionResponsibilities.length > 0 ? (
        <div>
          <h4 className="text-xs font-semibold uppercase tracking-wide text-muted">
            Position responsibilities
          </h4>
          <ul className="mt-1 list-disc space-y-1 pl-5 text-fg-soft">
            {brief.positionResponsibilities.map((item, index) => (
              <li key={index}>{item}</li>
            ))}
          </ul>
        </div>
      ) : null}

      {brief.sources.length > 0 ? (
        <div>
          <h4 className="text-xs font-semibold uppercase tracking-wide text-muted">
            Sources
          </h4>
          <ul data-testid="brief-sources" className="mt-1 space-y-1">
            {brief.sources.map((source, index) => (
              <li key={index}>
                <a
                  href={source.url}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="text-accent-text underline-offset-2 hover:text-accent hover:underline"
                >
                  {source.title || source.url}
                </a>
              </li>
            ))}
          </ul>
        </div>
      ) : null}

      {brief.relevanceNotes ? (
        <p className="text-muted">
          <span className="font-medium">Relevance: </span>
          {brief.relevanceNotes}
        </p>
      ) : null}
    </div>
  );
}
