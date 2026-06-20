/** Loading state of the provider's model list. */
export type ModelPickerState = "idle" | "loading" | "error";

export interface ModelPickerProps {
  /** Available model ids for the current provider (the dropdown options). */
  models: string[];
  /** The selected model id (controlled). */
  value: string;
  /** Called with the chosen dropdown option or the typed custom value. */
  onChange: (model: string) => void;
  /** Re-fetch the model list for the current provider. */
  onRefresh: () => void;
  /** Loading/error state of the model list. */
  state: ModelPickerState;
  /** Error text shown when {@link state} is `"error"`. */
  error?: string | null;
  /** Disable the controls (e.g. while the form is saving). */
  disabled?: boolean;
}
