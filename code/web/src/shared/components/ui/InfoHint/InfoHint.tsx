import type { ReactNode } from "react";

interface InfoHintProps {
  /** The detail shown in the tooltip on hover/focus. */
  children: ReactNode;
  /** Accessible label for the trigger button. */
  label?: string;
}

/**
 * A small "ⓘ" info trigger that reveals a detail tooltip on hover or keyboard
 * focus — used to tuck away long explanatory copy so a section stays compact.
 */
export function InfoHint({ children, label = "More information" }: InfoHintProps) {
  return (
    <span className="group relative inline-flex align-middle">
      <button
        type="button"
        aria-label={label}
        className="inline-flex h-[18px] w-[18px] items-center justify-center rounded-full border border-line text-muted-soft transition-colors hover:border-[color:var(--color-accent-soft-2)] hover:text-accent-text focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent"
      >
        <svg
          viewBox="0 0 24 24"
          fill="none"
          stroke="currentColor"
          strokeWidth="2"
          strokeLinecap="round"
          strokeLinejoin="round"
          aria-hidden="true"
          className="h-3 w-3"
        >
          <circle cx="12" cy="12" r="10" />
          <path d="M12 16v-4M12 8h.01" />
        </svg>
      </button>
      <span
        role="tooltip"
        className="pointer-events-none absolute left-0 top-full z-50 mt-2 w-72 max-w-[80vw] rounded-[12px] border border-line-strong bg-[rgba(23,19,40,0.98)] p-3 text-xs leading-relaxed text-fg-soft opacity-0 shadow-pop backdrop-blur-xl transition-opacity duration-150 group-hover:opacity-100 group-focus-within:opacity-100"
      >
        {children}
      </span>
    </span>
  );
}
