import { fireEvent, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import type { ActionOverrideView } from "../../../types/settings.types";

import { ActionOverrideEditor } from "./ActionOverrideEditor";
import type { ActionDraft } from "./ActionOverrideEditor.types";

const emptyDraft: ActionDraft = {
  model: "",
  customModel: false,
  prompt: "",
  promptDirty: false,
};

interface RenderOpts {
  persisted?: ActionOverrideView;
  draft?: Partial<ActionDraft>;
  models?: string[];
  onChange?: (patch: Partial<ActionDraft>) => void;
}

function renderEditor({ persisted, draft, models = [], onChange = vi.fn() }: RenderOpts = {}) {
  render(
    <ActionOverrideEditor
      actionId="draft"
      label="Reply draft"
      description="Writes the tailored reply draft."
      defaultModel="claude-sonnet-4"
      persisted={persisted}
      draft={{ ...emptyDraft, ...draft }}
      onChange={onChange}
      models={models}
      modelsState="idle"
      modelsError={null}
      onRefreshModels={vi.fn()}
    />,
  );
  return onChange;
}

describe("ActionOverrideEditor", () => {
  it("shows the 'using default' badge and the inherit option when nothing is overridden", () => {
    renderEditor();
    expect(screen.getByTestId("action-inherits-badge-draft")).toBeInTheDocument();
    expect(
      screen.queryByTestId("action-override-badge-draft"),
    ).not.toBeInTheDocument();
    // The model select defaults to the inherit sentinel, labelled with the default.
    const select = screen.getByTestId("action-model-select-draft");
    expect(select).toHaveTextContent(/use global default/i);
    expect(screen.getByTestId("action-prompt-status-draft")).toHaveTextContent(
      /built-in default/i,
    );
  });

  it("shows the 'overrides default' badge and prompt-set status when persisted", () => {
    renderEditor({
      persisted: { provider: null, model: "qwen2.5", promptSet: true },
      draft: { model: "qwen2.5" },
      models: ["qwen2.5"],
    });
    expect(screen.getByTestId("action-override-badge-draft")).toBeInTheDocument();
    expect(screen.getByTestId("action-prompt-status-draft")).toHaveTextContent(
      /custom prompt set/i,
    );
    // The pinned model is selected in the dropdown.
    expect(screen.getByTestId("action-model-select-draft")).toHaveTextContent("qwen2.5");
  });

  it("emits a cleared model when '(use global default)' is chosen", async () => {
    const onChange = renderEditor({ draft: { model: "qwen2.5" }, models: ["qwen2.5"] });
    fireEvent.click(screen.getByTestId("action-model-select-draft"));
    fireEvent.mouseDown(
      screen.getByRole("option", { name: /use global default/i }),
    );
    expect(onChange).toHaveBeenCalledWith({ model: "", customModel: false });
  });

  it("emits the chosen model when a discovered option is selected", async () => {
    const onChange = renderEditor({ models: ["qwen2.5", "llama3.1"] });
    fireEvent.click(screen.getByTestId("action-model-select-draft"));
    fireEvent.mouseDown(screen.getByRole("option", { name: "llama3.1" }));
    expect(onChange).toHaveBeenCalledWith({ model: "llama3.1", customModel: false });
  });

  it("reveals a free-text input for a custom model and emits typed value", async () => {
    const user = userEvent.setup();
    // A pinned model not in the discovered list ⇒ the custom input shows.
    const onChange = renderEditor({ draft: { model: "mistral:7b" }, models: ["qwen2.5"] });
    const input = screen.getByTestId("action-model-input-draft");
    expect(input).toHaveValue("mistral:7b");
    await user.type(input, "x");
    expect(onChange).toHaveBeenCalledWith({ model: "mistral:7bx" });
  });

  it("marks the prompt dirty when edited", async () => {
    const user = userEvent.setup();
    const onChange = renderEditor();
    await user.type(screen.getByTestId("action-prompt-input-draft"), "Y");
    expect(onChange).toHaveBeenCalledWith({ prompt: "Y", promptDirty: true });
  });

  it("clears the prompt override via the clear button", async () => {
    const user = userEvent.setup();
    const onChange = renderEditor({
      persisted: { provider: null, model: null, promptSet: true },
    });
    await user.click(screen.getByTestId("action-prompt-clear-draft"));
    expect(onChange).toHaveBeenCalledWith({ prompt: "", promptDirty: true });
  });
});
