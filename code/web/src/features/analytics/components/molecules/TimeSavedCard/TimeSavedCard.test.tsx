import { render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import type { TimeSaved } from "../../../types/analytics.types";

import { TimeSavedCard } from "./TimeSavedCard";

// Recharts renders nothing useful under jsdom, so stub it with simple divs that
// echo the data they receive. See the shared mock in __mocks__/recharts.tsx.
vi.mock("recharts");

// A populated per-action weighted figure (FR-13 / ADR-016):
//   draft: 3 × (15 − 3) = 36 min
//   research: 2 × (20 − 4) = 32 min
//   note_added: 5 × (2 − 1) = 5 min
// minutesSaved = 36 + 32 + 5 = 73; actionsCounted = 3 + 2 + 5 = 10.
const baseTimeSaved: TimeSaved = {
  minutesSaved: 73,
  actionsCounted: 10,
  breakdown: [
    { actionType: "draft", count: 3, manualMinutes: 15, assistedMinutes: 3, minutesSaved: 36 },
    { actionType: "research", count: 2, manualMinutes: 20, assistedMinutes: 4, minutesSaved: 32 },
    { actionType: "note_added", count: 5, manualMinutes: 2, assistedMinutes: 1, minutesSaved: 5 },
  ],
  baselines: [
    { actionType: "draft", manualMinutes: 15, assistedMinutes: 3 },
    { actionType: "research", manualMinutes: 20, assistedMinutes: 4 },
    { actionType: "note_added", manualMinutes: 2, assistedMinutes: 1 },
  ],
  byDay: [],
};

const emptyTimeSaved: TimeSaved = {
  minutesSaved: 0,
  actionsCounted: 0,
  breakdown: [],
  baselines: [],
  byDay: [],
};

describe("TimeSavedCard", () => {
  describe("headline", () => {
    it("shows the weighted minutes saved as an Xh Ym duration (73 → 1h 13m)", () => {
      render(<TimeSavedCard timeSaved={baseTimeSaved} />);

      expect(screen.getByTestId("time-saved-minutes")).toHaveTextContent("1h 13m");
    });

    it("also expresses the minutes saved in hours (≈ 1.2 h)", () => {
      render(<TimeSavedCard timeSaved={baseTimeSaved} />);

      expect(screen.getByTestId("time-saved-hours")).toHaveTextContent("≈ 1.2 h");
    });

    it("shows how many actions were counted (the work done)", () => {
      render(<TimeSavedCard timeSaved={baseTimeSaved} />);

      expect(screen.getByTestId("time-saved-actions-counted")).toHaveTextContent("10");
    });
  });

  describe("per-action breakdown", () => {
    it("renders exactly one row per returned action_type", () => {
      render(<TimeSavedCard timeSaved={baseTimeSaved} />);

      expect(screen.getByTestId("time-saved-row-draft")).toBeInTheDocument();
      expect(screen.getByTestId("time-saved-row-research")).toBeInTheDocument();
      expect(screen.getByTestId("time-saved-row-note_added")).toBeInTheDocument();
      // No row for an action that was not returned.
      expect(screen.queryByTestId("time-saved-row-filter")).not.toBeInTheDocument();
    });

    it("human-labels each action type (draft → Reply draft, note_added → Note added)", () => {
      render(<TimeSavedCard timeSaved={baseTimeSaved} />);

      expect(screen.getByTestId("time-saved-row-draft-label")).toHaveTextContent("Reply draft");
      expect(screen.getByTestId("time-saved-row-research-label")).toHaveTextContent(
        "Company research",
      );
      expect(screen.getByTestId("time-saved-row-note_added-label")).toHaveTextContent(
        "Note added",
      );
    });

    it("renders each row's count and weighted minutes saved", () => {
      render(<TimeSavedCard timeSaved={baseTimeSaved} />);

      expect(screen.getByTestId("time-saved-row-draft-count")).toHaveTextContent("3");
      expect(screen.getByTestId("time-saved-row-draft-minutes")).toHaveTextContent("36 min");

      expect(screen.getByTestId("time-saved-row-research-count")).toHaveTextContent("2");
      expect(screen.getByTestId("time-saved-row-research-minutes")).toHaveTextContent("32 min");

      expect(screen.getByTestId("time-saved-row-note_added-count")).toHaveTextContent("5");
      expect(screen.getByTestId("time-saved-row-note_added-minutes")).toHaveTextContent("5 min");
    });

    it("shows the per-action arithmetic (count × (manual − assisted))", () => {
      render(<TimeSavedCard timeSaved={baseTimeSaved} />);

      // draft: 3 × (15 − 3) = 3 × 12
      expect(screen.getByTestId("time-saved-row-draft-per-action")).toHaveTextContent("3 × 12 min");
    });

    it("feeds the bar chart one bar per contributing action (3)", () => {
      render(<TimeSavedCard timeSaved={baseTimeSaved} />);

      // The recharts mock echoes the series length via data-points.
      expect(screen.getByTestId("recharts-bar-chart")).toHaveAttribute("data-points", "3");
    });
  });

  describe("baseline map (transparency)", () => {
    it("renders the active baseline map with one row per action", () => {
      render(<TimeSavedCard timeSaved={baseTimeSaved} />);

      const map = screen.getByTestId("time-saved-baseline");
      expect(map).toHaveTextContent(/how this is calculated/i);
      expect(screen.getByTestId("time-saved-baseline-draft")).toBeInTheDocument();
      expect(screen.getByTestId("time-saved-baseline-research")).toBeInTheDocument();
      expect(screen.getByTestId("time-saved-baseline-note_added")).toBeInTheDocument();
    });

    it("states each action's manual and assisted minutes", () => {
      render(<TimeSavedCard timeSaved={baseTimeSaved} />);

      expect(screen.getByTestId("time-saved-baseline-draft-manual")).toHaveTextContent("15 min");
      expect(screen.getByTestId("time-saved-baseline-draft-assisted")).toHaveTextContent("3 min");
      expect(screen.getByTestId("time-saved-baseline-research-manual")).toHaveTextContent("20 min");
      expect(screen.getByTestId("time-saved-baseline-research-assisted")).toHaveTextContent(
        "4 min",
      );
    });
  });

  describe("empty / zero response", () => {
    it("renders 0 for the headline without crashing", () => {
      render(<TimeSavedCard timeSaved={emptyTimeSaved} />);

      expect(screen.getByTestId("time-saved-minutes")).toHaveTextContent("0m");
      expect(screen.getByTestId("time-saved-actions-counted")).toHaveTextContent("0");
    });

    it("shows empty-state rows for the breakdown and baseline tables", () => {
      render(<TimeSavedCard timeSaved={emptyTimeSaved} />);

      expect(screen.getByTestId("time-saved-breakdown-empty")).toBeInTheDocument();
      expect(screen.getByTestId("time-saved-baseline-empty")).toBeInTheDocument();
    });

    it("omits the bar chart when nothing contributed minutes", () => {
      render(<TimeSavedCard timeSaved={emptyTimeSaved} />);

      expect(screen.queryByTestId("recharts-bar-chart")).not.toBeInTheDocument();
    });
  });
});
