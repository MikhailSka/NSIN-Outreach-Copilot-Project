import type { ButtonHTMLAttributes } from "react";

export type ButtonVariant =
  | "primary"
  | "secondary"
  | "ghost"
  | "destructive";

interface ButtonProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: ButtonVariant;
}

// UI-kit button geometry: pill-shaped, 14px / 600, with the prototype's press
// feedback (slight sink) and the violet focus ring.
const base =
  "relative inline-flex items-center justify-center gap-2 rounded-full text-sm font-semibold whitespace-nowrap transition-[background,box-shadow,transform,filter,color] active:translate-y-px active:scale-[0.99] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-offset-2 focus-visible:ring-offset-bg disabled:cursor-default disabled:opacity-75";

const variants: Record<ButtonVariant, string> = {
  // Violet gradient fill + glow, with a soft top highlight.
  primary:
    "accent-grad overflow-hidden px-[18px] py-2.5 text-white shadow-[var(--shadow-accent)] before:pointer-events-none before:absolute before:inset-0 before:bg-gradient-to-b before:from-white/20 before:to-transparent before:to-[60%] before:content-[''] hover:shadow-[0_14px_40px_-10px_rgba(124,92,255,0.7)] hover:brightness-105 focus-visible:ring-accent",
  // Glass outline.
  secondary:
    "border border-line-strong bg-glass px-4 py-2.5 text-fg-soft hover:border-[color:var(--color-accent-soft-2)] hover:bg-surface-2 hover:text-accent-text focus-visible:ring-accent",
  ghost: "px-3.5 py-2.5 text-fg-soft hover:bg-inset focus-visible:ring-accent",
  // Restrained rose-glass danger.
  destructive:
    "border border-[rgba(251,113,133,0.32)] bg-bad-soft px-4 py-2.5 text-bad hover:bg-[rgba(251,113,133,0.18)] focus-visible:ring-bad",
};

export function Button({
  variant = "primary",
  className = "",
  type = "button",
  ...props
}: ButtonProps) {
  return (
    <button
      type={type}
      className={`${base} ${variants[variant]} ${className}`.trim()}
      {...props}
    />
  );
}
