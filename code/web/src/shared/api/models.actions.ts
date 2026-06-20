"use server";

import { apiUrl } from "@/shared/lib/api";

/** One connectable provider's selectable models (GET /settings/models/available). */
export interface ModelProviderGroup {
  provider: string;
  ok: boolean;
  models: string[];
  error: string | null;
}

/**
 * A chosen ad-hoc model override for one action run (FR-14) — the single shape the
 * dropdown, the action server-functions, and the component callbacks all share. Lives
 * here, in the model API module, so neither the server actions nor the UI re-declare it.
 */
export interface ModelOverride {
  provider: string;
  model: string;
}

/**
 * List the models available across every connectable provider (Ollama, Gemini) via
 * GET /settings/models/available — the source for the per-action "run with model X"
 * dropdown (FR-14). Never throws: an unreachable backend resolves to an empty list so
 * the menu simply offers the default model only.
 */
export async function listAvailableModels(): Promise<ModelProviderGroup[]> {
  try {
    const res = await fetch(apiUrl("/settings/models/available"), { cache: "no-store" });
    if (!res.ok) return [];
    const data = (await res.json()) as { providers?: unknown };
    if (!Array.isArray(data.providers)) return [];
    return data.providers.map((raw) => {
      const entry = raw as Partial<ModelProviderGroup>;
      return {
        provider: typeof entry.provider === "string" ? entry.provider : "unknown",
        ok: Boolean(entry.ok),
        models: Array.isArray(entry.models) ? entry.models.filter((m): m is string => typeof m === "string") : [],
        error: typeof entry.error === "string" ? entry.error : null,
      };
    });
  } catch {
    return [];
  }
}
