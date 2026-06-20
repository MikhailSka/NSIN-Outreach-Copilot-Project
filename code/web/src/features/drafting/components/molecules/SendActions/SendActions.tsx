"use client";

import { useState } from "react";

import { Button } from "@/shared/components/ui/Button";
import { Spinner } from "@/shared/components/ui/Spinner";

import type { SendActionsProps } from "./SendActions.types";

type CopyState =
  | { kind: "idle" }
  | { kind: "copied" }
  | { kind: "fallback" };

/**
 * FR-15 send-assist actions: Copy (to the clipboard, with a selectable-text
 * fallback when the browser denies clipboard access), Open email (a `mailto:`
 * link with the URL-encoded body), and Mark as sent. The app never transmits
 * anything itself — the user sends on their own channel, then logs it here. The
 * sending / sent / error states are owned by the parent organism.
 */
export function SendActions({
  text,
  onMarkSent,
  sending,
  sent,
  error,
}: SendActionsProps) {
  const [copy, setCopy] = useState<CopyState>({ kind: "idle" });

  async function handleCopy() {
    try {
      await navigator.clipboard.writeText(text);
      setCopy({ kind: "copied" });
    } catch {
      // Clipboard API unavailable / denied — fall back to selectable text.
      setCopy({ kind: "fallback" });
    }
  }

  const mailtoHref = `mailto:?body=${encodeURIComponent(text)}`;

  return (
    <div data-testid="draft-send-actions" className="space-y-3">
      <div className="flex flex-wrap items-center gap-3">
        <Button
          type="button"
          variant="secondary"
          data-testid="draft-copy"
          onClick={handleCopy}
        >
          Copy
        </Button>
        <a
          href={mailtoHref}
          data-testid="draft-open-email"
          className="inline-flex items-center justify-center gap-2 whitespace-nowrap rounded-full border border-line-strong bg-glass px-4 py-2.5 text-sm font-semibold text-fg-soft transition-[background,box-shadow,transform,filter,color] hover:border-[color:var(--color-accent-soft-2)] hover:bg-surface-2 hover:text-accent-text active:translate-y-px active:scale-[0.99] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent focus-visible:ring-offset-2 focus-visible:ring-offset-bg"
        >
          Open email
        </a>
        <Button
          type="button"
          data-testid="draft-mark-sent"
          disabled={sending || sent}
          onClick={onMarkSent}
          className="min-w-[150px]"
        >
          {sending ? (
            <>
              <Spinner /> Logging…
            </>
          ) : (
            "Mark as sent"
          )}
        </Button>

        {copy.kind === "copied" ? (
          <span data-testid="draft-copy-confirm" className="text-sm font-medium text-good">
            Copied.
          </span>
        ) : null}
        {sent ? (
          <span data-testid="draft-sent-state" className="text-sm font-medium text-good">
            Sent — reply logged.
          </span>
        ) : null}
      </div>

      {copy.kind === "fallback" ? (
        <div className="space-y-1">
          <p className="text-xs text-muted">
            Copy isn&apos;t available here — select and copy the text below.
          </p>
          <textarea
            data-testid="draft-copy-fallback"
            readOnly
            rows={4}
            value={text}
            onFocus={(e) => e.currentTarget.select()}
            className="block w-full rounded-[10px] border border-line bg-glass px-3.5 py-2.5 text-sm leading-relaxed text-fg-soft"
          />
        </div>
      ) : null}

      {error ? (
        <p data-testid="draft-send-error" className="text-sm text-bad">
          {error}
        </p>
      ) : null}
    </div>
  );
}
