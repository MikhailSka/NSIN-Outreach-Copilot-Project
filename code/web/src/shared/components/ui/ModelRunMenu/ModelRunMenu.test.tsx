import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { listAvailableModels } from "@/shared/api/models.actions";

import { ModelRunMenu } from "./ModelRunMenu";

vi.mock("@/shared/api/models.actions", () => ({ listAvailableModels: vi.fn() }));
const mockedList = vi.mocked(listAvailableModels);

describe("ModelRunMenu", () => {
  beforeEach(() => {
    mockedList.mockReset();
    mockedList.mockResolvedValue([
      { provider: "ollama", ok: true, models: ["qwen2.5:7b", "llama3.1:8b"], error: null },
      { provider: "gemini", ok: false, models: [], error: "No Gemini API key set." },
    ]);
  });

  it("runs with the default (null) override when the main button is clicked", async () => {
    const onRun = vi.fn();
    const user = userEvent.setup();
    render(<ModelRunMenu label="Re-analyze" data-testid="m" onRun={onRun} />);

    await user.click(screen.getByTestId("m-run"));
    expect(onRun).toHaveBeenCalledWith(null);
  });

  it("opens the menu and lists the connected provider's models", async () => {
    const user = userEvent.setup();
    render(<ModelRunMenu label="Re-analyze" data-testid="m" onRun={vi.fn()} />);

    await user.click(screen.getByTestId("m-trigger"));
    expect(await screen.findByTestId("model-menu")).toBeInTheDocument();
    await waitFor(() =>
      expect(screen.getAllByTestId("model-menu-option")).toHaveLength(2),
    );
    expect(screen.getByText("qwen2.5:7b")).toBeInTheDocument();
  });

  it("runs with the chosen { provider, model } override", async () => {
    const onRun = vi.fn();
    const user = userEvent.setup();
    render(<ModelRunMenu label="Re-analyze" data-testid="m" onRun={onRun} />);

    await user.click(screen.getByTestId("m-trigger"));
    fireEvent.click(await screen.findByText("qwen2.5:7b"));
    expect(onRun).toHaveBeenCalledWith({ provider: "ollama", model: "qwen2.5:7b" });
  });

  it("the Default item runs with a null override", async () => {
    const onRun = vi.fn();
    const user = userEvent.setup();
    render(<ModelRunMenu label="Re-analyze" data-testid="m" onRun={onRun} />);

    await user.click(screen.getByTestId("m-trigger"));
    fireEvent.click(await screen.findByTestId("model-menu-default"));
    expect(onRun).toHaveBeenCalledWith(null);
  });

  it("filters the models by the search query", async () => {
    const user = userEvent.setup();
    render(<ModelRunMenu label="Re-analyze" data-testid="m" onRun={vi.fn()} />);

    await user.click(screen.getByTestId("m-trigger"));
    await screen.findByText("qwen2.5:7b");
    fireEvent.change(screen.getByTestId("model-menu-search"), {
      target: { value: "llama" },
    });

    await waitFor(() =>
      expect(screen.queryByText("qwen2.5:7b")).not.toBeInTheDocument(),
    );
    expect(screen.getByText("llama3.1:8b")).toBeInTheDocument();
  });
});
