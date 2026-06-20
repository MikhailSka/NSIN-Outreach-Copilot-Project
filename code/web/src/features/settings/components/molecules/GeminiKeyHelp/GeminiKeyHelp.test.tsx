import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";

import { GeminiKeyHelp } from "./GeminiKeyHelp";

describe("GeminiKeyHelp", () => {
  it("hides the help panel until the toggle is clicked", () => {
    render(<GeminiKeyHelp />);
    expect(screen.getByTestId("gemini-key-help-toggle")).toBeInTheDocument();
    expect(screen.queryByTestId("gemini-key-help-panel")).not.toBeInTheDocument();
  });

  it("reveals the steps and the AI Studio link when toggled open", async () => {
    const user = userEvent.setup();
    render(<GeminiKeyHelp />);

    await user.click(screen.getByTestId("gemini-key-help-toggle"));

    const panel = await screen.findByTestId("gemini-key-help-panel");
    expect(panel).toHaveTextContent(/Google AI Studio/i);
    expect(panel).toHaveTextContent(/Create API key/i);

    const link = screen.getByRole("link", { name: /Open Google AI Studio/i });
    expect(link).toHaveAttribute("href", "https://aistudio.google.com/app/apikey");
    expect(link).toHaveAttribute("target", "_blank");
    expect(link).toHaveAttribute("rel", "noopener noreferrer");
  });

  it("toggles the panel closed again on a second click", async () => {
    const user = userEvent.setup();
    render(<GeminiKeyHelp />);

    await user.click(screen.getByTestId("gemini-key-help-toggle"));
    expect(await screen.findByTestId("gemini-key-help-panel")).toBeInTheDocument();

    await user.click(screen.getByTestId("gemini-key-help-toggle"));
    expect(screen.queryByTestId("gemini-key-help-panel")).not.toBeInTheDocument();
  });
});
