import type { SVGProps } from "react";

type SpinnerProps = SVGProps<SVGSVGElement>;

/** A small inline loading spinner. Inherits `currentColor`; spin via animate-spin. */
export function Spinner({ className = "", ...props }: SpinnerProps) {
  return (
    <svg
      className={`animate-spin ${className}`.trim()}
      width="16"
      height="16"
      viewBox="0 0 24 24"
      fill="none"
      aria-hidden="true"
      {...props}
    >
      <circle
        cx="12"
        cy="12"
        r="9"
        stroke="currentColor"
        strokeWidth="3"
        className="opacity-25"
      />
      <path
        d="M21 12a9 9 0 0 0-9-9"
        stroke="currentColor"
        strokeWidth="3"
        strokeLinecap="round"
        className="opacity-90"
      />
    </svg>
  );
}
