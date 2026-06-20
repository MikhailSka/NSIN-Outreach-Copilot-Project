import { describe, expect, it } from "vitest";

import { formatHours, formatHoursMinutes, formatMinutes, formatPercent } from "./format";

describe("formatPercent", () => {
  it("formats a 0..1 rate as a whole percent", () => {
    expect(formatPercent(0.5)).toBe("50%");
  });

  it("rounds to a single decimal when not whole", () => {
    expect(formatPercent(0.123)).toBe("12.3%");
  });

  it("formats zero as 0%", () => {
    expect(formatPercent(0)).toBe("0%");
  });

  it("formats a perfect rate as 100%", () => {
    expect(formatPercent(1)).toBe("100%");
  });

  it("drops a trailing .0 (whole numbers stay clean)", () => {
    expect(formatPercent(0.25)).toBe("25%");
  });
});

describe("formatHours", () => {
  it("converts minutes to hours with one decimal and the ≈ prefix", () => {
    expect(formatHours(340)).toBe("≈ 5.7 h");
  });

  it("formats zero minutes as ≈ 0 h", () => {
    expect(formatHours(0)).toBe("≈ 0 h");
  });

  it("keeps a single decimal place", () => {
    expect(formatHours(90)).toBe("≈ 1.5 h");
  });

  it("drops a trailing .0 for whole hours", () => {
    expect(formatHours(120)).toBe("≈ 2 h");
  });
});

describe("formatMinutes", () => {
  it("renders a minutes value with a unit suffix", () => {
    expect(formatMinutes(90)).toBe("90 min");
  });

  it("renders zero minutes", () => {
    expect(formatMinutes(0)).toBe("0 min");
  });
});

describe("formatHoursMinutes", () => {
  it("renders an hours-and-minutes duration", () => {
    expect(formatHoursMinutes(73)).toBe("1h 13m");
  });

  it("drops the hours when under an hour", () => {
    expect(formatHoursMinutes(45)).toBe("45m");
  });

  it("drops the minutes when on a whole hour", () => {
    expect(formatHoursMinutes(120)).toBe("2h");
  });

  it("renders zero as 0m", () => {
    expect(formatHoursMinutes(0)).toBe("0m");
  });

  it("floors negatives to 0m", () => {
    expect(formatHoursMinutes(-10)).toBe("0m");
  });
});
