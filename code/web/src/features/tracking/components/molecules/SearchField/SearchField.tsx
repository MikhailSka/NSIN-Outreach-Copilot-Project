"use client";

import { useEffect, useRef, useState } from "react";

interface SearchFieldProps {
  /** Initial text, typically from the URL query. */
  initialValue: string;
  /** Called with the trimmed value once typing pauses for `delay` ms. */
  onDebouncedChange: (value: string) => void;
  /** Debounce window in ms (default 400). */
  delay?: number;
  placeholder?: string;
  "data-testid"?: string;
  "aria-label"?: string;
}

/**
 * A debounced search input (no submit button): it updates immediately as the user
 * types but only fires `onDebouncedChange` after a short pause, so list filtering
 * happens automatically without spamming the server on every keystroke.
 */
export function SearchField({
  initialValue,
  onDebouncedChange,
  delay = 400,
  placeholder = "Search company…",
  "data-testid": testId,
  "aria-label": ariaLabel,
}: SearchFieldProps) {
  const [value, setValue] = useState(initialValue);
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null);
  const onChangeRef = useRef(onDebouncedChange);
  onChangeRef.current = onDebouncedChange;

  // Reflect external query changes (browser back/forward) back into the field.
  useEffect(() => {
    setValue(initialValue);
  }, [initialValue]);

  useEffect(
    () => () => {
      if (timer.current) clearTimeout(timer.current);
    },
    [],
  );

  function handleChange(next: string) {
    setValue(next);
    if (timer.current) clearTimeout(timer.current);
    timer.current = setTimeout(() => onChangeRef.current(next.trim()), delay);
  }

  return (
    <div className="relative">
      <svg
        viewBox="0 0 24 24"
        fill="none"
        stroke="currentColor"
        strokeWidth="2"
        strokeLinecap="round"
        strokeLinejoin="round"
        aria-hidden="true"
        className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-muted-soft"
      >
        <circle cx="11" cy="11" r="7" />
        <path d="M21 21l-4.3-4.3" />
      </svg>
      <input
        type="search"
        data-testid={testId}
        aria-label={ariaLabel}
        value={value}
        onChange={(event) => handleChange(event.target.value)}
        placeholder={placeholder}
        className="w-full rounded-full border border-line-strong bg-surface py-2.5 pl-10 pr-4 text-sm font-medium text-fg transition-colors placeholder:text-muted-soft focus-visible:border-accent focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent sm:w-60"
      />
    </div>
  );
}
