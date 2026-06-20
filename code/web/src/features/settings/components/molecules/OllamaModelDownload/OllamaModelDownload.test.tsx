import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { searchOllamaCatalog } from "../../../api/settings.actions";

import { OllamaModelDownload } from "./OllamaModelDownload";

vi.mock("../../../api/settings.actions", () => ({
  searchOllamaCatalog: vi.fn(),
}));

const mockedSearch = vi.mocked(searchOllamaCatalog);

const fakeModels = [
  { name: "llama3.2", description: "Compact Llama 3.2.", sizes: ["1b", "3b"] },
  { name: "nomic-embed-text", description: "Text embedding model.", sizes: [] },
];

describe("OllamaModelDownload", () => {
  beforeEach(() => {
    mockedSearch.mockReset();
    mockedSearch.mockResolvedValue({ ok: true, models: fakeModels, error: null });
  });

  it("loads the full catalog on mount and renders the models", async () => {
    render(
      <OllamaModelDownload onPull={vi.fn()} pulling={false} result={null} />,
    );

    expect(await screen.findByText("llama3.2")).toBeInTheDocument();
    expect(screen.getByText("nomic-embed-text")).toBeInTheDocument();
    // Loaded the whole catalog (blank query) on mount.
    await waitFor(() => expect(mockedSearch).toHaveBeenCalledWith(""));
  });

  it("pulls a model:size tag when a size button is clicked", async () => {
    const onPull = vi.fn();
    const user = userEvent.setup();
    render(
      <OllamaModelDownload onPull={onPull} pulling={false} result={null} />,
    );

    const group = await screen.findByTestId("download-llama3.2");
    await user.click(within(group).getByRole("button", { name: "3b" }));

    expect(onPull).toHaveBeenCalledWith("llama3.2:3b");
  });

  it("pulls the bare name when the model has no sizes", async () => {
    const onPull = vi.fn();
    const user = userEvent.setup();
    render(
      <OllamaModelDownload onPull={onPull} pulling={false} result={null} />,
    );

    const group = await screen.findByTestId("download-nomic-embed-text");
    await user.click(within(group).getByRole("button", { name: /download/i }));

    expect(onPull).toHaveBeenCalledWith("nomic-embed-text");
  });

  it("pulls the typed tag verbatim from the free-text field", async () => {
    const onPull = vi.fn();
    const user = userEvent.setup();
    render(
      <OllamaModelDownload onPull={onPull} pulling={false} result={null} />,
    );

    await user.type(screen.getByTestId("ollama-download-input"), "qwen2.5:1.5b");
    await user.click(screen.getByTestId("ollama-download-submit"));

    expect(onPull).toHaveBeenCalledWith("qwen2.5:1.5b");
  });

  it("filters via the search action as the user types", async () => {
    const user = userEvent.setup();
    render(
      <OllamaModelDownload onPull={vi.fn()} pulling={false} result={null} />,
    );

    await screen.findByText("llama3.2");

    mockedSearch.mockResolvedValue({
      ok: true,
      models: [fakeModels[0]],
      error: null,
    });
    await user.type(screen.getByTestId("ollama-download-input"), "llama");

    await waitFor(() => expect(mockedSearch).toHaveBeenCalledWith("llama"));
  });

  it("renders a successful pull result", async () => {
    render(
      <OllamaModelDownload
        onPull={vi.fn()}
        pulling={false}
        result={{ ok: true, model: "qwen2.5:1.5b", error: null }}
      />,
    );

    expect(await screen.findByTestId("ollama-download-result")).toHaveTextContent(
      /Downloaded qwen2.5:1.5b/i,
    );
  });
});
