import { expect, test } from "@playwright/test";

test("app shell renders the title", async ({ page }) => {
  await page.goto("/");
  await expect(page.getByTestId("app-title")).toHaveText("Outreach Copilot");
});
