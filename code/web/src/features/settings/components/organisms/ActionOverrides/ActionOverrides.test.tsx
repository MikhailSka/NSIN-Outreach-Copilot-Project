import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { listModels, saveSettings } from "../../../api/settings.actions";
import type { Settings } from "../../../types/settings.types";

import { ActionOverrides } from "./ActionOverrides";

vi.mock("../../../api/settings.actions", () => ({
  saveSettings: vi.fn(),
  listModels: vi.fn(),
}));

const mockedSave = vi.mocked(saveSettings);
const mockedList = vi.mocked(listModels);

const base: Settings = {
  llmProvider: "ollama",
  llmModel: "qwen2.5",
  ollamaBaseUrl: "http://localhost:11434",
  ollamaDevice: "gpu",
  geminiKeySet: false,
  actionConfig: {},
  gmailClientSet: false,
  gmailConnected: false,
  gmailBackfilled: false,
};

describe("ActionOverrides", () => {
  beforeEach(() => {
    mockedSave.mockReset();
    mockedSave.mockResolvedValue({ ok: true });
    mockedList.mockReset();
    mockedList.mockResolvedValue({
      ok: true,
      provider: "ollama",
      models: ["qwen2.5", "llama3.1:8b"],
      error: null,
    });
  });

  it("renders an editor for each of the five canonical actions", async () => {
    render(<ActionOverrides settings={base} />);
    for (const id of ["filter", "extract", "research", "draft", "ai_edit"]) {
      expect(screen.getByTestId(`action-override-${id}`)).toBeInTheDocument();
    }
    // Discovers models once for the global provider on mount.
    await waitFor(() => expect(mockedList).toHaveBeenCalledWith("ollama"));
  });

  it("sends a sparse payload with only the changed action when a model is pinned", async () => {
    const user = userEvent.setup();
    render(<ActionOverrides settings={base} />);
    await screen.findByTestId("action-model-select-draft");

    fireEvent.click(screen.getByTestId("action-model-select-draft"));
    fireEvent.mouseDown(screen.getByRole("option", { name: "llama3.1:8b" }));
    // Unsaved-change indicator appears.
    expect(screen.getByTestId("action-overrides-pending")).toHaveTextContent(
      /1 unsaved change/i,
    );

    await user.click(screen.getByTestId("save-action-overrides"));

    await waitFor(() => expect(mockedSave).toHaveBeenCalledTimes(1));
    const payload = mockedSave.mock.calls[0][0];
    expect(payload.actionConfig).toEqual({ draft: { model: "llama3.1:8b" } });
  });

  it("sends model:'' to revert an action that previously pinned a model", async () => {
    const user = userEvent.setup();
    render(
      <ActionOverrides
        settings={{
          ...base,
          actionConfig: { draft: { provider: null, model: "llama3.1:8b", promptSet: false } },
        }}
      />,
    );
    await screen.findByTestId("action-model-select-draft");

    // Switch the draft action back to the global default.
    fireEvent.click(screen.getByTestId("action-model-select-draft"));
    fireEvent.mouseDown(screen.getByRole("option", { name: /use global default/i }));
    await user.click(screen.getByTestId("save-action-overrides"));

    await waitFor(() => expect(mockedSave).toHaveBeenCalledTimes(1));
    expect(mockedSave.mock.calls[0][0].actionConfig).toEqual({ draft: { model: "" } });
  });

  it("sends the prompt template when a prompt override is typed", async () => {
    const user = userEvent.setup();
    render(<ActionOverrides settings={base} />);
    await screen.findByTestId("action-prompt-input-extract");

    await user.type(
      screen.getByTestId("action-prompt-input-extract"),
      "Extract only the salary.",
    );
    await user.click(screen.getByTestId("save-action-overrides"));

    await waitFor(() => expect(mockedSave).toHaveBeenCalledTimes(1));
    expect(mockedSave.mock.calls[0][0].actionConfig).toEqual({
      extract: { prompt: "Extract only the salary." },
    });
  });

  it("sends prompt:'' to clear a previously-set prompt override", async () => {
    const user = userEvent.setup();
    render(
      <ActionOverrides
        settings={{
          ...base,
          actionConfig: { research: { provider: null, model: null, promptSet: true } },
        }}
      />,
    );
    await screen.findByTestId("action-prompt-clear-research");

    await user.click(screen.getByTestId("action-prompt-clear-research"));
    await user.click(screen.getByTestId("save-action-overrides"));

    await waitFor(() => expect(mockedSave).toHaveBeenCalledTimes(1));
    expect(mockedSave.mock.calls[0][0].actionConfig).toEqual({
      research: { prompt: "" },
    });
  });

  it("reports no changes and does not call save when nothing was edited", async () => {
    const user = userEvent.setup();
    render(<ActionOverrides settings={base} />);
    await screen.findByTestId("save-action-overrides");

    await user.click(screen.getByTestId("save-action-overrides"));

    expect(mockedSave).not.toHaveBeenCalled();
    expect(screen.getByTestId("action-overrides-nochange")).toBeInTheDocument();
  });

  it("shows a saved confirmation after a successful save", async () => {
    const user = userEvent.setup();
    render(<ActionOverrides settings={base} />);
    await screen.findByTestId("action-model-select-filter");

    fireEvent.click(screen.getByTestId("action-model-select-filter"));
    fireEvent.mouseDown(screen.getByRole("option", { name: "llama3.1:8b" }));
    await user.click(screen.getByTestId("save-action-overrides"));

    expect(await screen.findByTestId("action-overrides-saved")).toBeInTheDocument();
  });
});
