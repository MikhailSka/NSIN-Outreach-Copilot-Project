export interface SendActionsProps {
  /** The current reply text (live textarea value from the parent). */
  text: string;
  /** Fired when the user marks the reply as sent. */
  onMarkSent: () => void;
  /** True while the mark-sent request is in flight. */
  sending: boolean;
  /** True once the reply has been logged as sent. */
  sent: boolean;
  /** A send error to surface inline. */
  error: string | null;
}
