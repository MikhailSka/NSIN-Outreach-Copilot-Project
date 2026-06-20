"use client";

import { useEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";

export interface SelectOption {
  value: string;
  label: string;
}

interface SelectProps {
  value: string;
  onChange: (value: string) => void;
  /** Selectable options (excluding any placeholder/"all" entry). */
  options: SelectOption[];
  /**
   * Label for the empty (`""`) value — prepended as the "all"/reset entry. Omit
   * for required dropdowns where every choice is a real value.
   */
  placeholder?: string;
  "aria-label"?: string;
  "data-testid"?: string;
  disabled?: boolean;
}

interface MenuRect {
  top: number;
  left: number;
  width: number;
}

/**
 * A fully custom, accessible select (the UI-kit dropdown): a styled trigger plus
 * an on-brand popover listbox (dark, rounded, violet highlight) — so BOTH the box
 * and the open list are themed, unlike a native `<select>`. The list is rendered
 * in a portal with fixed positioning, so it always floats above page content even
 * when the select sits inside a frosted-glass card (which would otherwise trap it
 * in its own stacking context). Supports keyboard (Arrows/Home/End/Enter/Esc),
 * click-outside, and closes on scroll/resize.
 */
export function Select({
  value,
  onChange,
  options,
  placeholder,
  disabled = false,
  "aria-label": ariaLabel,
  "data-testid": testId,
}: SelectProps) {
  const [open, setOpen] = useState(false);
  const [activeIndex, setActiveIndex] = useState(0);
  const [rect, setRect] = useState<MenuRect | null>(null);
  const triggerRef = useRef<HTMLButtonElement>(null);
  const listRef = useRef<HTMLUListElement>(null);

  const allOptions: SelectOption[] =
    placeholder !== undefined ? [{ value: "", label: placeholder }, ...options] : options;
  const selected = allOptions.find((o) => o.value === value) ?? allOptions[0];

  function measure() {
    const el = triggerRef.current;
    if (!el) return;
    const r = el.getBoundingClientRect();
    setRect({ top: r.bottom + 6, left: r.left, width: r.width });
  }

  function openList() {
    if (disabled) return;
    measure();
    const idx = allOptions.findIndex((o) => o.value === value);
    setActiveIndex(idx < 0 ? 0 : idx);
    setOpen(true);
  }

  function choose(next: string) {
    onChange(next);
    setOpen(false);
  }

  useEffect(() => {
    if (!open) return;
    function onDocMouseDown(event: MouseEvent) {
      const target = event.target as Node;
      if (triggerRef.current?.contains(target)) return;
      if (listRef.current?.contains(target)) return;
      setOpen(false);
    }
    function onScroll(event: Event) {
      // Don't close when the user scrolls WITHIN the dropdown's own option list —
      // only when an ancestor / the page scrolls (which would leave it misplaced).
      if (listRef.current?.contains(event.target as Node)) return;
      setOpen(false);
    }
    function onResize() {
      setOpen(false);
    }
    document.addEventListener("mousedown", onDocMouseDown);
    window.addEventListener("scroll", onScroll, true);
    window.addEventListener("resize", onResize);
    return () => {
      document.removeEventListener("mousedown", onDocMouseDown);
      window.removeEventListener("scroll", onScroll, true);
      window.removeEventListener("resize", onResize);
    };
  }, [open]);

  function onKeyDown(event: React.KeyboardEvent) {
    if (!open) {
      if (event.key === "ArrowDown" || event.key === "Enter" || event.key === " ") {
        event.preventDefault();
        openList();
      }
      return;
    }
    switch (event.key) {
      case "Escape":
        event.preventDefault();
        setOpen(false);
        break;
      case "ArrowDown":
        event.preventDefault();
        setActiveIndex((i) => Math.min(allOptions.length - 1, i + 1));
        break;
      case "ArrowUp":
        event.preventDefault();
        setActiveIndex((i) => Math.max(0, i - 1));
        break;
      case "Home":
        event.preventDefault();
        setActiveIndex(0);
        break;
      case "End":
        event.preventDefault();
        setActiveIndex(allOptions.length - 1);
        break;
      case "Enter":
      case " ": {
        event.preventDefault();
        const opt = allOptions[activeIndex];
        if (opt) choose(opt.value);
        break;
      }
    }
  }

  return (
    <div className="relative">
      <button
        ref={triggerRef}
        type="button"
        data-testid={testId}
        aria-label={ariaLabel}
        aria-haspopup="listbox"
        aria-expanded={open}
        disabled={disabled}
        onClick={() => (open ? setOpen(false) : openList())}
        onKeyDown={onKeyDown}
        className={`flex w-full items-center justify-between gap-2 rounded-full border bg-surface px-4 py-2.5 text-left text-sm font-medium text-fg transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent disabled:cursor-not-allowed disabled:opacity-60 ${
          open ? "border-accent" : "border-line-strong hover:border-[color:var(--color-accent-soft-2)]"
        }`}
      >
        <span className="truncate">{selected?.label ?? placeholder ?? ""}</span>
        <svg
          viewBox="0 0 24 24"
          fill="none"
          stroke="currentColor"
          strokeWidth="2"
          strokeLinecap="round"
          strokeLinejoin="round"
          aria-hidden="true"
          className={`h-4 w-4 shrink-0 text-muted transition-transform ${open ? "rotate-180" : ""}`}
        >
          <path d="m6 9 6 6 6-6" />
        </svg>
      </button>

      {open && rect
        ? createPortal(
            <ul
              ref={listRef}
              role="listbox"
              aria-label={ariaLabel}
              style={{ position: "fixed", top: rect.top, left: rect.left, width: rect.width, zIndex: 60 }}
              className="max-h-64 overflow-auto rounded-[12px] border border-line-strong bg-surface-2 p-1 shadow-pop"
            >
              {allOptions.map((opt, index) => {
                const isSelected = opt.value === value;
                const isActive = index === activeIndex;
                return (
                  <li
                    key={opt.value || "__all"}
                    role="option"
                    aria-selected={isSelected}
                    onMouseEnter={() => setActiveIndex(index)}
                    onMouseDown={(event) => {
                      event.preventDefault();
                      choose(opt.value);
                    }}
                    className={`flex cursor-pointer items-center justify-between gap-2 rounded-[8px] px-3 py-2 text-sm transition-colors ${
                      isActive ? "bg-accent-soft text-fg" : "text-fg-soft"
                    } ${isSelected ? "font-semibold" : ""}`}
                  >
                    <span className="truncate">{opt.label}</span>
                    {isSelected ? (
                      <svg
                        viewBox="0 0 24 24"
                        fill="none"
                        stroke="currentColor"
                        strokeWidth="2.4"
                        strokeLinecap="round"
                        strokeLinejoin="round"
                        aria-hidden="true"
                        className="h-3.5 w-3.5 shrink-0 text-accent-text"
                      >
                        <path d="M5 12l5 5L20 6" />
                      </svg>
                    ) : null}
                  </li>
                );
              })}
            </ul>,
            document.body,
          )
        : null}
    </div>
  );
}
