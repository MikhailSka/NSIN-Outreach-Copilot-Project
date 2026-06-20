"use client";

import { useRouter } from "next/navigation";
import { useState, type FormEvent, type KeyboardEvent } from "react";

import { Button } from "@/shared/components/ui/Button";
import { Textarea } from "@/shared/components/ui/Textarea";

import { addNote, deleteNote } from "../../../api/tracking.actions";
import { GoalFitBadge } from "../../atoms/GoalFitBadge";
import { formatEventDate } from "../../../lib/dates";
import type { GoalFit, Note } from "../../../types/tracking.types";

interface NotesPanelProps {
  conversationId: string;
  notes: Note[];
  goalFit?: GoalFit | null;
}

type FormStatus =
  | { kind: "idle" }
  | { kind: "saving" }
  | { kind: "error"; message: string };

const PRESET_TAGS = ["Good fit", "Gap", "Question", "Follow-up", "Important"] as const;

/** Tag chip — used for both preset toggles and applied note tags. */
function TagChip({
  label,
  selected,
  onClick,
}: {
  label: string;
  selected?: boolean;
  onClick?: () => void;
}) {
  if (onClick) {
    return (
      <button
        type="button"
        onClick={onClick}
        className={`inline-flex items-center rounded-full px-2.5 py-[3px] text-xs font-semibold ring-1 ring-inset transition-colors ${
          selected
            ? "bg-accent-soft text-accent-text ring-line-strong"
            : "bg-glass text-muted ring-line hover:bg-accent-soft hover:text-accent-text"
        }`}
      >
        {label}
      </button>
    );
  }
  return (
    <span className="inline-flex items-center rounded-full bg-accent-soft px-2.5 py-[3px] text-xs font-semibold text-accent-text ring-1 ring-inset ring-line-strong">
      {label}
    </span>
  );
}

/**
 * FR-20 notes surface. Lists the conversation's user notes (newest-first) each
 * with tag chips and a delete button. The inline add-note form has preset tag
 * toggles + a custom-tag input (Enter to add). The goal-fit AI signal (if set)
 * is surfaced read-only in the card header via GoalFitBadge.
 */
export function NotesPanel({ conversationId, notes, goalFit }: NotesPanelProps) {
  const router = useRouter();

  // --- Add-note form state ---
  const [body, setBody] = useState("");
  const [selectedPresets, setSelectedPresets] = useState<Set<string>>(new Set());
  const [customTags, setCustomTags] = useState<string[]>([]);
  const [customInput, setCustomInput] = useState("");
  const [formStatus, setFormStatus] = useState<FormStatus>({ kind: "idle" });

  // --- Per-note delete state ---
  const [deletingId, setDeletingId] = useState<string | null>(null);
  const [deleteErrors, setDeleteErrors] = useState<Record<string, string>>({});

  function togglePreset(tag: string) {
    setSelectedPresets((prev) => {
      const next = new Set(prev);
      if (next.has(tag)) {
        next.delete(tag);
      } else {
        next.add(tag);
      }
      return next;
    });
  }

  function handleCustomTagKeyDown(e: KeyboardEvent<HTMLInputElement>) {
    if (e.key !== "Enter") return;
    e.preventDefault();
    const trimmed = customInput.trim();
    if (trimmed.length === 0 || customTags.includes(trimmed)) {
      setCustomInput("");
      return;
    }
    setCustomTags((prev) => [...prev, trimmed]);
    setCustomInput("");
  }

  function removeCustomTag(tag: string) {
    setCustomTags((prev) => prev.filter((t) => t !== tag));
  }

  const allTags = [...Array.from(selectedPresets), ...customTags];
  const canSubmit = body.trim().length > 0 && formStatus.kind !== "saving";

  async function handleSubmit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    if (!canSubmit) return;

    setFormStatus({ kind: "saving" });
    const result = await addNote(conversationId, body.trim(), allTags);

    if (result.ok) {
      setBody("");
      setSelectedPresets(new Set());
      setCustomTags([]);
      setCustomInput("");
      setFormStatus({ kind: "idle" });
      router.refresh();
    } else {
      setFormStatus({ kind: "error", message: result.error });
    }
  }

  async function handleDelete(noteId: string) {
    setDeletingId(noteId);
    setDeleteErrors((prev) => {
      const next = { ...prev };
      delete next[noteId];
      return next;
    });

    const result = await deleteNote(noteId, conversationId);

    setDeletingId(null);
    if (result.ok) {
      router.refresh();
    } else {
      setDeleteErrors((prev) => ({ ...prev, [noteId]: result.error }));
    }
  }

  return (
    <div data-testid="notes-panel" className="space-y-4">
      {/* Goal-fit read-only chip (AI signal, not user-editable) */}
      {goalFit ? (
        <div className="flex items-center gap-2">
          <span className="text-xs text-muted">Goal fit:</span>
          <GoalFitBadge verdict={goalFit} data-testid="notes-goal-fit-badge" />
        </div>
      ) : null}

      {/* Add-note form */}
      <form onSubmit={handleSubmit} className="space-y-3">
        <Textarea
          data-testid="note-body"
          rows={3}
          value={body}
          onChange={(e) => setBody(e.target.value)}
          placeholder="Add a note…"
        />

        {/* Preset tag toggles */}
        <div className="flex flex-wrap gap-1.5">
          {PRESET_TAGS.map((tag) => (
            <TagChip
              key={tag}
              label={tag}
              selected={selectedPresets.has(tag)}
              onClick={() => togglePreset(tag)}
            />
          ))}
        </div>

        {/* Custom tag input + applied custom chips */}
        <div className="flex flex-wrap items-center gap-1.5">
          {customTags.map((tag) => (
            <span
              key={tag}
              className="inline-flex items-center gap-1 rounded-full bg-accent-soft px-2.5 py-[3px] text-xs font-semibold text-accent-text ring-1 ring-inset ring-line-strong"
            >
              {tag}
              <button
                type="button"
                aria-label={`Remove tag ${tag}`}
                onClick={() => removeCustomTag(tag)}
                className="ml-0.5 text-muted-soft hover:text-fg"
              >
                ×
              </button>
            </span>
          ))}
          <input
            type="text"
            data-testid="custom-tag-input"
            value={customInput}
            onChange={(e) => setCustomInput(e.target.value)}
            onKeyDown={handleCustomTagKeyDown}
            placeholder="Custom tag… (Enter)"
            className="min-w-[140px] rounded-full border border-line bg-glass px-3 py-[3px] text-xs text-fg placeholder:text-muted-soft focus:border-line-strong focus:outline-none focus:ring-1 focus:ring-accent"
          />
        </div>

        <div className="flex items-center gap-3">
          <Button
            type="submit"
            data-testid="add-note"
            disabled={!canSubmit}
          >
            {formStatus.kind === "saving" ? "Adding…" : "Add note"}
          </Button>
          {formStatus.kind === "error" ? (
            <span data-testid="add-note-error" className="text-sm text-bad">
              {formStatus.message}
            </span>
          ) : null}
        </div>
      </form>

      {/* Notes list */}
      {notes.length === 0 ? (
        <p data-testid="notes-empty" className="text-sm text-muted">
          No notes yet — add one above.
        </p>
      ) : (
        <ul className="space-y-3">
          {notes.map((note) => (
            <li
              key={note.id}
              data-testid="note-row"
              className="space-y-2 rounded-[14px] border border-line bg-glass p-3"
            >
              <div className="flex items-start justify-between gap-2">
                <p
                  className="flex-1 whitespace-pre-wrap text-sm text-fg-soft [overflow-wrap:anywhere]"
                >
                  {note.body}
                </p>
                <button
                  type="button"
                  data-testid="note-delete"
                  aria-label="Delete note"
                  disabled={deletingId === note.id}
                  onClick={() => handleDelete(note.id)}
                  className="shrink-0 rounded-full p-1 text-muted-soft transition-colors hover:bg-bad-soft hover:text-bad disabled:opacity-50"
                >
                  ×
                </button>
              </div>

              {note.tags.length > 0 ? (
                <div className="flex flex-wrap gap-1.5">
                  {note.tags.map((tag) => (
                    <TagChip key={tag} label={tag} />
                  ))}
                </div>
              ) : null}

              <div className="flex items-center justify-between">
                {note.createdAt ? (
                  <span className="text-xs text-muted">
                    {formatEventDate(note.createdAt)}
                  </span>
                ) : null}
                {deleteErrors[note.id] ? (
                  <span className="text-xs text-bad">{deleteErrors[note.id]}</span>
                ) : null}
              </div>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
