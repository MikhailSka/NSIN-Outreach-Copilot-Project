import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

import {
  getActivePull,
  getPullProgress,
  listModels,
  pullOllamaModel,
  removeOllamaModel,
  saveSettings,
  searchOllamaCatalog,
  startOllama,
  testConnection,
} from "../../../api/settings.actions";
import { ACTION_IDS } from "../../../types/settings.types";
import type { Settings } from "../../../types/settings.types";

import { ProviderSettings } from "./ProviderSettings";

vi.mock("../../../api/settings.actions", () => ({
  saveSettings: vi.fn(),
  testConnection: vi.fn(),
  listModels: vi.fn(),
  pullOllamaModel: vi.fn(),
  getPullProgress: vi.fn(),
  getActivePull: vi.fn(),
  removeOllamaModel: vi.fn(),
  searchOllamaCatalog: vi.fn(),
  startOllama: vi.fn(),
}));

const mockedSave = vi.mocked(saveSettings);
const mockedTest = vi.mocked(testConnection);
const mockedList = vi.mocked(listModels);
const mockedPull = vi.mocked(pullOllamaModel);
const mockedProgress = vi.mocked(getPullProgress);
const mockedActivePull = vi.mocked(getActivePull);
const mockedRemove = vi.mocked(removeOllamaModel);
const mockedSearch = vi.mocked(searchOllamaCatalog);
const mockedStart = vi.mocked(startOllama);

const baseSettings: Settings = {
  llmProvider: "fake",
  llmModel: "claude-sonnet-4",
  ollamaBaseUrl: "http://localhost:11434",
  ollamaDevice: "gpu",
  geminiKeySet: false,
  actionConfig: {},
  gmailClientSet: false,
  gmailConnected: false,
  gmailBackfilled: false,
};

describe("ProviderSettings", () => {
  beforeEach(() => {
    mockedSave.mockReset();
    mockedSave.mockResolvedValue({ ok: true });
    mockedTest.mockReset();
    mockedTest.mockResolvedValue({
      ok: true,
      provider: "fake",
      model: "claude-sonnet-4",
      error: null,
    });
    // Default: catalog reachable but empty → the picker shows a free-text input.
    mockedList.mockReset();
    mockedList.mockResolvedValue({
      ok: true,
      provider: "ollama",
      models: [],
      error: null,
    });
    mockedPull.mockReset();
    // The pull now just STARTS in the background (ok=true == started).
    mockedPull.mockResolvedValue({ ok: true, model: "qwen2.5:1.5b", error: null });
    // First progress poll already reports the pull finished successfully, so the
    // flow completes in one tick (model selected + list refreshed) for the tests.
    mockedProgress.mockReset();
    mockedProgress.mockResolvedValue({
      model: "qwen2.5:1.5b",
      status: "success",
      completed: 100,
      total: 100,
      done: true,
      ok: true,
      error: null,
    });
    // Default: no background pull is in flight, so the mount-time resume check is a
    // no-op and the existing tests render exactly as before.
    mockedActivePull.mockReset();
    mockedActivePull.mockResolvedValue({
      active: false,
      model: "",
      status: "",
      completed: 0,
      total: 0,
    });
    mockedRemove.mockReset();
    mockedRemove.mockResolvedValue({ ok: true, model: "qwen2.5:1.5b", error: null });
    // Default: the curated catalog is reachable but empty so the browse panel
    // shows its empty-state without affecting the existing assertions.
    mockedSearch.mockReset();
    mockedSearch.mockResolvedValue({ ok: true, models: [], error: null });
    mockedStart.mockReset();
    mockedStart.mockResolvedValue({
      ok: true,
      baseUrl: "http://ollama:11434",
      error: null,
    });
  });

  it("shows the active provider, and defaults the model per provider", async () => {
    render(<ProviderSettings settings={baseSettings} />);
    expect(screen.getByTestId("provider-choice")).toBeInTheDocument();
    expect(screen.getByTestId("active-provider")).toHaveTextContent(
      "fake / claude-sonnet-4",
    );
    // Saved provider "fake" maps the chooser to Ollama, so the editable model
    // defaults to Ollama's default (not the leftover "claude-sonnet-4" — the bug).
    const model = await screen.findByTestId("model-input");
    expect(model).toHaveValue("qwen2.5");
  });

  it("shows the Ollama base URL field when Ollama is chosen", async () => {
    const user = userEvent.setup();
    render(<ProviderSettings settings={baseSettings} />);

    await user.click(screen.getByRole("radio", { name: /local ollama/i }));

    expect(screen.getByTestId("ollama-url")).toBeInTheDocument();
    expect(screen.queryByTestId("gemini-key")).not.toBeInTheDocument();
  });

  it("shows the Gemini key field when Gemini is chosen", async () => {
    const user = userEvent.setup();
    render(<ProviderSettings settings={baseSettings} />);

    await user.click(screen.getByRole("radio", { name: /gemini/i }));

    expect(screen.getByTestId("gemini-key")).toBeInTheDocument();
    expect(screen.queryByTestId("ollama-url")).not.toBeInTheDocument();
  });

  it("defaults the model when switching providers", async () => {
    const user = userEvent.setup();
    render(<ProviderSettings settings={baseSettings} />);

    await user.click(screen.getByRole("radio", { name: /gemini/i }));

    const model = await screen.findByTestId("model-input");
    expect(model).toHaveValue("gemini-1.5-flash");
  });

  it("populates the model dropdown from the provider", async () => {
    mockedList.mockResolvedValue({
      ok: true,
      provider: "ollama",
      models: ["qwen2.5:1.5b", "llama3.1:8b"],
      error: null,
    });
    render(<ProviderSettings settings={baseSettings} />);

    const select = await screen.findByTestId("model-select");
    // Snaps the selection to a real installed model (shown on the trigger).
    await waitFor(() => expect(select).toHaveTextContent("qwen2.5:1.5b"));
    // The dropdown lists the discovered models once opened.
    fireEvent.click(select);
    expect(
      screen.getByRole("option", { name: "qwen2.5:1.5b" }),
    ).toBeInTheDocument();
  });

  it("refreshes the model list on demand", async () => {
    mockedList.mockResolvedValue({
      ok: true,
      provider: "ollama",
      models: ["qwen2.5:1.5b"],
      error: null,
    });
    const user = userEvent.setup();
    render(<ProviderSettings settings={baseSettings} />);
    await screen.findByTestId("model-select");

    const before = mockedList.mock.calls.length;
    await user.click(screen.getByTestId("refresh-models"));

    await waitFor(() =>
      expect(mockedList.mock.calls.length).toBeGreaterThan(before),
    );
  });

  it("shows a hint and free-text fallback when the catalog cannot be read", async () => {
    mockedList.mockResolvedValue({
      ok: false,
      provider: "ollama",
      models: [],
      error: "Could not reach Ollama.",
    });
    render(<ProviderSettings settings={baseSettings} />);

    const err = await screen.findByTestId("models-error");
    expect(err).toHaveTextContent("Could not reach Ollama.");
    expect(screen.getByTestId("model-input")).toBeInTheDocument();
  });

  it("offers a Start Ollama button when unreachable and boots the engine", async () => {
    mockedList.mockResolvedValue({
      ok: false,
      provider: "ollama",
      models: [],
      error: "All connection attempts failed",
    });
    const user = userEvent.setup();
    render(<ProviderSettings settings={baseSettings} />);

    const startBtn = await screen.findByTestId("start-ollama");
    await user.click(startBtn);

    await waitFor(() => expect(mockedStart).toHaveBeenCalledTimes(1));
    // Persists the in-network base URL returned by the start.
    await waitFor(() =>
      expect(mockedSave).toHaveBeenCalledWith(
        expect.objectContaining({ ollamaBaseUrl: "http://ollama:11434" }),
      ),
    );
  });

  it("saves the chosen provider and model", async () => {
    const user = userEvent.setup();
    render(<ProviderSettings settings={baseSettings} />);

    await user.click(screen.getByRole("radio", { name: /local ollama/i }));
    const model = await screen.findByTestId("model-input");
    await user.clear(model);
    await user.type(model, "qwen2.5");
    await user.click(screen.getByTestId("save-settings"));

    await waitFor(() => expect(mockedSave).toHaveBeenCalledTimes(1));
    const input = mockedSave.mock.calls[0][0];
    expect(input.llmProvider).toBe("ollama");
    expect(input.llmModel).toBe("qwen2.5");
  });

  it("downloads an Ollama model and reports the result", async () => {
    const user = userEvent.setup();
    render(<ProviderSettings settings={baseSettings} />);

    const pullInput = await screen.findByTestId("ollama-download-input");
    await user.type(pullInput, "qwen2.5:1.5b");
    await user.click(screen.getByTestId("ollama-download-submit"));

    await waitFor(() =>
      expect(mockedPull).toHaveBeenCalledWith("qwen2.5:1.5b"),
    );
    expect(await screen.findByTestId("ollama-download-result")).toHaveTextContent(
      /Downloaded/i,
    );
  });

  it("removes an installed Ollama model next to the download control", async () => {
    // A reachable catalog with an installed tag so the remove control shows.
    mockedList.mockResolvedValue({
      ok: true,
      provider: "ollama",
      models: ["qwen2.5:1.5b"],
      error: null,
    });
    const user = userEvent.setup();
    render(<ProviderSettings settings={baseSettings} />);

    // The remove control sits right after the download (pull) control.
    expect(await screen.findByTestId("ollama-model-remove")).toBeInTheDocument();

    await user.click(screen.getByTestId("ollama-remove"));
    await user.click(
      await screen.findByTestId("ollama-remove-confirm-dialog-confirm"),
    );

    await waitFor(() => expect(mockedRemove).toHaveBeenCalledWith("qwen2.5:1.5b"));
  });

  it("sends a new Gemini key only when one is entered", async () => {
    const user = userEvent.setup();
    render(<ProviderSettings settings={baseSettings} />);

    await user.click(screen.getByRole("radio", { name: /gemini/i }));
    await user.type(screen.getByTestId("gemini-key"), "g-test-123");
    await user.click(screen.getByTestId("save-settings"));

    await waitFor(() => expect(mockedSave).toHaveBeenCalledTimes(1));
    expect(mockedSave.mock.calls[0][0].geminiApiKey).toBe("g-test-123");
  });

  it("does not send a key when the field is left blank", async () => {
    const user = userEvent.setup();
    render(
      <ProviderSettings
        settings={{ ...baseSettings, llmProvider: "gemini", geminiKeySet: true }}
      />,
    );

    // Field left blank — saving must not include the key.
    await user.click(screen.getByTestId("save-settings"));

    await waitFor(() => expect(mockedSave).toHaveBeenCalledTimes(1));
    expect(mockedSave.mock.calls[0][0].geminiApiKey ?? "").toBe("");
  });

  it("shows a 'key is set' marker when a key is already stored", async () => {
    render(
      <ProviderSettings
        settings={{ ...baseSettings, llmProvider: "gemini", geminiKeySet: true }}
      />,
    );
    expect(await screen.findByTestId("gemini-key-set")).toBeInTheDocument();
  });

  it("runs a connection test and shows a success verdict", async () => {
    mockedTest.mockResolvedValue({
      ok: true,
      provider: "ollama",
      model: "qwen2.5",
      error: null,
    });
    const user = userEvent.setup();
    render(<ProviderSettings settings={baseSettings} />);

    await user.click(screen.getByTestId("test-connection"));

    const result = await screen.findByTestId("test-result");
    expect(result).toHaveTextContent(/connected/i);
    expect(result).toHaveTextContent("ollama");
    expect(result).toHaveTextContent("qwen2.5");
  });

  it("renders the error when a connection test fails", async () => {
    mockedTest.mockResolvedValue({
      ok: false,
      provider: "ollama",
      model: "qwen2.5",
      error: "connection refused",
    });
    const user = userEvent.setup();
    render(<ProviderSettings settings={baseSettings} />);

    await user.click(screen.getByTestId("test-connection"));

    const result = await screen.findByTestId("test-result");
    expect(result).toHaveTextContent("connection refused");
  });

  it("shows the GPU/CPU device toggle for Ollama and saves the chosen device", async () => {
    const user = userEvent.setup();
    render(<ProviderSettings settings={baseSettings} />);

    // Default chooser = Ollama → the device toggle is visible, defaulting to GPU.
    const deviceGroup = await screen.findByTestId("ollama-device");
    expect(deviceGroup).toBeInTheDocument();

    // Switch to CPU and save.
    await user.click(screen.getByTestId("ollama-device-cpu"));
    await user.click(screen.getByTestId("save-settings"));

    await waitFor(() => expect(mockedSave).toHaveBeenCalledTimes(1));
    expect(mockedSave.mock.calls[0][0].ollamaDevice).toBe("cpu");
  });

  it("restarts the engine after the device changes on save", async () => {
    const user = userEvent.setup();
    render(<ProviderSettings settings={baseSettings} />);

    // Saved device is GPU; switching to CPU then saving must apply it via a restart.
    await user.click(await screen.findByTestId("ollama-device-cpu"));
    await user.click(screen.getByTestId("save-settings"));

    await waitFor(() => expect(mockedSave).toHaveBeenCalledTimes(1));
    // The engine is (re)started so it recreates the container on the new device.
    await waitFor(() => expect(mockedStart).toHaveBeenCalledTimes(1));
  });

  it("does not restart the engine when the device is unchanged on save", async () => {
    const user = userEvent.setup();
    render(<ProviderSettings settings={baseSettings} />);

    // Leave the device at the saved GPU and just save — no restart should fire.
    await screen.findByTestId("ollama-device");
    await user.click(screen.getByTestId("save-settings"));

    await waitFor(() => expect(mockedSave).toHaveBeenCalledTimes(1));
    expect(mockedSave.mock.calls[0][0].ollamaDevice).toBe("gpu");
    expect(mockedStart).not.toHaveBeenCalled();
  });

  it("applies the chosen provider + model to all per-action settings", async () => {
    const user = userEvent.setup();
    render(<ProviderSettings settings={baseSettings} />);

    // Default chooser = Ollama, default model = qwen2.5.
    await user.click(screen.getByTestId("apply-to-all-actions"));

    await waitFor(() => expect(mockedSave).toHaveBeenCalledTimes(1));
    const input = mockedSave.mock.calls[0][0];
    expect(input.llmProvider).toBe("ollama");
    expect(input.llmModel).toBe("qwen2.5");
    // Every canonical action pinned to the same provider + model.
    expect(Object.keys(input.actionConfig ?? {})).toHaveLength(ACTION_IDS.length);
    for (const id of ACTION_IDS) {
      expect(input.actionConfig?.[id]).toEqual({
        provider: "ollama",
        model: "qwen2.5",
      });
    }
    expect(await screen.findByTestId("apply-to-all-done")).toBeInTheDocument();
  });

  it("resumes an in-flight background pull on mount", async () => {
    // A background pull is already running server-side (e.g. the user navigated away
    // and back). The mount-time resume check should re-attach without any interaction.
    mockedActivePull.mockResolvedValue({
      active: true,
      model: "llama3.2:3b",
      status: "pulling",
      completed: 50,
      total: 100,
    });
    // Keep the resumed pull in flight so the re-armed poll doesn't immediately tear
    // the panel down (the default progress mock reports done=true).
    mockedProgress.mockResolvedValue({
      model: "llama3.2:3b",
      status: "pulling",
      completed: 50,
      total: 100,
      done: false,
      ok: false,
      error: null,
    });
    render(<ProviderSettings settings={baseSettings} />);

    // The progress panel reappears for the resumed model — no user interaction.
    const panel = await screen.findByTestId("ollama-pull-progress");
    expect(panel).toHaveTextContent("llama3.2:3b");
  });
});
