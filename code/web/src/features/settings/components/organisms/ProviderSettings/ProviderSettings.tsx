"use client";

import { useCallback, useEffect, useRef, useState, type FormEvent } from "react";

import { Badge } from "@/shared/components/ui/Badge";
import { Button } from "@/shared/components/ui/Button";
import { Field } from "@/shared/components/ui/Field";
import { Input } from "@/shared/components/ui/Input";
import { Spinner } from "@/shared/components/ui/Spinner";

import {
  getActivePull,
  getPullProgress,
  listModels,
  pullOllamaModel,
  removeOllamaModel,
  saveSettings,
  startOllama,
  testConnection,
} from "../../../api/settings.actions";
import { ACTION_IDS } from "../../../types/settings.types";
import type {
  ActionId,
  ActionOverrideInput,
  LlmProvider,
  OllamaDevice,
  PullModelResult,
  RemoveModelResult,
  Settings,
  TestConnectionResult,
} from "../../../types/settings.types";
import { GeminiKeyHelp } from "../../molecules/GeminiKeyHelp";
import { ModelPicker, type ModelPickerState } from "../../molecules/ModelPicker";
import { OllamaModelDownload } from "../../molecules/OllamaModelDownload";
import { OllamaModelRemove } from "../../molecules/OllamaModelRemove";
import {
  OllamaPullProgress,
  type PullProgressSnapshot,
} from "../../molecules/OllamaPullProgress";

interface ProviderSettingsProps {
  settings: Settings;
}

/** A user-facing provider that can be selected (the "fake" provider is internal). */
type SelectableProvider = "ollama" | "gemini";

interface ProviderOption {
  value: SelectableProvider;
  label: string;
}

const providerOptions: ProviderOption[] = [
  { value: "ollama", label: "Local Ollama" },
  { value: "gemini", label: "Gemini" },
];

interface DeviceOption {
  value: OllamaDevice;
  label: string;
}

/** SET-2: the bundled-engine compute devices, shown as a segmented control. */
const deviceOptions: DeviceOption[] = [
  { value: "gpu", label: "GPU" },
  { value: "cpu", label: "CPU" },
];

/**
 * A sensible default model per provider, used when switching providers so the
 * Model field never carries another provider's value.
 */
const DEFAULT_MODELS: Record<SelectableProvider, string> = {
  ollama: "qwen2.5",
  gemini: "gemini-1.5-flash",
};

const ollamaHostHelp = "http://host.docker.internal:11434";

type SaveState =
  | { kind: "idle" }
  | { kind: "saving" }
  | { kind: "saved" }
  | { kind: "error"; message: string };

type TestState =
  | { kind: "idle" }
  | { kind: "testing" }
  | { kind: "done"; result: TestConnectionResult };

/**
 * Map the saved provider to a selectable one. The internal "fake" provider has
 * no UI control, so it defaults the chooser to Ollama (the recommended free path).
 */
function initialProvider(provider: LlmProvider): SelectableProvider {
  if (provider === "gemini" || provider === "ollama") {
    return provider;
  }
  return "ollama";
}

/**
 * The model to show on first render: keep the saved model when the saved provider
 * is a real selectable one; otherwise default to the displayed provider's model
 * so the field isn't a mismatched leftover from the internal "fake" provider.
 */
function initialModel(settings: Settings, displayed: SelectableProvider): string {
  if (settings.llmProvider === "ollama" || settings.llmProvider === "gemini") {
    return settings.llmModel;
  }
  return DEFAULT_MODELS[displayed];
}

/**
 * FR-14 runtime provider surface. Lets the user choose the LLM provider and model,
 * and supply provider-specific config (Ollama base URL / Gemini key). The Model
 * field is a dropdown populated live from the provider — Ollama's installed tags
 * (`/api/tags`) and the Gemini model API — with a Refresh control, a "Custom…"
 * escape hatch, and (for Ollama) an in-app model download. Saves via
 * `saveSettings` and pings the saved provider via `testConnection`. A blank key
 * field is never sent, so a stored key is kept.
 */
export function ProviderSettings({ settings }: ProviderSettingsProps) {
  const startProvider = initialProvider(settings.llmProvider);
  const [provider, setProvider] = useState<SelectableProvider>(startProvider);
  const [model, setModel] = useState(() => initialModel(settings, startProvider));
  const [ollamaUrl, setOllamaUrl] = useState(settings.ollamaBaseUrl);
  // SET-2: the bundled-engine compute device (GPU default | CPU). Defaults to the
  // saved choice so the toggle reflects what the engine will boot on.
  const [device, setDevice] = useState<OllamaDevice>(settings.ollamaDevice ?? "gpu");
  const [geminiKey, setGeminiKey] = useState("");
  const [saveState, setSaveState] = useState<SaveState>({ kind: "idle" });
  const [testState, setTestState] = useState<TestState>({ kind: "idle" });
  // "Apply to all actions": push the chosen provider+model onto every per-action
  // override in one save, so the global choice takes effect everywhere at once.
  const [applyState, setApplyState] = useState<
    | { kind: "idle" }
    | { kind: "applying" }
    | { kind: "done" }
    | { kind: "error"; message: string }
  >({ kind: "idle" });

  // SET-2: live model list for the dropdown.
  const [models, setModels] = useState<string[]>([]);
  const [modelsState, setModelsState] = useState<ModelPickerState>("idle");
  const [modelsError, setModelsError] = useState<string | null>(null);
  const [pulling, setPulling] = useState(false);
  const [pullResult, setPullResult] = useState<PullModelResult | null>(null);
  // SET-2 background pull: the tag currently downloading (drives the polling
  // effect + the progress panel), and its latest progress snapshot.
  const [pullingModel, setPullingModel] = useState<string | null>(null);
  const [pullProgress, setPullProgress] = useState<PullProgressSnapshot | null>(null);
  // SET-2 resume guard: flips true the moment a local pull starts, so the mount-time
  // resume check never clobbers a download the user kicked off while it was in flight.
  const localPullStartedRef = useRef(false);
  // FR-18: remove an installed Ollama model (next to the FR-16 download control).
  const [removing, setRemoving] = useState(false);
  const [removeResult, setRemoveResult] = useState<RemoveModelResult | null>(null);
  const [startState, setStartState] = useState<"idle" | "starting" | "error">("idle");
  const [startError, setStartError] = useState<string | null>(null);

  const loadModels = useCallback(async (target: SelectableProvider) => {
    setModelsState("loading");
    setModelsError(null);
    const result = await listModels(target);
    if (result.ok) {
      setModels(result.models);
      setModelsState("idle");
      // Snap the selection to an actually-available model when the current one
      // isn't offered (e.g. just switched provider), but keep a valid choice.
      if (result.models.length > 0) {
        setModel((prev) =>
          result.models.includes(prev) ? prev : (result.models[0] ?? prev),
        );
      }
    } else {
      setModels([]);
      setModelsState("error");
      setModelsError(result.error);
    }
  }, []);

  // Load the model list for the selected provider on mount and whenever it
  // changes. Key-bearing providers without a stored key resolve quickly to a
  // "save your key" message (the backend short-circuits — no doomed API call).
  useEffect(() => {
    void loadModels(provider);
  }, [provider, loadModels]);

  function handleProviderChange(next: SelectableProvider) {
    setProvider(next);
    setModel(DEFAULT_MODELS[next]);
    // Re-baseline the device toggle to the saved choice (mirrors `model`).
    setDevice(settings.ollamaDevice ?? "gpu");
    setPullResult(null);
    setApplyState({ kind: "idle" });
  }

  async function handleSave(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const trimmedModel = model.trim();
    if (trimmedModel.length === 0) {
      setSaveState({ kind: "error", message: "Choose or enter a model name." });
      return;
    }
    setSaveState({ kind: "saving" });

    // SET-2: only persist the device for the Ollama provider; detect a change so we
    // can restart the engine on the new device after the save succeeds.
    const deviceChanged = provider === "ollama" && device !== settings.ollamaDevice;
    const result = await saveSettings({
      llmProvider: provider,
      llmModel: trimmedModel,
      ollamaBaseUrl: provider === "ollama" ? ollamaUrl.trim() : undefined,
      ollamaDevice: provider === "ollama" ? device : undefined,
      geminiApiKey: provider === "gemini" && geminiKey.length > 0 ? geminiKey : undefined,
    });

    if (result.ok) {
      setSaveState({ kind: "saved" });
      // Clear the secret field once stored; the boolean marker reflects state.
      setGeminiKey("");
      // A newly-saved key or base URL may now enable model discovery.
      void loadModels(provider);
      // The engine only picks up a device change on (re)start — recreate it on the
      // newly-chosen device so "Start Ollama" semantics apply to the toggle too.
      if (deviceChanged) {
        await restartOnDevice();
      }
    } else {
      setSaveState({ kind: "error", message: result.error });
    }
  }

  /**
   * Apply a just-saved device change by (re)starting the bundled engine, which
   * recreates the container on the new device (SET-2). Reuses the Start-Ollama
   * state for the spinner/feedback; a failure surfaces inline like a manual start.
   */
  async function restartOnDevice() {
    setStartState("starting");
    setStartError(null);
    const result = await startOllama();
    if (result.ok) {
      setStartState("idle");
      if (result.baseUrl) {
        setOllamaUrl(result.baseUrl);
      }
      void loadModels("ollama");
    } else {
      setStartState("error");
      setStartError(result.error ?? "Could not restart Ollama on the new device.");
    }
  }

  /**
   * Pin the current provider + model onto EVERY per-action AI setting in one save
   * (FR-14). Per-action overrides otherwise inherit the global default; this makes
   * the global choice take effect everywhere at once — and works for Local Ollama
   * exactly as for Gemini, since it applies whichever provider is selected.
   */
  async function handleApplyToAll() {
    const trimmedModel = model.trim();
    if (trimmedModel.length === 0) {
      setApplyState({ kind: "error", message: "Choose or enter a model first." });
      return;
    }
    setApplyState({ kind: "applying" });
    const actionConfig: Partial<Record<ActionId, ActionOverrideInput>> = {};
    for (const id of ACTION_IDS) {
      actionConfig[id] = { provider, model: trimmedModel };
    }
    const result = await saveSettings({
      llmProvider: provider,
      llmModel: trimmedModel,
      ollamaBaseUrl: provider === "ollama" ? ollamaUrl.trim() : undefined,
      geminiApiKey: provider === "gemini" && geminiKey.length > 0 ? geminiKey : undefined,
      actionConfig,
    });
    if (result.ok) {
      setApplyState({ kind: "done" });
      setGeminiKey("");
    } else {
      setApplyState({ kind: "error", message: result.error });
    }
  }

  async function handleTest() {
    setTestState({ kind: "testing" });
    const result = await testConnection();
    setTestState({ kind: "done", result });
  }

  async function handlePull(tag: string) {
    // Mark a local pull as started so a concurrent mount-time resume defers to it.
    localPullStartedRef.current = true;
    setPulling(true);
    setPullingModel(tag);
    setPullProgress(null);
    setPullResult(null);
    // The pull now runs in the BACKGROUND: this call returns once it has started.
    const result = await pullOllamaModel(tag);
    if (!result.ok) {
      // Failed to even start (blank tag, unreachable backend) — report and stop.
      setPullResult(result);
      setPulling(false);
      setPullingModel(null);
      return;
    }
    // Started: the polling effect (keyed on `pullingModel`) takes over from here,
    // surfacing progress and the final outcome.
  }

  // SET-2: while a background pull is in flight, poll its progress every 1500ms.
  // Keyed on `pullingModel` so it starts when a pull begins and tears down cleanly
  // when it ends or the component unmounts. A `cancelled` flag + timeout handle
  // guard against overlapping polls and post-unmount state updates.
  useEffect(() => {
    if (!pullingModel) return;
    const tag = pullingModel;
    let cancelled = false;
    let timer: ReturnType<typeof setTimeout> | undefined;

    async function poll() {
      const progress = await getPullProgress(tag);
      if (cancelled) return;
      setPullProgress({
        status: progress.status,
        completed: progress.completed,
        total: progress.total,
      });
      if (progress.done) {
        setPullResult({ ok: progress.ok, model: tag, error: progress.error });
        if (progress.ok) {
          setModel(tag);
          void loadModels("ollama");
        }
        setPulling(false);
        setPullingModel(null);
        return;
      }
      timer = setTimeout(() => void poll(), 1500);
    }

    void poll();

    return () => {
      cancelled = true;
      if (timer) clearTimeout(timer);
    };
  }, [pullingModel, loadModels]);

  // SET-2 resume: a background pull keeps running server-side even if the user
  // navigates away. On mount, ask the backend whether one is still in flight and,
  // if so, adopt it — seeding `pullingModel` re-arms the polling effect above, so
  // the progress bar reappears and runs to completion. Mount-only (empty deps) with
  // a cancelled flag against a post-unmount update. The ref guard means it never
  // clobbers a pull the user kicked off locally while this request was in flight.
  useEffect(() => {
    let cancelled = false;

    async function resume() {
      const result = await getActivePull();
      // Bail if unmounted, nothing is in flight, or a local pull already took over.
      if (cancelled || localPullStartedRef.current) return;
      if (!result.active || !result.model) return;
      setPullingModel(result.model);
      setPulling(true);
      setPullProgress({
        status: result.status,
        completed: result.completed,
        total: result.total,
      });
    }

    void resume();

    return () => {
      cancelled = true;
    };
  }, []);

  async function handleRemove(tag: string) {
    setRemoving(true);
    setRemoveResult(null);
    const result = await removeOllamaModel(tag);
    setRemoveResult(result);
    setRemoving(false);
    if (result.ok) {
      // The removed tag may have been the selected model — let the refreshed list
      // re-snap the selection to a still-installed model.
      void loadModels("ollama");
    }
  }

  async function handleStart() {
    setStartState("starting");
    setStartError(null);
    const result = await startOllama();
    if (result.ok && result.baseUrl) {
      setStartState("idle");
      // Auto-fix the base URL to the just-started engine and persist it, then
      // load its models (the bundled engine is reachable at the returned URL).
      setOllamaUrl(result.baseUrl);
      await saveSettings({ ollamaBaseUrl: result.baseUrl });
      void loadModels("ollama");
    } else {
      setStartState("error");
      setStartError(result.error ?? "Could not start Ollama.");
    }
  }

  return (
    <form data-testid="provider-settings" onSubmit={handleSave} className="space-y-5">
      <div className="flex flex-wrap items-center gap-2 text-sm text-muted">
        <span>Active:</span>
        <Badge tone="indigo" data-testid="active-provider">
          {settings.llmProvider} / {settings.llmModel}
        </Badge>
      </div>

      <fieldset data-testid="provider-choice" className="space-y-2">
        <legend className="text-sm font-medium text-fg-soft">Provider</legend>
        <div className="inline-flex rounded-full border border-line bg-[rgba(255,255,255,0.03)] p-[3px]">
          {providerOptions.map((option) => {
            const active = provider === option.value;
            return (
              <label
                key={option.value}
                className={`inline-flex cursor-pointer items-center gap-[7px] rounded-full px-[18px] py-2 text-[13px] font-semibold transition-colors ${
                  active
                    ? "accent-grad text-white"
                    : "text-muted hover:text-fg"
                }`}
              >
                <input
                  type="radio"
                  name="llm-provider"
                  className="sr-only"
                  value={option.value}
                  checked={active}
                  onChange={() => handleProviderChange(option.value)}
                />
                {option.label}
              </label>
            );
          })}
        </div>
      </fieldset>

      <ModelPicker
        models={models}
        value={model}
        onChange={setModel}
        onRefresh={() => void loadModels(provider)}
        state={modelsState}
        error={modelsError}
        disabled={saveState.kind === "saving"}
      />

      <div className="flex flex-wrap items-center gap-2">
        <Button
          type="button"
          variant="secondary"
          data-testid="apply-to-all-actions"
          onClick={handleApplyToAll}
          disabled={applyState.kind === "applying" || model.trim().length === 0}
        >
          {applyState.kind === "applying" ? "Applying…" : "Apply to all actions"}
        </Button>
        <span className="text-xs text-muted">
          Use this provider &amp; model for every per-action AI setting (below).
        </span>
        {applyState.kind === "done" ? (
          <span
            data-testid="apply-to-all-done"
            className="text-xs font-medium text-good"
          >
            Applied to all {ACTION_IDS.length} actions.
          </span>
        ) : null}
        {applyState.kind === "error" ? (
          <span data-testid="apply-to-all-error" className="text-xs text-bad">
            {applyState.message}
          </span>
        ) : null}
      </div>

      {provider === "ollama" && (modelsState === "error" || startState !== "idle") ? (
        <div
          data-testid="ollama-start"
          className="glass flex flex-wrap items-center gap-3 rounded-[14px] p-4"
        >
          <Button
            type="button"
            data-testid="start-ollama"
            onClick={handleStart}
            disabled={startState === "starting"}
          >
            {startState === "starting" ? <Spinner className="h-4 w-4" /> : null}
            {startState === "starting" ? "Starting Ollama…" : "Start Ollama"}
          </Button>
          {startState === "starting" ? (
            <span className="text-xs text-fg-soft">
              Booting the bundled Ollama engine in Docker — the first start downloads
              the image and can take a minute.
            </span>
          ) : startState === "error" ? (
            <span data-testid="start-ollama-error" className="text-xs text-bad">
              {startError}
            </span>
          ) : (
            <span className="text-xs text-fg-soft">
              Ollama isn&apos;t reachable. Start the bundled engine — no host setup needed.
            </span>
          )}
        </div>
      ) : null}

      {provider === "ollama" ? (
        <Field
          htmlFor="ollama-url"
          label="Ollama base URL"
          hint={`The backend runs in Docker — use ${ollamaHostHelp} to reach Ollama on your host (http://localhost:11434 will not reach the host from the container).`}
        >
          <Input
            id="ollama-url"
            data-testid="ollama-url"
            value={ollamaUrl}
            onChange={(e) => setOllamaUrl(e.target.value)}
            placeholder={ollamaHostHelp}
          />
        </Field>
      ) : null}

      {provider === "ollama" ? (
        <fieldset data-testid="ollama-device" className="space-y-2">
          <legend className="text-sm font-medium text-fg-soft">
            Compute device
          </legend>
          <div className="inline-flex rounded-full border border-line bg-[rgba(255,255,255,0.03)] p-[3px]">
            {deviceOptions.map((option) => {
              const active = device === option.value;
              return (
                <label
                  key={option.value}
                  className={`inline-flex cursor-pointer items-center gap-[7px] rounded-full px-[18px] py-2 text-[13px] font-semibold transition-colors ${
                    active
                      ? "accent-grad text-white"
                      : "text-muted hover:text-fg"
                  }`}
                >
                  <input
                    type="radio"
                    name="ollama-device"
                    className="sr-only"
                    value={option.value}
                    data-testid={`ollama-device-${option.value}`}
                    checked={active}
                    onChange={() => setDevice(option.value)}
                  />
                  {option.label}
                </label>
              );
            })}
          </div>
          <p className="text-xs text-muted">
            GPU uses your NVIDIA card; CPU avoids it (slower).
          </p>
          {startState === "starting" && device !== settings.ollamaDevice ? (
            <p
              data-testid="ollama-device-restarting"
              className="inline-flex items-center gap-1.5 text-xs text-fg-soft"
            >
              <Spinner className="h-3.5 w-3.5" />
              Restarting Ollama on {device.toUpperCase()}…
            </p>
          ) : null}
        </fieldset>
      ) : null}

      {provider === "ollama" ? (
        <OllamaModelDownload
          onPull={handlePull}
          pulling={pulling}
          result={pullResult}
          disabled={saveState.kind === "saving"}
        />
      ) : null}

      {provider === "ollama" && pullingModel ? (
        <OllamaPullProgress model={pullingModel} progress={pullProgress} />
      ) : null}

      {provider === "ollama" ? (
        <OllamaModelRemove
          models={models}
          onRemove={handleRemove}
          removing={removing}
          result={removeResult}
          disabled={saveState.kind === "saving"}
        />
      ) : null}

      {provider === "gemini" ? (
        <Field
          htmlFor="gemini-key"
          label="Gemini API key"
          hint="Leave blank to keep the stored key; entering a value replaces it."
        >
          <Input
            id="gemini-key"
            data-testid="gemini-key"
            type="password"
            value={geminiKey}
            onChange={(e) => setGeminiKey(e.target.value)}
            placeholder={settings.geminiKeySet ? "•••••••• (stored)" : "AIza…"}
          />
          {settings.geminiKeySet ? (
            <span data-testid="gemini-key-set" className="text-xs font-medium text-good">
              Key is set ✓
            </span>
          ) : null}
          <GeminiKeyHelp />
        </Field>
      ) : null}

      <p className="text-xs text-muted">
        Your key is stored locally on your machine and never leaves it except to the
        provider you choose.
      </p>
      {provider === "gemini" ? (
        <p data-testid="model-fetch-help" className="text-xs text-muted">
          Save your (free-tier) API key, then Refresh to load the available models for your account.
        </p>
      ) : null}
      {provider === "ollama" ? (
        <p data-testid="ollama-help" className="text-xs text-muted">
          Free &amp; local — start Ollama on your host, then pick an installed model
          or download one above.
        </p>
      ) : null}

      <div className="flex flex-wrap items-center gap-3">
        <Button type="submit" data-testid="save-settings" disabled={saveState.kind === "saving"}>
          {saveState.kind === "saving" ? "Saving…" : "Save"}
        </Button>
        <Button
          type="button"
          variant="secondary"
          data-testid="test-connection"
          onClick={handleTest}
          disabled={testState.kind === "testing"}
        >
          {testState.kind === "testing" ? "Testing…" : "Test connection"}
        </Button>
        {saveState.kind === "saved" ? (
          <span data-testid="settings-saved" className="text-sm font-medium text-good">
            Saved.
          </span>
        ) : null}
        {saveState.kind === "error" ? (
          <span data-testid="settings-error" className="text-sm text-bad">
            {saveState.message}
          </span>
        ) : null}
      </div>

      {testState.kind === "done" ? (
        <p
          data-testid="test-result"
          className={`inline-flex items-center gap-1.5 rounded-full px-3.5 py-1.5 text-sm font-medium ring-1 ring-inset ${
            testState.result.ok
              ? "bg-good-soft text-good ring-[rgba(52,211,153,0.3)]"
              : "bg-bad-soft text-bad ring-[rgba(251,113,133,0.3)]"
          }`}
        >
          {testState.result.ok
            ? `✓ Connected (${testState.result.provider}/${testState.result.model})`
            : `✗ ${testState.result.error ?? "Connection failed."}`}
        </p>
      ) : null}
    </form>
  );
}
