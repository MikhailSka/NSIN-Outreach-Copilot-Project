import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { DateRangeFilter } from "./DateRangeFilter";

const push = vi.fn();
let currentSearch = "";

vi.mock("next/navigation", () => ({
  useRouter: () => ({ push }),
  useSearchParams: () => new URLSearchParams(currentSearch),
  usePathname: () => "/analytics",
}));

/** Parse the path the component pushed into a URLSearchParams for assertions. */
function pushedParams(): URLSearchParams {
  const lastCall = push.mock.calls.at(-1);
  const url = (lastCall?.[0] as string) ?? "/analytics";
  const queryIndex = url.indexOf("?");
  return new URLSearchParams(queryIndex >= 0 ? url.slice(queryIndex + 1) : "");
}

describe("DateRangeFilter", () => {
  beforeEach(() => {
    push.mockReset();
    currentSearch = "";
  });

  it("renders the two date inputs", () => {
    render(<DateRangeFilter />);

    expect(screen.getByTestId("analytics-date-from")).toBeInTheDocument();
    expect(screen.getByTestId("analytics-date-to")).toBeInTheDocument();
  });

  it("pre-fills the inputs from the current query", () => {
    currentSearch = "date_from=2026-01-01&date_to=2026-02-01";
    render(<DateRangeFilter />);

    expect((screen.getByTestId("analytics-date-from") as HTMLInputElement).value).toBe(
      "2026-01-01",
    );
    expect((screen.getByTestId("analytics-date-to") as HTMLInputElement).value).toBe(
      "2026-02-01",
    );
  });

  it("pushes date_from to the analytics route when the from date changes", async () => {
    const user = userEvent.setup();
    render(<DateRangeFilter />);

    await user.type(screen.getByTestId("analytics-date-from"), "2026-03-15");

    await waitFor(() => expect(push).toHaveBeenCalled());
    const params = pushedParams();
    expect(params.get("date_from")).toBe("2026-03-15");
    expect((push.mock.calls.at(-1)?.[0] as string).startsWith("/analytics")).toBe(true);
  });

  it("preserves an existing date_from when the to date changes (AND)", async () => {
    currentSearch = "date_from=2026-01-01";
    const user = userEvent.setup();
    render(<DateRangeFilter />);

    await user.type(screen.getByTestId("analytics-date-to"), "2026-04-01");

    await waitFor(() => expect(push).toHaveBeenCalled());
    const params = pushedParams();
    expect(params.get("date_from")).toBe("2026-01-01");
    expect(params.get("date_to")).toBe("2026-04-01");
  });

  it("clears both dates when Clear is pressed", async () => {
    currentSearch = "date_from=2026-01-01&date_to=2026-02-01";
    const user = userEvent.setup();
    render(<DateRangeFilter />);

    await user.click(screen.getByTestId("analytics-date-clear"));

    await waitFor(() => expect(push).toHaveBeenCalled());
    const params = pushedParams();
    expect(params.has("date_from")).toBe(false);
    expect(params.has("date_to")).toBe(false);
    expect(push).toHaveBeenCalledWith("/analytics");
  });
});
