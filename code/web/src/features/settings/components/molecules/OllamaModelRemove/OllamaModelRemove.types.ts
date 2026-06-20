import type { RemoveModelResult } from "../../../types/settings.types";

export interface OllamaModelRemoveProps {
  /** Installed Ollama tags to choose from (the live-discovered model list). */
  models: string[];
  /** Trigger removal of the chosen installed tag (after confirm). */
  onRemove: (model: string) => void;
  /** Whether a removal is in flight (drives the busy state + dialog lock). */
  removing: boolean;
  /** The most recent removal result, or `null` before any attempt. */
  result?: RemoveModelResult | null;
  /** Disable the control (e.g. while the form is saving). */
  disabled?: boolean;
}
