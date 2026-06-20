"use server";

import { revalidatePath } from "next/cache";
import { z } from "zod";

import { apiUrl } from "@/shared/lib/api";

import { ACTION_IDS } from "../types/settings.types";
import type {
  ActionId,
  ActionResult,
  ActivePullView,
  CatalogSearchResult,
  ClearKeyProvider,
  ClearKeyResult,
  GmailPollResult,
  LlmProvider,
  ModelListResult,
  OllamaCatalogModel,
  PullModelResult,
  PullProgressView,
  RemoveModelResult,
  ResetHistoryResult,
  SettingsInput,
  StartEngineResult,
  TestConnectionResult,
} from "../types/settings.types";

const providerEnum = z.enum(["fake", "ollama", "gemini"]);

/** Provider whose stored key can be cleared (FR-18) — includes the keyless ollama no-op. */
const clearKeyProviderEnum = z.enum(["anthropic", "gemini", "ollama"]);

/** One canonical AI-action id (ADR-015). */
const actionIdEnum = z.enum(ACTION_IDS);

/**
 * A sparse per-action override (FR-14). `provider`/`model`/`prompt` are each
 * optional; a blank string is a deliberate CLEAR of just that key (the backend
 * drops it, reverting the action to the global default once its override empties).
 * `provider` allows "" so a cleared provider can be sent explicitly.
 */
const actionOverrideSchema = z.object({
  provider: z.union([providerEnum, z.literal("")]).optional(),
  model: z.string().optional(),
  prompt: z.string().optional(),
});

const settingsSchema = z.object({
  llmProvider: providerEnum.optional(),
  llmModel: z.string().trim().optional(),
  ollamaBaseUrl: z.string().trim().optional(),
  // SET-2: the bundled-engine compute device (gpu/cpu); omit to leave it unchanged.
  ollamaDevice: z.enum(["gpu", "cpu"]).optional(),
  geminiApiKey: z.string().optional(),
  actionConfig: z.record(actionIdEnum, actionOverrideSchema).optional(),
});

/** Best-effort extraction of a FastAPI error body (422 detail or {error}). */
async function readApiError(res: Response, fallback: string): Promise<string> {
  try {
    const data = (await res.json()) as {
      detail?: unknown;
      error?: unknown;
      message?: unknown;
    };
    const { detail } = data;
    if (typeof detail === "string" && detail.length > 0) return detail;
    if (Array.isArray(detail) && detail.length > 0) {
      const first = detail[0] as { msg?: unknown };
      if (typeof first?.msg === "string" && first.msg.length > 0) return first.msg;
    }
    if (typeof data.error === "string" && data.error.length > 0) return data.error;
    if (typeof data.message === "string" && data.message.length > 0) return data.message;
  } catch {
    // non-JSON body — fall through to the fallback
  }
  return fallback;
}

/**
 * Persist runtime LLM settings via PUT /settings. Only the supplied fields are
 * sent; a blank API key is omitted so the backend never wipes a stored key.
 * Revalidates the settings page on success.
 */
export async function saveSettings(input: SettingsInput): Promise<ActionResult> {
  const parsed = settingsSchema.safeParse(input);
  if (!parsed.success) {
    const first = parsed.error.issues[0]?.message ?? "Invalid settings.";
    return { ok: false, error: first };
  }
  const data = parsed.data;

  // Map only the supplied camelCase fields to their snake_case backend keys.
  // Blank keys are dropped (leaving a stored key untouched).
  const payload: Record<string, unknown> = {};
  if (data.llmProvider !== undefined) payload.llm_provider = data.llmProvider;
  if (data.llmModel !== undefined) payload.llm_model = data.llmModel;
  if (data.ollamaBaseUrl !== undefined) payload.ollama_base_url = data.ollamaBaseUrl;
  if (data.ollamaDevice !== undefined) payload.ollama_device = data.ollamaDevice;
  if (data.geminiApiKey && data.geminiApiKey.length > 0) {
    payload.gemini_api_key = data.geminiApiKey;
  }
  // FR-14: forward the sparse per-action override map verbatim (the keys are
  // already snake_case-compatible action ids + provider/model/prompt). Only the
  // keys the caller set are present on each action; a key sent as "" clears just
  // that key, and an emptied override reverts the action to the global default.
  if (data.actionConfig !== undefined) {
    payload.action_config = data.actionConfig;
  }

  try {
    const res = await fetch(apiUrl("/settings"), {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
      cache: "no-store",
    });
    if (!res.ok) {
      return {
        ok: false,
        error: await readApiError(res, `Could not save settings (${res.status}).`),
      };
    }
  } catch {
    return { ok: false, error: "Could not reach the backend." };
  }

  revalidatePath("/settings");
  return { ok: true };
}

/**
 * Ping the currently-saved provider via POST /settings/test. Returns the
 * backend's {ok, provider, model, error} verdict so the UI can show a green
 * check or a red error. A network failure is surfaced as ok=false.
 */
export async function testConnection(): Promise<TestConnectionResult> {
  try {
    const res = await fetch(apiUrl("/settings/test"), {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      cache: "no-store",
    });
    const data = (await res.json()) as {
      ok?: boolean;
      provider?: string;
      model?: string;
      error?: string | null;
    };
    return {
      ok: Boolean(data.ok),
      provider: data.provider ?? "",
      model: data.model ?? "",
      error: data.error ?? null,
    };
  } catch {
    return {
      ok: false,
      provider: "",
      model: "",
      error: "Could not reach the backend.",
    };
  }
}

/**
 * List the models available to a provider via GET /settings/models. Powers the
 * model dropdown. Always resolves to a typed result: a catalog failure
 * (unreachable Ollama, missing/invalid key) comes back as ok=false with the
 * backend's message so the UI can show it and fall back to free-text entry.
 */
export async function listModels(provider: LlmProvider): Promise<ModelListResult> {
  const parsed = providerEnum.safeParse(provider);
  if (!parsed.success) {
    return { ok: false, provider, models: [], error: "Unknown provider." };
  }
  try {
    const res = await fetch(
      apiUrl(`/settings/models?provider=${encodeURIComponent(parsed.data)}`),
      { cache: "no-store" },
    );
    if (!res.ok) {
      return {
        ok: false,
        provider,
        models: [],
        error: await readApiError(res, `Could not list models (${res.status}).`),
      };
    }
    const data = (await res.json()) as {
      ok?: boolean;
      provider?: string;
      models?: string[];
      error?: string | null;
    };
    return {
      ok: Boolean(data.ok),
      provider: data.provider ?? provider,
      models: Array.isArray(data.models) ? data.models : [],
      error: data.error ?? null,
    };
  } catch {
    return { ok: false, provider, models: [], error: "Could not reach the backend." };
  }
}

/**
 * Coerce one raw catalog entry into a typed {@link OllamaCatalogModel}, defending
 * against a malformed payload (missing fields, non-array sizes) so a bad row never
 * breaks the browse UI — it just renders with safe defaults.
 */
function toCatalogModel(raw: unknown): OllamaCatalogModel {
  const entry = (raw ?? {}) as {
    name?: unknown;
    description?: unknown;
    sizes?: unknown;
  };
  return {
    name: typeof entry.name === "string" ? entry.name : "",
    description: typeof entry.description === "string" ? entry.description : "",
    sizes: Array.isArray(entry.sizes)
      ? entry.sizes.filter((s): s is string => typeof s === "string")
      : [],
  };
}

/**
 * Browse the curated downloadable-model catalog via GET /settings/ollama/catalog.
 * Read-only (no revalidatePath): a blank query lists the whole catalog, otherwise
 * the backend substring-filters by name/description. Always resolves to a typed
 * result; an unreachable backend comes back as ok=false with an empty list so the
 * UI can show the message. Mirrors {@link listModels}.
 */
export async function searchOllamaCatalog(
  query: string,
): Promise<CatalogSearchResult> {
  try {
    const res = await fetch(
      apiUrl(`/settings/ollama/catalog?query=${encodeURIComponent(query.trim())}`),
      { cache: "no-store" },
    );
    if (!res.ok) {
      return {
        ok: false,
        models: [],
        error: await readApiError(res, `Could not load the catalog (${res.status}).`),
      };
    }
    const data = (await res.json()) as {
      ok?: boolean;
      models?: unknown;
      error?: string | null;
    };
    return {
      ok: Boolean(data.ok),
      models: Array.isArray(data.models) ? data.models.map(toCatalogModel) : [],
      error: data.error ?? null,
    };
  } catch {
    return { ok: false, models: [], error: "Could not reach the backend." };
  }
}

/**
 * Start a background download of an Ollama model via POST /settings/ollama/pull.
 * Returns quickly: `ok: true` means the pull was *started* (it no longer blocks
 * until the download finishes). The caller then polls {@link getPullProgress} for
 * live progress and the final outcome. A start failure (e.g. blank model, or an
 * unreachable backend) comes back as `ok: false` with the reason.
 */
export async function pullOllamaModel(model: string): Promise<PullModelResult> {
  const trimmed = model.trim();
  if (trimmed.length === 0) {
    return { ok: false, model: "", error: "Enter a model name to download." };
  }
  try {
    const res = await fetch(apiUrl("/settings/ollama/pull"), {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ model: trimmed }),
      cache: "no-store",
    });
    if (!res.ok) {
      return {
        ok: false,
        model: trimmed,
        error: await readApiError(res, `Pull failed (${res.status}).`),
      };
    }
    const data = (await res.json()) as {
      ok?: boolean;
      model?: string;
      error?: string | null;
    };
    // No revalidate here — the model isn't installed yet, only the pull *started*.
    // The polling flow refreshes the model list once the pull completes.
    return {
      ok: Boolean(data.ok),
      model: data.model ?? trimmed,
      error: data.error ?? null,
    };
  } catch {
    return { ok: false, model: trimmed, error: "Could not reach the backend." };
  }
}

/**
 * Poll the progress of a background Ollama pull via
 * GET /settings/ollama/pull/progress?model=… (SET-2). Always resolves to a typed
 * {@link PullProgressView}; the response is parsed defensively (missing fields
 * fall back to safe defaults). An unreachable backend comes back as a not-done
 * `status: "unreachable"` snapshot so the caller can keep polling or surface it,
 * never throwing. Read-only — no revalidatePath.
 */
export async function getPullProgress(model: string): Promise<PullProgressView> {
  try {
    const res = await fetch(
      apiUrl(`/settings/ollama/pull/progress?model=${encodeURIComponent(model)}`),
      { cache: "no-store" },
    );
    if (!res.ok) {
      return {
        model,
        status: "unreachable",
        completed: 0,
        total: 0,
        done: false,
        ok: false,
        error: "Could not reach the backend.",
      };
    }
    const data = (await res.json()) as {
      model?: string;
      status?: string;
      completed?: number;
      total?: number;
      done?: boolean;
      ok?: boolean;
      error?: string | null;
    };
    return {
      model: data.model ?? model,
      status: typeof data.status === "string" ? data.status : "unknown",
      completed: typeof data.completed === "number" ? data.completed : 0,
      total: typeof data.total === "number" ? data.total : 0,
      done: Boolean(data.done),
      ok: Boolean(data.ok),
      error: data.error ?? null,
    };
  } catch {
    return {
      model,
      status: "unreachable",
      completed: 0,
      total: 0,
      done: false,
      ok: false,
      error: "Could not reach the backend.",
    };
  }
}

/**
 * Ask whether any background Ollama pull is still in flight via
 * GET /settings/ollama/pull/active (SET-2). Lets the settings UI re-attach to a
 * download after the user navigates away and back: on mount it calls this and, if
 * `active` is true, re-arms its progress poll for the reported model. Always
 * resolves to a typed {@link ActivePullView}, parsed defensively; an unreachable
 * backend (or any failure) comes back as a not-active snapshot so the caller never
 * throws and simply shows no resume. Read-only — no revalidatePath.
 */
export async function getActivePull(): Promise<ActivePullView> {
  try {
    const res = await fetch(apiUrl("/settings/ollama/pull/active"), {
      cache: "no-store",
    });
    if (!res.ok) {
      return { active: false, model: "", status: "", completed: 0, total: 0 };
    }
    const data = (await res.json()) as {
      active?: boolean;
      model?: string;
      status?: string;
      completed?: number;
      total?: number;
    };
    return {
      active: Boolean(data.active),
      model: typeof data.model === "string" ? data.model : "",
      status: typeof data.status === "string" ? data.status : "",
      completed: typeof data.completed === "number" ? data.completed : 0,
      total: typeof data.total === "number" ? data.total : 0,
    };
  } catch {
    return { active: false, model: "", status: "", completed: 0, total: 0 };
  }
}

/**
 * Start the bundled Ollama engine container via POST /settings/ollama/start.
 * Blocks until the engine answers (the UI shows a spinner). On success returns
 * the in-network base URL the app should adopt so the caller can save it.
 */
export async function startOllama(): Promise<StartEngineResult> {
  try {
    const res = await fetch(apiUrl("/settings/ollama/start"), {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      cache: "no-store",
    });
    if (!res.ok) {
      return {
        ok: false,
        baseUrl: null,
        error: await readApiError(res, `Could not start Ollama (${res.status}).`),
      };
    }
    const data = (await res.json()) as {
      ok?: boolean;
      base_url?: string | null;
      error?: string | null;
    };
    if (data.ok) revalidatePath("/settings");
    return {
      ok: Boolean(data.ok),
      baseUrl: data.base_url ?? null,
      error: data.error ?? null,
    };
  } catch {
    return { ok: false, baseUrl: null, error: "Could not reach the backend." };
  }
}

/**
 * Disconnect Gmail via POST /settings/gmail/disconnect (clears the stored token).
 * Revalidates the settings page.
 */
export async function disconnectGmail(): Promise<ActionResult> {
  try {
    const res = await fetch(apiUrl("/settings/gmail/disconnect"), {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      cache: "no-store",
    });
    if (!res.ok) {
      return {
        ok: false,
        error: await readApiError(res, `Could not disconnect Gmail (${res.status}).`),
      };
    }
  } catch {
    return { ok: false, error: "Could not reach the backend." };
  }
  revalidatePath("/settings");
  return { ok: true };
}

/**
 * Trigger a Gmail intake poll via POST /intake/poll. A 200 returns the
 * captured/discarded/skipped counts; a 503 (Gmail not configured) returns
 * ok=false with the backend's detail message — paste intake still works.
 */
export async function runGmailPoll(): Promise<GmailPollResult> {
  try {
    const res = await fetch(apiUrl("/intake/poll"), {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      cache: "no-store",
    });
    if (!res.ok) {
      const detail = await readApiError(
        res,
        "Gmail not configured — paste intake still works.",
      );
      return { ok: false, status: res.status, body: { detail } };
    }
    const data = (await res.json()) as {
      captured?: number;
      discarded?: number;
      skipped?: number;
    };
    revalidatePath("/settings");
    return {
      ok: true,
      status: res.status,
      body: {
        captured: data.captured ?? 0,
        discarded: data.discarded ?? 0,
        skipped: data.skipped ?? 0,
      },
    };
  } catch {
    return {
      ok: false,
      status: 0,
      body: { detail: "Could not reach the backend." },
    };
  }
}

/**
 * Clear a provider's stored cloud API key via POST /settings/clear-key (FR-18).
 * Sends `{ provider }`; on success the key shows as unset on the next read.
 * Clearing is idempotent — a keyless provider (`ollama`) or an already-unset key
 * returns `ok: true, cleared: false`. Revalidates the settings page on success.
 */
export async function clearApiKey(
  provider: ClearKeyProvider,
): Promise<ClearKeyResult> {
  const parsed = clearKeyProviderEnum.safeParse(provider);
  if (!parsed.success) {
    return { ok: false, provider, cleared: false, error: "Unknown provider." };
  }
  try {
    const res = await fetch(apiUrl("/settings/clear-key"), {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ provider: parsed.data }),
      cache: "no-store",
    });
    if (!res.ok) {
      return {
        ok: false,
        provider,
        cleared: false,
        error: await readApiError(res, `Could not clear the key (${res.status}).`),
      };
    }
    const data = (await res.json()) as {
      ok?: boolean;
      provider?: string;
      cleared?: boolean;
      error?: string | null;
    };
    if (data.ok) revalidatePath("/settings");
    return {
      ok: Boolean(data.ok),
      provider: data.provider ?? provider,
      cleared: Boolean(data.cleared),
      error: data.error ?? null,
    };
  } catch {
    return {
      ok: false,
      provider,
      cleared: false,
      error: "Could not reach the backend.",
    };
  }
}

/**
 * Remove an installed Ollama model via POST /settings/ollama/remove (FR-18).
 * The mirror of {@link pullOllamaModel}: sends `{ model }`, reclaims disk and
 * drops the tag from discovery. A failure (unknown tag, engine unreachable)
 * comes back as `ok: false` with the reason. Revalidates on success so the
 * refreshed model list no longer offers the tag.
 */
export async function removeOllamaModel(model: string): Promise<RemoveModelResult> {
  const trimmed = model.trim();
  if (trimmed.length === 0) {
    return { ok: false, model: "", error: "No model to remove." };
  }
  try {
    const res = await fetch(apiUrl("/settings/ollama/remove"), {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ model: trimmed }),
      cache: "no-store",
    });
    if (!res.ok) {
      return {
        ok: false,
        model: trimmed,
        error: await readApiError(res, `Remove failed (${res.status}).`),
      };
    }
    const data = (await res.json()) as {
      ok?: boolean;
      model?: string;
      error?: string | null;
    };
    if (data.ok) revalidatePath("/settings");
    return {
      ok: Boolean(data.ok),
      model: data.model ?? trimmed,
      error: data.error ?? null,
    };
  } catch {
    return { ok: false, model: trimmed, error: "Could not reach the backend." };
  }
}

/**
 * Wipe all conversations, contacts, and staged imports via
 * POST /settings/reset-history (FR-18). Preserves the owner profile, goals, and
 * settings (provider/model, stored keys, the Gmail token); only the Gmail poll
 * cursor is cleared, returning the dashboard to the import-history prompt. On
 * success returns the (now-zeroed) counts of what was removed and revalidates
 * the whole route tree (the dashboard / pipeline are now empty).
 */
export async function resetHistory(): Promise<ResetHistoryResult> {
  try {
    const res = await fetch(apiUrl("/settings/reset-history"), {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      cache: "no-store",
    });
    if (!res.ok) {
      return {
        ok: false,
        error: await readApiError(res, `Could not reset history (${res.status}).`),
      };
    }
    const data = (await res.json()) as {
      conversations?: number;
      contacts?: number;
      imported_emails?: number;
    };
    // The wipe touches the whole app — refresh every route that reads history.
    revalidatePath("/", "layout");
    return {
      ok: true,
      counts: {
        conversations: data.conversations ?? 0,
        contacts: data.contacts ?? 0,
        importedEmails: data.imported_emails ?? 0,
      },
    };
  } catch {
    return { ok: false, error: "Could not reach the backend." };
  }
}
