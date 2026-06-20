"use client";

import { useState } from "react";

import { Button } from "@/shared/components/ui/Button";
import { Modal } from "@/shared/components/ui/Modal";

import { GmailImportCard } from "../GmailImportCard";
import type { ImportMode } from "../GmailImportCard/GmailImportCard";

interface FetchMoreModalProps {
  /** `"more"` (repeatable fetch-more) or `"first-sync"` (initial history import). */
  mode: ImportMode;
  /**
   * Trigger style. `"button"` (default) is the compact header button; `"banner"` is the
   * prominent amber call-out for the dashboard — used for the first-sync prompt so
   * importing Gmail history is an unmissable notice, not a small button. Both open the
   * SAME import modal.
   */
  variant?: "button" | "banner";
}

/**
 * Puts the staged Gmail import behind a trigger + modal (mirroring New message), so
 * it's one click away on the page without the always-visible card eating space. The
 * modal embeds the {@link GmailImportCard} in its bare `"modal"` variant. The trigger is
 * either a compact button or a prominent warning banner ({@link FetchMoreModalProps.variant}).
 */
export function FetchMoreModal({ mode, variant = "button" }: FetchMoreModalProps) {
  const [open, setOpen] = useState(false);
  const label = mode === "more" ? "Fetch more" : "Import history";
  const title = mode === "more" ? "Fetch more Gmail history" : "Import your Gmail history";

  return (
    <>
      {variant === "banner" ? (
        <div
          data-testid="gmail-import-banner"
          className="glass flex flex-col gap-3 rounded-[18px] border-warn-soft px-5 py-4 sm:flex-row sm:items-center sm:justify-between"
        >
          <div className="flex items-start gap-3">
            <span
              aria-hidden="true"
              className="mt-0.5 flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-warn-soft text-warn"
            >
              <svg
                width="18"
                height="18"
                viewBox="0 0 24 24"
                fill="none"
                stroke="currentColor"
                strokeWidth="1.8"
                strokeLinecap="round"
                strokeLinejoin="round"
              >
                <path d="M4 4h16a2 2 0 0 1 2 2v12a2 2 0 0 1-2 2H4a2 2 0 0 1-2-2V6a2 2 0 0 1 2-2Z" />
                <path d="m22 7-10 6L2 7" />
              </svg>
            </span>
            <div>
              <p className="font-medium text-fg">Import your Gmail history</p>
              <p className="text-sm text-fg-soft">
                Gmail is connected, but your earlier recruiter emails aren’t in yet. Run a
                one-time history import to backfill them.
              </p>
            </div>
          </div>
          <button
            type="button"
            data-testid="gmail-import-banner-cta"
            onClick={() => setOpen(true)}
            className="inline-flex shrink-0 items-center justify-center rounded-full border border-[rgba(251,191,36,0.32)] bg-warn-soft px-4 py-2 text-sm font-medium text-warn transition-colors hover:bg-[rgba(251,191,36,0.22)] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-warn focus-visible:ring-offset-2 focus-visible:ring-offset-bg"
          >
            Import history
          </button>
        </div>
      ) : (
        <Button
          type="button"
          variant="secondary"
          data-testid="fetch-more-button"
          onClick={() => setOpen(true)}
        >
          {label}
        </Button>
      )}
      <Modal open={open} onClose={() => setOpen(false)} title={title}>
        <GmailImportCard mode={mode} variant="modal" />
      </Modal>
    </>
  );
}
