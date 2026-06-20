import type { ProgressBarProps } from "./ProgressBar.types";

/**
 * A slim horizontal progress bar: a dark inset track with a violet accent fill. Pass a
 * `value` of 0–100 for a determinate bar (the fill animates to that width and the
 * element is an accessible `progressbar` with aria-valuenow), or `null` for an
 * indeterminate state (an animated shimmer with no aria-valuenow, since the
 * amount of progress isn't known yet).
 */
export function ProgressBar({ value, label }: ProgressBarProps) {
  const indeterminate = value === null;
  // Clamp a determinate value into the valid 0–100 range so a stray byte count
  // never overflows the track.
  const pct = indeterminate ? 0 : Math.min(100, Math.max(0, value));

  return (
    <div
      role="progressbar"
      aria-label={label}
      aria-valuemin={indeterminate ? undefined : 0}
      aria-valuemax={indeterminate ? undefined : 100}
      aria-valuenow={indeterminate ? undefined : pct}
      className="h-2 w-full overflow-hidden rounded-full bg-inset"
    >
      {indeterminate ? (
        <div className="h-full w-1/3 animate-pulse rounded-full accent-grad" />
      ) : (
        <div
          className="h-full rounded-full accent-grad transition-[width] duration-300 ease-out"
          style={{ width: `${pct}%` }}
        />
      )}
    </div>
  );
}
