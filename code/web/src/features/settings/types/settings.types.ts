// View-models for the settings feature (FR-14 runtime LLM provider + FR-02 Gmail
// intake). Mirror the backend /settings contract. Field names are camelCase;
// the `LlmProvider` union matches the backend StrEnum values verbatim.

/** The runtime LLM provider the backend dispatches analysis to. */
export type LlmProvider = "fake" | "ollama" | "gemini";

/** The compute device the bundled Ollama engine boots on (SET-2). */
export type OllamaDevice = "gpu" | "cpu";

/**
 * The canonical AI actions (ADR-015), in catalog order. Each can override the
 * global default provider/model and supply a prompt template (FR-14). These ids
 * are the stable keys of the backend `action_config` map — treat as immutable.
 */
export const ACTION_IDS = [
  "filter",
  "extract",
  "research",
  "draft",
  "ai_edit",
] as const;

/** One canonical AI-action id (a key of {@link ACTION_IDS}). */
export type ActionId = (typeof ACTION_IDS)[number];

/**
 * The masked per-action override for one AI action (`GET /settings` →
 * `action_config[action]`). `provider`/`model` are `null` when the action
 * inherits the global default; `promptSet` reports whether a prompt-override
 * template is configured — the prompt text itself is NEVER returned.
 */
export interface ActionOverrideView {
  provider: LlmProvider | null;
  model: string | null;
  promptSet: boolean;
}

/** The per-action overrides keyed by action id (only actions that set one appear). */
export type ActionConfig = Partial<Record<ActionId, ActionOverrideView>>;

/**
 * The persisted runtime LLM settings (`GET /settings`). The API key is never
 * returned — only a boolean reporting whether it is stored.
 */
export interface Settings {
  llmProvider: LlmProvider;
  llmModel: string;
  ollamaBaseUrl: string;
  /** SET-2: the compute device the bundled Ollama engine boots on. */
  ollamaDevice: OllamaDevice;
  geminiKeySet: boolean;
  /** FR-14 / ADR-015: per-action provider/model/prompt overrides (sparse). */
  actionConfig: ActionConfig;
  /** FR-02: whether the Gmail OAuth client is stored. */
  gmailClientSet: boolean;
  /** FR-02: whether Gmail is connected (a token is held). */
  gmailConnected: boolean;
  /** FR-02 / ADR-014: whether at least one sync has run (a poll cursor is set). */
  gmailBackfilled: boolean;
}

/**
 * A sparse per-action override sent on save (`PUT /settings` → `action_config`).
 * Only the keys present are applied; a blank string CLEARS just that key, and an
 * emptied override reverts the action to the global default. `prompt` carries the
 * full override template (never returned by the API, only sent).
 */
export interface ActionOverrideInput {
  provider?: LlmProvider | "";
  model?: string;
  prompt?: string;
}

/**
 * Body for the saveSettings Server Action (camelCase). Every field is optional;
 * only the fields present are sent. A blank/missing key never wipes a stored key.
 * `actionConfig` is the sparse per-action override map (FR-14): omit it to leave
 * per-action config untouched; include only the actions (and keys) to change.
 */
export interface SettingsInput {
  llmProvider?: LlmProvider;
  llmModel?: string;
  ollamaBaseUrl?: string;
  /** SET-2: the bundled-engine compute device; omit to leave it unchanged. */
  ollamaDevice?: OllamaDevice;
  geminiApiKey?: string;
  actionConfig?: Partial<Record<ActionId, ActionOverrideInput>>;
}

/**
 * Which provider's stored cloud key to clear (`POST /settings/clear-key`).
 * `ollama` is keyless (a no-op); `anthropic`/`gemini` clear a real stored key.
 */
export type ClearKeyProvider = "anthropic" | "gemini" | "ollama";

/** Typed result returned by the settings Server Actions. */
export type ActionResult = { ok: true } | { ok: false; error: string };

/** Result of the testConnection Server Action: a backend provider ping. */
export interface TestConnectionResult {
  ok: boolean;
  provider: string;
  model: string;
  error: string | null;
}

/**
 * Result of the listModels Server Action (`GET /settings/models`). `models` is
 * the dropdown source for the provider; `ok: false` with an `error` means the
 * catalog could not be read (unreachable Ollama, missing/invalid key), so the UI
 * shows the message and falls back to free-text model entry.
 */
export interface ModelListResult {
  ok: boolean;
  provider: string;
  models: string[];
  error: string | null;
}

/**
 * Result of the pullOllamaModel Server Action (`POST /settings/ollama/pull`).
 * The pull now runs in the background, so `ok: true` means it was *started*; the
 * final outcome is observed by polling {@link PullProgressView}.
 */
export interface PullModelResult {
  ok: boolean;
  model: string;
  error: string | null;
}

/**
 * A snapshot of a background Ollama pull (`GET /settings/ollama/pull/progress`,
 * SET-2). `status` is Ollama's latest status line; `completed`/`total` are byte
 * counts for the current layer (`total` is 0 until a sized layer is reported, so
 * the UI shows an indeterminate bar). `done` flips true when the pull finishes
 * (success or failure); `ok` then says which, with `error` carrying the reason.
 */
export interface PullProgressView {
  model: string;
  status: string;
  completed: number;
  total: number;
  done: boolean;
  ok: boolean;
  error: string | null;
}

/**
 * Whether a background Ollama pull is still in flight (`GET
 * /settings/ollama/pull/active`, SET-2). Lets the UI re-attach to a download
 * after the user navigates away and back: `active` is true when a pull is
 * running, with `model`/`status`/`completed`/`total` describing it so the page
 * can re-arm its progress poll; otherwise only `active: false` is meaningful.
 */
export interface ActivePullView {
  active: boolean;
  model: string;
  status: string;
  completed: number;
  total: number;
}

/**
 * One curated downloadable Ollama library model (`GET /settings/ollama/catalog`).
 * `sizes` are the pullable size tags (`<name>:<size>`); an empty array means the
 * model has no size variants (pull the bare `name`).
 */
export interface OllamaCatalogModel {
  name: string;
  description: string;
  sizes: string[];
}

/**
 * Result of the searchOllamaCatalog Server Action (`GET /settings/ollama/catalog`).
 * `models` is the popularity-ordered catalog (optionally filtered by a query). The
 * lookup is a static catalog, so `ok` is effectively always true; `ok: false` with
 * an `error` only signals the backend was unreachable.
 */
export interface CatalogSearchResult {
  ok: boolean;
  models: OllamaCatalogModel[];
  error: string | null;
}

/**
 * Result of the startOllama Server Action (`POST /settings/ollama/start`). On
 * success `baseUrl` is the in-network URL the app should adopt for Ollama.
 */
export interface StartEngineResult {
  ok: boolean;
  baseUrl: string | null;
  error: string | null;
}

/**
 * Result of the runGmailPoll Server Action. `ok` is true only on a 200; a 503
 * (Gmail not configured) returns ok=false with the backend's detail message.
 */
export type GmailPollResult =
  | {
      ok: true;
      status: number;
      body: { captured: number; discarded: number; skipped: number };
    }
  | { ok: false; status: number; body: { detail: string } };

/**
 * Result of the clearApiKey Server Action (`POST /settings/clear-key`, FR-18).
 * `cleared` is true only when a stored key was actually removed (false for an
 * idempotent no-op — a keyless provider or an already-unset key). The key value
 * is NEVER returned. `ok: false` only for an unknown provider / unreachable backend.
 */
export interface ClearKeyResult {
  ok: boolean;
  provider: string;
  cleared: boolean;
  error: string | null;
}

/**
 * Result of the removeOllamaModel Server Action (`POST /settings/ollama/remove`,
 * FR-18). The mirror of {@link PullModelResult}: a failure (unknown tag, engine
 * unreachable) comes back as `ok: false` with the reason.
 */
export interface RemoveModelResult {
  ok: boolean;
  model: string;
  error: string | null;
}

/**
 * Result of the resetHistory Server Action (`POST /settings/reset-history`,
 * FR-18). On success reports the (now-zeroed) counts of what was deleted so the
 * UI can confirm the wipe; profile, goals, and settings are preserved.
 */
export type ResetHistoryResult =
  | {
      ok: true;
      counts: { conversations: number; contacts: number; importedEmails: number };
    }
  | { ok: false; error: string };
