// Pure helpers for the dashboard stats strip. Kept free of React so they can be
// unit-tested directly.

import type { VolumePoint } from "../types/dashboard.types";

/** Trim a trailing ".0" so whole numbers render clean (e.g. "2" not "2.0"). */
function trimDecimal(value: string): string {
  return value.endsWith(".0") ? value.slice(0, -2) : value;
}

/**
 * Sum the conversation counts whose `date` (YYYY-MM-DD) falls in the same
 * calendar month and year as `now`. Returns the actual current-month count —
 * `0` when no point matches. (No fallback to the all-time total: a blank month
 * must read as 0, not silently inflate to the lifetime figure.)
 */
export function reachedOutThisMonth(points: readonly VolumePoint[], now: Date): number {
  const year = now.getUTCFullYear();
  const month = now.getUTCMonth(); // 0-based

  let sum = 0;
  for (const point of points) {
    const d = new Date(`${point.date}T00:00:00Z`);
    if (d.getUTCFullYear() === year && d.getUTCMonth() === month) {
      sum += point.count;
    }
  }

  return sum;
}

/**
 * Convert a minutes value to an approximate hours string with one decimal.
 * `340 → "≈ 5.7 h"`, `120 → "≈ 2 h"`, `0 → "≈ 0 h"`.
 */
export function formatHoursFromMinutes(minutes: number): string {
  const hours = minutes / 60;
  return `≈ ${trimDecimal(hours.toFixed(1))} h`;
}
