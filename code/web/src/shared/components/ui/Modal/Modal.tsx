"use client";

import { useEffect, type ReactNode } from "react";

interface ModalProps {
  /** Whether the modal is visible. When false, nothing is rendered. */
  open: boolean;
  /** Called on Escape, backdrop click, or the close button. */
  onClose: () => void;
  /** Heading shown in the dialog header and used as the accessible label. */
  title: string;
  children: ReactNode;
}

/**
 * A minimal accessible modal primitive. Renders a backdrop + centered panel
 * with `role="dialog"` and `aria-modal`. Closes on Escape, backdrop click, and
 * the header close button. Focus trapping is intentionally out of scope for v1.
 */
export function Modal({ open, onClose, title, children }: ModalProps) {
  useEffect(() => {
    if (!open) return;
    function onKeyDown(event: KeyboardEvent) {
      if (event.key === "Escape") onClose();
    }
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [open, onClose]);

  if (!open) return null;

  return (
    <div className="fixed inset-0 z-50 flex items-start justify-center overflow-y-auto p-4 sm:p-6">
      <div
        data-testid="modal-backdrop"
        aria-hidden="true"
        onClick={onClose}
        className="fixed inset-0 bg-[rgba(8,6,14,0.62)] backdrop-blur-sm"
      />
      <div
        role="dialog"
        aria-modal="true"
        aria-label={title}
        className="relative z-10 mt-8 w-full max-w-2xl rounded-[18px] border border-line bg-surface shadow-pop"
      >
        <div className="flex items-center justify-between border-b border-line px-6 py-5">
          <h2 className="text-lg font-bold text-fg">{title}</h2>
          <button
            type="button"
            data-testid="modal-close"
            onClick={onClose}
            aria-label="Close"
            className="rounded-[10px] p-1 text-muted transition-colors hover:bg-glass hover:text-fg focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent"
          >
            <span aria-hidden="true" className="block h-5 w-5 text-center text-xl leading-5">
              &times;
            </span>
          </button>
        </div>
        <div className="px-6 py-6">{children}</div>
      </div>
    </div>
  );
}
