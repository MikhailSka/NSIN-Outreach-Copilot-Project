import { expect, test } from "@playwright/test";

/**
 * FR-13 analytics journey — the dashboard shows a non-zero "time saved" with the
 * transparent before/after baseline.
 *
 * The time-saved figure is `(manual_minutes - assisted_minutes) * conversations`
 * (defaults 90 → 5), counted from every tracked conversation — independent of the
 * LLM provider. The spec pastes one message first so at least one conversation
 * exists, then asserts the headline minutes and the stated baseline. It reads the
 * numbers rather than hard-coding totals, so it is robust to pre-existing data.
 */
test.describe("Analytics journey (FR-13)", () => {
  test("shows non-zero minutes saved with a before/after baseline", async ({ page }) => {
    // Guarantee at least one tracked conversation so the dashboard is non-empty.
    await page.goto("/new");
    await page.getByTestId("paste-body").fill(
      `Hi Mikhail, quick role at Globex. E2E-ANALYTICS-${Date.now()}.`,
    );
    await page.getByTestId("paste-submit").click();
    await expect(page.getByTestId("paste-success")).toBeVisible();

    // Open the analytics dashboard.
    await page.goto("/analytics");
    await expect(page.getByTestId("analytics-dashboard")).toBeVisible();

    // With data present the empty state must be absent and the time-saved
    // centerpiece visible.
    await expect(page.getByTestId("analytics-empty")).toHaveCount(0);
    await expect(page.getByTestId("analytics-time-saved")).toBeVisible();

    // The headline "minutes saved" is a positive integer (e.g. "510 min").
    const minutesText = (await page.getByTestId("time-saved-minutes").innerText()).trim();
    const minutes = Number.parseInt(minutesText.replace(/[^\d]/g, ""), 10);
    expect(Number.isFinite(minutes)).toBe(true);
    expect(minutes).toBeGreaterThan(0);

    // The same figure is also expressed in hours, and the per-message baseline is
    // stated on the card so the saved-time claim stays transparent (FR-13).
    await expect(page.getByTestId("time-saved-hours")).toBeVisible();
    await expect(page.getByTestId("time-saved-baseline")).toContainText("min/msg");

    // The manual ("before") total exceeds the assisted ("after") total — the gap
    // the dashboard is built to make legible.
    const before = Number.parseInt(
      (await page.getByTestId("time-saved-manual-total").innerText()).replace(/[^\d]/g, ""),
      10,
    );
    const after = Number.parseInt(
      (await page.getByTestId("time-saved-assisted-total").innerText()).replace(/[^\d]/g, ""),
      10,
    );
    expect(before).toBeGreaterThan(after);
  });
});
