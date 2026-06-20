// Pure formatting helpers for the analytics surface (FR-13). Kept free of React
// so they can be unit-tested directly.

/** Trim a trailing ".0" so whole numbers render clean (e.g. "2" not "2.0"). */
function trimDecimal(value: string): string {
  return value.endsWith(".0") ? value.slice(0, -2) : value;
}

/**
 * Format a 0..1 rate as a percent string with at most one decimal place.
 * `0.5 → "50%"`, `0.123 → "12.3%"`, `0.25 → "25%"`.
 */
export function formatPercent(rate: number): string {
  const pct = rate * 100;
  return `${trimDecimal(pct.toFixed(1))}%`;
}

/**
 * Convert a minutes value to an approximate hours string with one decimal.
 * `340 → "≈ 5.7 h"`, `120 → "≈ 2 h"`, `0 → "≈ 0 h"`.
 */
export function formatHours(minutes: number): string {
  const hours = minutes / 60;
  return `≈ ${trimDecimal(hours.toFixed(1))} h`;
}

/** Render a minutes value with a unit suffix. `90 → "90 min"`. */
export function formatMinutes(minutes: number): string {
  return `${minutes} min`;
}

/**
 * Format a minutes value as a human "Xh Ym" duration for the headline.
 * `340 → "5h 40m"`, `45 → "45m"`, `120 → "2h"`, `0 → "0m"`. Negative inputs are
 * floored to 0 (the figure is never negative).
 */
export function formatHoursMinutes(minutes: number): string {
  const safe = Math.max(0, Math.round(minutes));
  const hours = Math.floor(safe / 60);
  const mins = safe % 60;
  if (hours === 0) return `${mins}m`;
  if (mins === 0) return `${hours}h`;
  return `${hours}h ${mins}m`;
}
