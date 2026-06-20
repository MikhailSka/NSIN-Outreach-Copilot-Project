import type { Settings } from "../../../types/settings.types";

export interface ActionOverridesProps {
  /** Current settings — the global default provider/model and the persisted per-action map. */
  settings: Settings;
}
