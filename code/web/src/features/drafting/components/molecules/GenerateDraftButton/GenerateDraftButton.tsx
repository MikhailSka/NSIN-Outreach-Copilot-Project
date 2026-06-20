"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";

import { removeTask, upsertTask } from "@/shared/lib/task-store";

import { regenerateDraft } from "../../../api/drafting.actions";

interface GenerateDraftButtonProps {
  conversationId: string;
  /** Button label (default "Generate reply"). */
  label?: string;
  /** Extra classes for the wrapper (e.g. `flex-1` to share a one-row button group). */
  className?: string;
}

/**
 * Generates the AI reply draft for a conversation that doesn't have one yet (FR-07,
 * POST /draft/regenerate — the backend drafts locally and persists it). Surfaces
 * progress in the corner task toaster, then refreshes so the freshly-saved draft
 * shows. Used by the dashboard's Suggested-reply hero when no draft exists.
 */
export function GenerateDraftButton({
  conversationId,
  label = "Generate reply",
  className,
}: GenerateDraftButtonProps) {
  const router = useRouter();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function handleGenerate() {
    setBusy(true);
    setError(null);
    const taskId = `draft-${conversationId}`;
    upsertTask({
      id: taskId,
      label: "Generating reply",
      status: "running",
      progress: null,
      detail: "Drafting locally…",
    });

    const result = await regenerateDraft(conversationId, "warm_professional");

    if (!result.ok) {
      setBusy(false);
      setError(result.error);
      upsertTask({
        id: taskId,
        label: "Draft failed",
        status: "error",
        progress: null,
        detail: result.error,
      });
      setTimeout(() => removeTask(taskId), 6000);
      return;
    }

    upsertTask({
      id: taskId,
      label: "Reply drafted",
      status: "done",
      progress: 100,
      detail: "Ready to review",
    });
    setTimeout(() => removeTask(taskId), 4000);
    router.refresh();
    setBusy(false);
  }

  return (
    <div className={`flex min-w-0 flex-col ${className ?? ""}`.trimEnd()}>
      <button
        type="button"
        data-testid="generate-draft"
        disabled={busy}
        onClick={handleGenerate}
        className="accent-grad relative inline-flex w-full items-center justify-center gap-2 overflow-hidden whitespace-nowrap rounded-full px-[18px] py-2.5 text-sm font-semibold text-white shadow-[var(--shadow-accent)] transition-[filter,box-shadow] hover:brightness-105 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent focus-visible:ring-offset-2 focus-visible:ring-offset-bg disabled:opacity-75"
      >
        <svg
          viewBox="0 0 24 24"
          fill="currentColor"
          aria-hidden="true"
          className="h-[15px] w-[15px] shrink-0"
        >
          <path d="M12 2l1.9 5.1L19 9l-5.1 1.9L12 16l-1.9-5.1L5 9l5.1-1.9z" />
        </svg>
        {busy ? "Generating…" : label}
      </button>
      {error ? (
        <p data-testid="generate-draft-error" className="mt-1 text-xs text-bad">
          {error}
        </p>
      ) : null}
    </div>
  );
}
