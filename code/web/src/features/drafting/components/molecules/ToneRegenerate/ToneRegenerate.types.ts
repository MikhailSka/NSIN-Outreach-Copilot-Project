import type { ModelOverride } from "@/shared/components/ui/ModelRunMenu";

import type { DraftTone } from "../../../types/drafting.types";

export interface ToneRegenerateProps {
  /** The currently selected tone (controlled by the parent). */
  tone: DraftTone;
  /**
   * Fired with the chosen tone and an optional ad-hoc model override (FR-14) when the
   * user asks to regenerate — `null` runs on the configured default model.
   */
  onRegenerate: (tone: DraftTone, override: ModelOverride | null) => void;
  /** True while a regenerate request is in flight. */
  pending: boolean;
  /** A regenerate error to surface inline (e.g. the 422 no-profile message). */
  error: string | null;
}
