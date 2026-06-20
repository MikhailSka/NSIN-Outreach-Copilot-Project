import type { TextareaHTMLAttributes } from "react";

type TextareaProps = TextareaHTMLAttributes<HTMLTextAreaElement>;

// UI-kit field geometry: 10px radius, dark-glass fill, violet focus ring.
const base =
  "block w-full rounded-[10px] border border-line bg-glass px-3.5 py-2.5 text-sm leading-relaxed text-fg transition-colors placeholder:text-muted-soft focus:border-line-strong focus-visible:border-line-strong focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent disabled:cursor-not-allowed disabled:bg-inset disabled:opacity-60";

export function Textarea({ className = "", rows = 4, ...props }: TextareaProps) {
  return <textarea rows={rows} className={`${base} ${className}`.trim()} {...props} />;
}
