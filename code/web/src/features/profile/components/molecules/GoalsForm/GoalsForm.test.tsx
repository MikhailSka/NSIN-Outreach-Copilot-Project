import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { saveGoals } from "../../../api/profile.actions";
import type { Goals } from "../../../types/profile.types";

import { GoalsForm } from "./GoalsForm";

vi.mock("../../../api/profile.actions", () => ({
  saveGoals: vi.fn(),
}));

const mockedSaveGoals = vi.mocked(saveGoals);

const emptyGoals: Goals = {
  id: "g1",
  targetRoles: [],
  avoidRoles: [],
  priorities: [],
  dealBreakers: [],
  allowStrategicExceptions: false,
  notes: null,
  updatedAt: "2026-01-01T00:00:00Z",
};

describe("GoalsForm", () => {
  beforeEach(() => {
    mockedSaveGoals.mockReset();
    mockedSaveGoals.mockResolvedValue({ ok: true });
  });

  it("renders all goal fields", () => {
    render(<GoalsForm goals={emptyGoals} />);

    expect(screen.getByTestId("goals-target-roles")).toBeInTheDocument();
    expect(screen.getByTestId("goals-avoid-roles")).toBeInTheDocument();
    expect(screen.getByTestId("goals-priorities")).toBeInTheDocument();
    expect(screen.getByTestId("goals-deal-breakers")).toBeInTheDocument();
    expect(screen.getByTestId("goals-allow-exceptions")).toBeInTheDocument();
    expect(screen.getByTestId("goals-notes")).toBeInTheDocument();
  });

  it("marks Target roles as Required and the other fields as Optional", () => {
    render(<GoalsForm goals={emptyGoals} />);

    expect(screen.getByTestId("goals-target-roles-requirement")).toHaveTextContent(/required/i);
    expect(screen.getByTestId("goals-avoid-roles-requirement")).toHaveTextContent(/optional/i);
    expect(screen.getByTestId("goals-priorities-requirement")).toHaveTextContent(/optional/i);
    expect(screen.getByTestId("goals-deal-breakers-requirement")).toHaveTextContent(/optional/i);
    expect(screen.getByTestId("goals-notes-requirement")).toHaveTextContent(/optional/i);
  });

  it("pre-fills fields from existing goals", () => {
    render(
      <GoalsForm
        goals={{
          ...emptyGoals,
          targetRoles: ["Solution Architect", "Cloud Architect"],
          allowStrategicExceptions: true,
          notes: "open to relocation",
        }}
      />,
    );

    const target = screen.getByTestId("goals-target-roles") as HTMLTextAreaElement;
    expect(target.value).toContain("Solution Architect");
    expect(target.value).toContain("Cloud Architect");
    expect(screen.getByTestId("goals-allow-exceptions")).toBeChecked();
    expect((screen.getByTestId("goals-notes") as HTMLTextAreaElement).value).toBe(
      "open to relocation",
    );
  });

  it("calls saveGoals with parsed arrays (comma- and newline-separated) on submit", async () => {
    const user = userEvent.setup();
    render(<GoalsForm goals={emptyGoals} />);

    await user.type(
      screen.getByTestId("goals-target-roles"),
      "Solution Architect, Cloud Architect",
    );
    // newline-separated entries
    await user.type(
      screen.getByTestId("goals-priorities"),
      "remote{enter}growth",
    );
    await user.click(screen.getByTestId("goals-allow-exceptions"));
    await user.click(screen.getByTestId("goals-submit"));

    await waitFor(() => expect(mockedSaveGoals).toHaveBeenCalledTimes(1));
    const arg = mockedSaveGoals.mock.calls[0][0];
    expect(arg.targetRoles).toEqual(["Solution Architect", "Cloud Architect"]);
    expect(arg.priorities).toEqual(["remote", "growth"]);
    expect(arg.allowStrategicExceptions).toBe(true);
  });

  it("drops blank entries and trims whitespace when parsing lists", async () => {
    const user = userEvent.setup();
    render(<GoalsForm goals={emptyGoals} />);

    await user.type(
      screen.getByTestId("goals-avoid-roles"),
      "  Sales  ,, , Recruiter ",
    );
    await user.click(screen.getByTestId("goals-submit"));

    await waitFor(() => expect(mockedSaveGoals).toHaveBeenCalledTimes(1));
    expect(mockedSaveGoals.mock.calls[0][0].avoidRoles).toEqual([
      "Sales",
      "Recruiter",
    ]);
  });

  it("shows a success message after a successful save", async () => {
    const user = userEvent.setup();
    render(<GoalsForm goals={emptyGoals} />);

    await user.click(screen.getByTestId("goals-submit"));

    expect(await screen.findByTestId("goals-success")).toBeInTheDocument();
  });

  it("shows an error message when the action fails", async () => {
    mockedSaveGoals.mockResolvedValue({ ok: false, error: "boom" });
    const user = userEvent.setup();
    render(<GoalsForm goals={emptyGoals} />);

    await user.click(screen.getByTestId("goals-submit"));

    expect(await screen.findByTestId("goals-error")).toHaveTextContent("boom");
  });
});
