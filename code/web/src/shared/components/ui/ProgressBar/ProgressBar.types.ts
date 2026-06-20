export interface ProgressBarProps {
  /**
   * Completion percentage 0–100, or `null` for an indeterminate bar (progress
   * not yet known — renders an animated shimmer instead of a fixed fill).
   */
  value: number | null;
  /** Optional accessible label describing what is progressing. */
  label?: string;
}
