import type { HTMLAttributes, ReactNode } from "react";

/**
 * Semantic badge tones. `neutral`/`success`/`warning` are the original tones
 * (kept for backward compatibility); the colour-named tones let callers map
 * domain values (stages, statuses, goal-fit, severity) to a consistent palette.
 */
export type BadgeTone =
  | "neutral"
  | "success"
  | "warning"
  | "danger"
  | "info"
  | "brand"
  | "blue"
  | "amber"
  | "indigo"
  | "violet"
  | "purple"
  | "green"
  | "slate"
  | "red";

interface BadgeProps extends HTMLAttributes<HTMLSpanElement> {
  tone?: BadgeTone;
  children: ReactNode;
}

/**
 * Dark-glass chips (UI-kit geometry: pill, 12px / 600). Color discipline (Phantom
 * Dark): neutral/stage tones are a single monochrome dark-glass pill; every
 * brand/indigo/blue/violet tone collapses onto the ONE violet accent; only the muted
 * semantics (good=green / warn=amber / bad=rose) keep a hue, and only where it carries
 * real meaning.
 */
const tones: Record<BadgeTone, string> = {
  neutral: "bg-glass text-muted ring-line",
  slate: "bg-glass text-muted ring-line",
  info: "bg-glass text-muted ring-line",
  brand: "bg-accent-soft text-accent-text ring-line-strong",
  indigo: "bg-accent-soft text-accent-text ring-line-strong",
  blue: "bg-accent-soft text-accent-text ring-line-strong",
  violet: "bg-accent-soft text-accent-text ring-line-strong",
  purple: "bg-accent-soft text-accent-text ring-line-strong",
  success: "bg-good-soft text-good ring-[rgba(52,211,153,0.3)]",
  green: "bg-good-soft text-good ring-[rgba(52,211,153,0.3)]",
  warning: "bg-warn-soft text-warn ring-[rgba(251,191,36,0.3)]",
  amber: "bg-warn-soft text-warn ring-[rgba(251,191,36,0.3)]",
  danger: "bg-bad-soft text-bad ring-[rgba(251,113,133,0.3)]",
  red: "bg-bad-soft text-bad ring-[rgba(251,113,133,0.3)]",
};

export function Badge({ tone = "neutral", className = "", children, ...props }: BadgeProps) {
  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded-full px-3 py-[5px] text-xs font-semibold ring-1 ring-inset ${tones[tone]} ${className}`.trim()}
      {...props}
    >
      {children}
    </span>
  );
}
