interface AvatarProps {
  /** Source name the initials are derived from by the caller. */
  label: string;
  /** Diameter token. `md` = the 44px list/`.co-avatar` circle; `sm` = the 32px thread bubble avatar. */
  size?: "sm" | "md" | "lg";
  /** Use the accent gradient (outbound bubble avatar) instead of the violet-glass fill. */
  accent?: boolean;
  className?: string;
  "data-testid"?: string;
}

const sizes: Record<NonNullable<AvatarProps["size"]>, string> = {
  sm: "h-8 w-8 text-[11px]",
  md: "h-11 w-11 text-sm",
  lg: "h-[52px] w-[52px] text-[17px]",
};

/**
 * UI-kit `.co-avatar`: a circle with white-ish initials. Default fill is the
 * violet-glass gradient with an inset top highlight + hairline border; `accent`
 * swaps in the solid violet `.accent-grad` (used for the outbound thread bubble).
 * Pure presentational atom — the caller supplies already-computed initials.
 */
export function Avatar({
  label,
  size = "md",
  accent = false,
  className = "",
  "data-testid": testId,
}: AvatarProps) {
  return (
    <span
      aria-hidden="true"
      data-testid={testId}
      className={`grid shrink-0 place-items-center rounded-full font-bold tracking-[0.2px] ${
        accent
          ? "accent-grad text-white"
          : "bg-[linear-gradient(140deg,rgba(124,92,255,0.42),rgba(91,77,190,0.55))] text-[#edeafb] shadow-[inset_0_1px_0_rgba(255,255,255,0.16)] ring-1 ring-inset ring-white/10"
      } ${sizes[size]} ${className}`.trim()}
    >
      {label}
    </span>
  );
}
