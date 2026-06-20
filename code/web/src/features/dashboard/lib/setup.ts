// Pure helpers for the dashboard's setup-completeness rules. Kept free of React
// so they can be unit-tested directly.

import type { SetupTask } from "../types/dashboard.types";

/**
 * The profile is complete once the user has at least one profile document AND at
 * least one target role. `documentCount` is the length of `GET /documents`;
 * `targetRoles` comes from `GET /goals.target_roles`.
 */
export function isProfileComplete(
  documentCount: number,
  targetRoles: readonly string[],
): boolean {
  return documentCount > 0 && targetRoles.length > 0;
}

/**
 * An AI model is configured once a real provider is selected — the default
 * `fake` provider is a no-op stub (no real extraction/drafts), so it counts as
 * "not configured".
 */
export function isModelConfigured(provider: string): boolean {
  return provider !== "fake" && provider.length > 0;
}

export interface SetupState {
  profileComplete: boolean;
  modelConfigured: boolean;
  gmailConnected: boolean;
}

/**
 * The incomplete setup steps, in priority order, each rendered as a dashboard
 * banner. Empty when everything is set up. Gmail is optional (paste intake always
 * works), so its prompt says so.
 */
export function pendingSetupTasks(state: SetupState): SetupTask[] {
  const tasks: SetupTask[] = [];

  if (!state.profileComplete) {
    tasks.push({
      id: "profile",
      title: "Finish setting up your profile",
      description:
        "Upload your CV and define your target roles so drafts are grounded in your background.",
      ctaHref: "/setup",
      ctaLabel: "Go to Setup",
    });
  }

  if (!state.modelConfigured) {
    tasks.push({
      id: "model",
      title: "Choose an AI model",
      description:
        "You're on the no-op 'fake' provider, so extraction and drafts are off. Pick Ollama or Gemini.",
      ctaHref: "/settings",
      ctaLabel: "Open Settings",
    });
  }

  if (!state.gmailConnected) {
    tasks.push({
      id: "gmail",
      title: "Connect Gmail (optional)",
      description:
        "Connect Gmail to auto-capture recruiter emails. Paste intake works without it.",
      ctaHref: "/settings",
      ctaLabel: "Open Settings",
    });
  }

  return tasks;
}
