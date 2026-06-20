import type { Settings } from "../../../types/settings.types";

export interface DataManagementProps {
  /** Current settings — drives which provider key can be cleared + the Ollama model list. */
  settings: Settings;
}
