import type { InputHTMLAttributes, ReactNode } from "react";

interface CheckboxProps extends Omit<InputHTMLAttributes<HTMLInputElement>, "type"> {
  /** Optional text/label shown to the right of the box. */
  label?: ReactNode;
}

/**
 * A custom-styled checkbox (UI-kit geometry): the native input is hidden via
 * `appearance-none` and restyled into a 18px rounded box with a violet checked
 * fill; the check glyph overlays as a peer-sibling so it appears only when
 * checked. Fully controllable — pass `checked` / `onChange` from the parent.
 */
export function Checkbox({ label, className = "", ...props }: CheckboxProps) {
  return (
    <label className="inline-flex cursor-pointer select-none items-center gap-2.5 text-sm text-fg-soft">
      <span className="relative inline-flex h-[18px] w-[18px] shrink-0">
        <input
          type="checkbox"
          className={`peer h-[18px] w-[18px] cursor-pointer appearance-none rounded-[6px] border border-line-strong bg-inset transition-colors checked:border-[#7c5cff] checked:bg-[#7c5cff] hover:border-[color:var(--color-accent-soft-2)] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent focus-visible:ring-offset-2 focus-visible:ring-offset-bg ${className}`.trim()}
          {...props}
        />
        <svg
          viewBox="0 0 24 24"
          fill="none"
          stroke="currentColor"
          strokeWidth="3.4"
          strokeLinecap="round"
          strokeLinejoin="round"
          aria-hidden="true"
          className="pointer-events-none absolute inset-0 m-auto h-3 w-3 text-white opacity-0 transition-opacity peer-checked:opacity-100"
        >
          <path d="M5 12l5 5L20 6" />
        </svg>
      </span>
      {label ? <span>{label}</span> : null}
    </label>
  );
}
