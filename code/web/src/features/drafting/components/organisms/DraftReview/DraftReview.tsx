"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";

import { Badge } from "@/shared/components/ui/Badge";
import { Button } from "@/shared/components/ui/Button";
import type { ModelOverride } from "@/shared/components/ui/ModelRunMenu";
import { Spinner } from "@/shared/components/ui/Spinner";
import { Textarea } from "@/shared/components/ui/Textarea";

import { editDraft, markSent, regenerateDraft } from "../../../api/drafting.actions";
import type { Draft, DraftTone } from "../../../types/drafting.types";
import { SendActions } from "../../molecules/SendActions";
import { ToneRegenerate } from "../../molecules/ToneRegenerate";

import type { DraftReviewProps } from "./DraftReview.types";

type SaveState =
  | { kind: "idle" }
  | { kind: "saving" }
  | { kind: "saved" }
  | { kind: "error"; message: string };

type RegenState =
  | { kind: "idle" }
  | { kind: "pending" }
  | { kind: "error"; message: string };

type SendState =
  | { kind: "idle" }
  | { kind: "sending" }
  | { kind: "sent" }
  | { kind: "error"; message: string };

/** The text the user starts from: their saved edit if any, else the generated body. */
function initialBody(draft: Draft): string {
  return draft.editedBody ?? draft.body;
}

/**
 * FR-07 review + FR-15 send-assist surface. Shows the current draft in an editable
 * textarea (preferring the user's saved edit), an "edited" badge, the points the
 * draft weaves in, a tone + Regenerate control, a Save edit button, and the
 * Copy / Open email / Mark as sent actions. A client organism composing the
 * drafting molecules; all mutations go through the feature's Server Actions.
 */
export function DraftReview({ conversationId, draft }: DraftReviewProps) {
  const router = useRouter();
  // `body` seeds from the draft once, on mount. Regenerate / Re-analyze mint a NEW
  // draft (new id), which remounts this component via its `key` at the call site —
  // re-seeding the editor from the freshly generated text. An inline edit keeps the
  // SAME draft id, so no remount happens and the user's in-progress text is never
  // clobbered. (See `key={draft?.id}` where DraftReview is rendered.)
  const [body, setBody] = useState(draft ? initialBody(draft) : "");
  const [save, setSave] = useState<SaveState>({ kind: "idle" });
  const [regen, setRegen] = useState<RegenState>({ kind: "idle" });
  const [send, setSend] = useState<SendState>({ kind: "idle" });

  if (draft === null) {
    return (
      <div
        data-testid="draft-empty"
        className="flex items-start gap-3 rounded-[14px] border border-dashed border-line bg-inset px-4 py-4 text-sm text-muted"
      >
        <svg
          width="20"
          height="20"
          viewBox="0 0 24 24"
          fill="none"
          stroke="currentColor"
          strokeWidth="1.6"
          strokeLinecap="round"
          strokeLinejoin="round"
          className="mt-0.5 shrink-0 text-muted-soft"
          aria-hidden="true"
        >
          <path d="M12 20h9" />
          <path d="M16.5 3.5a2.12 2.12 0 0 1 3 3L7 19l-4 1 1-4Z" />
        </svg>
        <span>No draft yet — a reply is generated once the conversation has been analysed.</span>
      </div>
    );
  }

  async function handleSave() {
    setSave({ kind: "saving" });
    const result = await editDraft(conversationId, body);
    if (result.ok) {
      setSave({ kind: "saved" });
      router.refresh(); // pull the persisted edit back into the route
    } else {
      setSave({ kind: "error", message: result.error });
    }
  }

  async function handleRegenerate(tone: DraftTone, override: ModelOverride | null) {
    setRegen({ kind: "pending" });
    const result = await regenerateDraft(conversationId, tone, override);
    if (result.ok) {
      setRegen({ kind: "idle" });
      // Force the route to re-fetch so the freshly generated draft becomes the new
      // `draft` prop; the effect above then re-syncs the editor. `revalidatePath`
      // alone does not refresh the already-rendered client view.
      router.refresh();
    } else {
      setRegen({ kind: "error", message: result.error });
    }
  }

  async function handleMarkSent() {
    setSend({ kind: "sending" });
    const result = await markSent(conversationId, body);
    if (result.ok) {
      setSend({ kind: "sent" });
      router.refresh(); // reflect the appended outbound message + stage/needs-response
    } else {
      setSend({ kind: "error", message: result.error });
    }
  }

  return (
    <div data-testid="draft-review" className="space-y-4 text-sm">
      <div className="space-y-2">
        <div className="flex items-center gap-2">
          <span className="accent-grad inline-flex items-center gap-1.5 rounded-full px-3 py-[5px] text-[11.5px] font-bold tracking-[0.3px] text-white shadow-[0_6px_18px_-6px_rgba(124,92,255,0.7)]">
            <svg width="14" height="14" viewBox="0 0 24 24" fill="currentColor" aria-hidden="true">
              <path d="M12 2l1.9 5.1L19 9l-5.1 1.9L12 16l-1.9-5.1L5 9z" />
            </svg>
            AI draft
          </span>
          <h3 className="text-xs font-semibold uppercase tracking-wide text-muted">
            Reply draft
          </h3>
          {draft.editedByUser ? (
            <Badge tone="indigo" data-testid="draft-edited-badge">
              Edited
            </Badge>
          ) : null}
        </div>
        <Textarea
          data-testid="draft-editor"
          rows={8}
          value={body}
          onChange={(e) => setBody(e.target.value)}
          aria-label="Reply draft"
          className="min-h-[130px] resize-y rounded-[14px] border-l-[3px] border-l-accent bg-[rgba(18,15,28,0.55)] px-[18px] py-4 text-sm leading-[1.7] text-fg-soft"
        />
        <div className="flex items-center gap-3">
          <Button
            type="button"
            data-testid="draft-save"
            disabled={save.kind === "saving"}
            onClick={handleSave}
          >
            {save.kind === "saving" ? (
              <>
                <Spinner /> Saving…
              </>
            ) : (
              "Save edit"
            )}
          </Button>
          {save.kind === "saved" ? (
            <span data-testid="draft-save-confirm" className="text-sm font-medium text-good">
              Saved.
            </span>
          ) : null}
          {save.kind === "error" ? (
            <span data-testid="draft-save-error" className="text-sm text-bad">
              {save.message}
            </span>
          ) : null}
        </div>
      </div>

      {draft.includedPoints.length > 0 ? (
        <div
          data-testid="draft-included-points"
          className="rounded-[14px] border border-line bg-glass p-4"
        >
          <h4 className="text-xs font-semibold uppercase tracking-wide text-muted">
            Included points
          </h4>
          <ul className="mt-1.5 list-disc space-y-1 pl-5 text-fg-soft">
            {draft.includedPoints.map((point, index) => (
              <li key={index}>{point}</li>
            ))}
          </ul>
        </div>
      ) : null}

      <ToneRegenerate
        tone={draft.tone}
        onRegenerate={handleRegenerate}
        pending={regen.kind === "pending"}
        error={regen.kind === "error" ? regen.message : null}
      />

      <SendActions
        text={body}
        onMarkSent={handleMarkSent}
        sending={send.kind === "sending"}
        sent={send.kind === "sent"}
        error={send.kind === "error" ? send.message : null}
      />
    </div>
  );
}
