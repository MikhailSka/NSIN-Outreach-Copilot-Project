import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import { ToneRegenerate } from "./ToneRegenerate";

describe("ToneRegenerate", () => {
  it("renders the tone select pre-filled from the current tone", () => {
    render(
      <ToneRegenerate tone="formal" onRegenerate={vi.fn()} pending={false} error={null} />,
    );
    expect(screen.getByTestId("draft-tone")).toHaveTextContent("Formal");
  });

  it("offers the three FR-07 tones", () => {
    render(
      <ToneRegenerate
        tone="warm_professional"
        onRegenerate={vi.fn()}
        pending={false}
        error={null}
      />,
    );
    fireEvent.click(screen.getByTestId("draft-tone"));
    const labels = screen.getAllByRole("option").map((o) => o.textContent?.trim());
    expect(labels).toEqual(["Warm professional", "Formal", "Casual"]);
  });

  it("calls onRegenerate with the selected tone", async () => {
    const onRegenerate = vi.fn();
    const user = userEvent.setup();
    render(
      <ToneRegenerate
        tone="warm_professional"
        onRegenerate={onRegenerate}
        pending={false}
        error={null}
      />,
    );

    fireEvent.click(screen.getByTestId("draft-tone"));
    fireEvent.mouseDown(screen.getByRole("option", { name: "Casual" }));
    await user.click(screen.getByTestId("draft-regenerate-menu-run"));

    await waitFor(() => expect(onRegenerate).toHaveBeenCalledTimes(1));
    expect(onRegenerate).toHaveBeenCalledWith("casual", null);
  });

  it("shows a loading state and disables the button while pending", () => {
    render(
      <ToneRegenerate
        tone="warm_professional"
        onRegenerate={vi.fn()}
        pending={true}
        error={null}
      />,
    );
    const button = screen.getByTestId("draft-regenerate") as HTMLButtonElement;
    expect(button).toBeDisabled();
    expect(button).toHaveTextContent(/regenerat/i);
  });

  it("surfaces the no-profile error inline", () => {
    render(
      <ToneRegenerate
        tone="warm_professional"
        onRegenerate={vi.fn()}
        pending={false}
        error="No active profile to ground the draft."
      />,
    );
    expect(screen.getByTestId("draft-regenerate-error")).toHaveTextContent(
      "No active profile",
    );
  });
});
