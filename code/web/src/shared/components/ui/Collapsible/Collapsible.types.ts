import type { ReactNode } from "react";

export interface CollapsibleProps {
  /** Section heading shown in the always-visible header row. */
  title: string;
  /** Optional one-line hint under the title (visible while collapsed). */
  subtitle?: string;
  /** Whether the body starts expanded. Defaults to collapsed. */
  defaultOpen?: boolean;
  /** The collapsible body. */
  children: ReactNode;
  "data-testid"?: string;
}
