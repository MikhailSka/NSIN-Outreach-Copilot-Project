import { fireEvent, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import { OllamaModelRemove } from "./OllamaModelRemove";

describe("OllamaModelRemove", () => {
  it("renders nothing when no models are installed", () => {
    const { container } = render(
      <OllamaModelRemove models={[]} onRemove={vi.fn()} removing={false} />,
    );
    expect(container).toBeEmptyDOMElement();
  });

  it("lists installed models in the dropdown", () => {
    render(
      <OllamaModelRemove
        models={["qwen2.5:1.5b", "llama3.1:8b"]}
        onRemove={vi.fn()}
        removing={false}
      />,
    );
    expect(screen.getByTestId("ollama-model-remove")).toBeInTheDocument();
    fireEvent.click(screen.getByTestId("ollama-remove-select"));
    expect(
      screen.getByRole("option", { name: "qwen2.5:1.5b" }),
    ).toBeInTheDocument();
    expect(screen.getByRole("option", { name: "llama3.1:8b" })).toBeInTheDocument();
  });

  it("opens a confirm dialog naming the tag and removes on confirm", async () => {
    const onRemove = vi.fn();
    const user = userEvent.setup();
    render(
      <OllamaModelRemove
        models={["qwen2.5:1.5b"]}
        onRemove={onRemove}
        removing={false}
      />,
    );

    // No confirm dialog until the Remove button is pressed.
    expect(
      screen.queryByTestId("ollama-remove-confirm-dialog-dialog"),
    ).not.toBeInTheDocument();

    await user.click(screen.getByTestId("ollama-remove"));

    const dialog = await screen.findByTestId("ollama-remove-confirm-dialog-dialog");
    expect(dialog).toHaveTextContent("qwen2.5:1.5b");

    await user.click(screen.getByTestId("ollama-remove-confirm-dialog-confirm"));
    expect(onRemove).toHaveBeenCalledWith("qwen2.5:1.5b");
  });

  it("does not remove when the dialog is cancelled", async () => {
    const onRemove = vi.fn();
    const user = userEvent.setup();
    render(
      <OllamaModelRemove
        models={["qwen2.5:1.5b"]}
        onRemove={onRemove}
        removing={false}
      />,
    );

    await user.click(screen.getByTestId("ollama-remove"));
    await screen.findByTestId("ollama-remove-confirm-dialog-dialog");
    await user.click(screen.getByTestId("ollama-remove-confirm-dialog-cancel"));

    expect(onRemove).not.toHaveBeenCalled();
    expect(
      screen.queryByTestId("ollama-remove-confirm-dialog-dialog"),
    ).not.toBeInTheDocument();
  });

  it("shows a success result", () => {
    render(
      <OllamaModelRemove
        models={["qwen2.5:1.5b"]}
        onRemove={vi.fn()}
        removing={false}
        result={{ ok: true, model: "qwen2.5:1.5b", error: null }}
      />,
    );
    expect(screen.getByTestId("ollama-remove-result")).toHaveTextContent(
      /Removed qwen2.5:1.5b/i,
    );
  });

  it("shows a failure result", () => {
    render(
      <OllamaModelRemove
        models={["qwen2.5:1.5b"]}
        onRemove={vi.fn()}
        removing={false}
        result={{ ok: false, model: "qwen2.5:1.5b", error: "unknown tag" }}
      />,
    );
    expect(screen.getByTestId("ollama-remove-result")).toHaveTextContent("unknown tag");
  });
});
