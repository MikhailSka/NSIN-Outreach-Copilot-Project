import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";

import { Collapsible } from "./Collapsible";

describe("Collapsible", () => {
  it("is collapsed by default and hides its body", () => {
    render(
      <Collapsible title="Section">
        <p>body content</p>
      </Collapsible>,
    );
    expect(screen.getByText("Section")).toBeInTheDocument();
    expect(screen.queryByText("body content")).not.toBeInTheDocument();
  });

  it("reveals and hides the body on toggle", async () => {
    const user = userEvent.setup();
    render(
      <Collapsible title="Section">
        <p>body content</p>
      </Collapsible>,
    );
    const toggle = screen.getByRole("button", { name: /section/i });

    await user.click(toggle);
    expect(screen.getByText("body content")).toBeInTheDocument();

    await user.click(toggle);
    expect(screen.queryByText("body content")).not.toBeInTheDocument();
  });

  it("can start expanded via defaultOpen", () => {
    render(
      <Collapsible title="Section" defaultOpen>
        <p>body content</p>
      </Collapsible>,
    );
    expect(screen.getByText("body content")).toBeInTheDocument();
  });
});
