import { describe, expect, it } from "vitest";

import { formatHoursFromMinutes, reachedOutThisMonth } from "./stats";

describe("reachedOutThisMonth", () => {
  const points = [
    { date: "2026-06-01", count: 4 },
    { date: "2026-06-15", count: 6 },
    { date: "2026-05-31", count: 9 },
    { date: "2026-04-10", count: 2 },
  ];

  it("sums only the counts whose date falls in the given month", () => {
    // June 2026 → 4 + 6 = 10
    expect(reachedOutThisMonth(points, new Date("2026-06-20T00:00:00Z"))).toBe(10);
  });

  it("returns 0 when no point matches the current month (no fallback to total)", () => {
    // March 2026 has no points → 0, NOT the all-time total.
    expect(reachedOutThisMonth(points, new Date("2026-03-05T00:00:00Z"))).toBe(0);
  });

  it("returns 0 when there are no points at all", () => {
    expect(reachedOutThisMonth([], new Date("2026-06-20T00:00:00Z"))).toBe(0);
  });

  it("matches month boundaries inclusively (first and last day)", () => {
    const boundary = [
      { date: "2026-05-01", count: 1 },
      { date: "2026-05-31", count: 2 },
    ];
    expect(reachedOutThisMonth(boundary, new Date("2026-05-15T00:00:00Z"))).toBe(3);
  });
});

describe("formatHoursFromMinutes", () => {
  it("converts minutes to an approximate hours string with one decimal", () => {
    expect(formatHoursFromMinutes(340)).toBe("≈ 5.7 h");
  });

  it("trims a trailing .0 for whole hours", () => {
    expect(formatHoursFromMinutes(120)).toBe("≈ 2 h");
    expect(formatHoursFromMinutes(0)).toBe("≈ 0 h");
  });

  it("handles large values (1360 minutes ≈ 22.7 h)", () => {
    expect(formatHoursFromMinutes(1360)).toBe("≈ 22.7 h");
  });
});
