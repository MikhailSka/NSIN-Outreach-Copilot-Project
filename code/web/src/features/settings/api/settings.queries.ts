import { apiUrl } from "@/shared/lib/api";

import {
  ACTION_IDS,
  type ActionConfig,
  type ActionId,
  type LlmProvider,
  type OllamaDevice,
  type Settings,
} from "../types/settings.types";

/** The masked per-action override DTO (`action_config[action]`) — never the prompt text. */
interface ActionOverrideDto {
  provider?: string | null;
  model?: string | null;
  prompt_set?: boolean;
}

interface SettingsResponseDto {
  llm_provider: Settings["llmProvider"];
  llm_model: string;
  ollama_base_url: string;
  ollama_device?: string | null;
  gemini_key_set: boolean;
  action_config?: Record<string, ActionOverrideDto> | null;
  gmail_client_set: boolean;
  gmail_connected: boolean;
  gmail_backfilled: boolean;
}

/** Coerce a raw provider string to the known union, or `null` when absent/unknown. */
function toProvider(value: string | null | undefined): LlmProvider | null {
  if (value === "fake" || value === "ollama" || value === "gemini") return value;
  return null;
}

/** Coerce the raw device string to the known union, defaulting to "gpu" (SET-2). */
function toDevice(value: string | null | undefined): OllamaDevice {
  return value === "cpu" ? "cpu" : "gpu";
}

/**
 * Map the masked per-action override map to view-models, keeping only the
 * canonical action ids (ADR-015) so an unexpected backend key can't leak in.
 */
function toActionConfig(
  raw: Record<string, ActionOverrideDto> | null | undefined,
): ActionConfig {
  const config: ActionConfig = {};
  if (!raw) return config;
  for (const id of ACTION_IDS) {
    const entry = raw[id];
    if (!entry) continue;
    config[id as ActionId] = {
      provider: toProvider(entry.provider),
      model: entry.model ?? null,
      promptSet: Boolean(entry.prompt_set),
    };
  }
  return config;
}

/**
 * Server-side read of the runtime LLM settings (`GET /settings`). API keys are
 * returned masked as booleans (`anthropic_key_set` / `gemini_key_set`); each
 * per-action override (FR-14) exposes provider/model + a `prompt_set` flag, never
 * the prompt text.
 */
export async function getSettings(): Promise<Settings> {
  const res = await fetch(apiUrl("/settings"), { cache: "no-store" });
  if (!res.ok) {
    throw new Error(`Failed to load settings (${res.status})`);
  }
  const dto = (await res.json()) as SettingsResponseDto;
  return {
    llmProvider: dto.llm_provider,
    llmModel: dto.llm_model,
    ollamaBaseUrl: dto.ollama_base_url,
    ollamaDevice: toDevice(dto.ollama_device),
    geminiKeySet: dto.gemini_key_set,
    actionConfig: toActionConfig(dto.action_config),
    gmailClientSet: dto.gmail_client_set,
    gmailConnected: dto.gmail_connected,
    gmailBackfilled: dto.gmail_backfilled,
  };
}
