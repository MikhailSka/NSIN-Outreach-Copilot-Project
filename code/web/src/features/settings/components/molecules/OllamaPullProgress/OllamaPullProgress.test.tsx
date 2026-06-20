import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { OllamaPullProgress } from "./OllamaPullProgress";

describe("OllamaPullProgress", () => {
  it("names the model and renders a determinate bar when total > 0", () => {
    render(
      <OllamaPullProgress
        model="qwen2.5:1.5b"
        progress={{ status: "downloading", completed: 512, total: 1024 }}
      />,
    );
    const panel = screen.getByTestId("ollama-pull-progress");
    expect(panel).toHaveTextContent("qwen2.5:1.5b");
    expect(panel).toHaveTextContent("downloading");
    // 512/1024 → 50%.
    expect(panel).toHaveTextContent("50%");
    const bar = screen.getByRole("progressbar");
    expect(bar).toHaveAttribute("aria-valuenow", "50");
  });

  it("formats byte counts as human-readable sizes", () => {
    render(
      <OllamaPullProgress
        model="llama3.1:8b"
        progress={{ status: "downloading", completed: 1024, total: 1048576 }}
      />,
    );
    const panel = screen.getByTestId("ollama-pull-progress");
    expect(panel).toHaveTextContent("1.0 KB");
    expect(panel).toHaveTextContent("1.0 MB");
  });

  it("renders an indeterminate bar when progress is null", () => {
    render(<OllamaPullProgress model="qwen2.5" progress={null} />);
    const bar = screen.getByRole("progressbar");
    expect(bar).not.toHaveAttribute("aria-valuenow");
    // No percentage line without a sized layer.
    expect(screen.getByTestId("ollama-pull-progress")).not.toHaveTextContent("%");
  });

  it("renders an indeterminate bar when total is 0", () => {
    render(
      <OllamaPullProgress
        model="qwen2.5"
        progress={{ status: "pulling manifest", completed: 0, total: 0 }}
      />,
    );
    const bar = screen.getByRole("progressbar");
    expect(bar).not.toHaveAttribute("aria-valuenow");
    expect(screen.getByTestId("ollama-pull-progress")).toHaveTextContent(
      "pulling manifest",
    );
  });
});
