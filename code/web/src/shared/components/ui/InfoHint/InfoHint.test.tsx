import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { InfoHint } from "./InfoHint";

describe("InfoHint", () => {
  it("renders an accessible trigger and the tooltip content", () => {
    render(<InfoHint label="What this does">Detailed explanation here.</InfoHint>);
    expect(screen.getByRole("button", { name: "What this does" })).toBeInTheDocument();
    expect(screen.getByRole("tooltip")).toHaveTextContent("Detailed explanation here.");
  });
});
