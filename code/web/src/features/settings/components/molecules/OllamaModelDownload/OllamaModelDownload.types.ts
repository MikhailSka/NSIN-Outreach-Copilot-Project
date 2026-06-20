import type { PullModelResult } from "../../../types/settings.types";

export interface OllamaModelDownloadProps {
  /** Trigger a download of the chosen `name`, `name:size`, or typed tag. */
  onPull: (tag: string) => void;
  /** Whether a pull is currently in flight (drives the spinner + disabled state). */
  pulling: boolean;
  /** The most recent pull result, or `null` before any attempt. */
  result: PullModelResult | null;
  /** Disable the controls (e.g. while the form is saving). */
  disabled?: boolean;
}
