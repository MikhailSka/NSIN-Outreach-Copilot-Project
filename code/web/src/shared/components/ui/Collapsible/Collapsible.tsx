"use client";

import { useState } from "react";

import type { CollapsibleProps } from "./Collapsible.types";

/**
 * A card-surface disclosure: a clickable header (title + rotating chevron) over a
 * body that expands/collapses. Mirrors the {@link Card} surface so a collapsible
 * section sits in the same stack as static cards. Collapsed by default — use it to
 * keep heavy, secondary sections from dominating a long page. The body's children
 * are still server-rendered and passed through; only their visibility toggles.
 */
export function Collapsible({
  title,
  subtitle,
  defaultOpen = false,
  children,
  "data-testid": testId,
}: CollapsibleProps) {
  const [open, setOpen] = useState(defaultOpen);

  return (
    <section
      data-testid={testId}
      className="glass overflow-hidden rounded-[18px]"
    >
      <button
        type="button"
        aria-expanded={open}
        onClick={() => setOpen((prev) => !prev)}
        className="flex w-full items-center justify-between gap-3 px-5 py-4 text-left transition-colors hover:bg-surface-2"
      >
        <span className="flex min-w-0 items-center gap-2.5">
          <span
            aria-hidden="true"
            className="flex h-[30px] w-[30px] shrink-0 items-center justify-center rounded-[9px] border border-line bg-accent-soft text-accent"
          >
            <svg
              viewBox="0 0 24 24"
              fill="none"
              stroke="currentColor"
              strokeWidth="2"
              strokeLinecap="round"
              strokeLinejoin="round"
              className="h-[17px] w-[17px]"
            >
              <rect x="3" y="4" width="18" height="16" rx="2" />
              <path d="M3 10h18" />
            </svg>
          </span>
          <span className="min-w-0">
            <span className="block text-[15px] font-bold tracking-[-0.1px] text-fg">
              {title}
            </span>
            {subtitle ? (
              <span className="mt-px block text-xs font-medium text-muted-soft">
                {subtitle}
              </span>
            ) : null}
          </span>
        </span>
        <svg
          aria-hidden="true"
          viewBox="0 0 20 20"
          fill="none"
          stroke="currentColor"
          strokeWidth="1.75"
          className={`h-5 w-5 shrink-0 text-muted-soft transition-transform duration-300 ${
            open ? "" : "-rotate-90"
          }`}
        >
          <path d="M6 8l4 4 4-4" strokeLinecap="round" strokeLinejoin="round" />
        </svg>
      </button>

      {open ? <div className="px-5 pb-5">{children}</div> : null}
    </section>
  );
}
