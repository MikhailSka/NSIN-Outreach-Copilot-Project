import { expect, test } from "@playwright/test";

// Exercises the REAL browser → Server Action → backend (Ollama) → revalidatePath +
// router.refresh() flow on the conversation detail page. The assertions are
// DETERMINISTIC UI-state toggles (an "Edited" badge appearing / disappearing, the
// textarea moving off a sentinel), so they prove the open view re-pulls server
// data without a manual reload — without depending on the LLM emitting different
// text on each run (a 1.5B model at low temperature is effectively deterministic,
// so an "after !== before" text check is not a reliable signal). CPU inference is
// slow, hence the large timeouts.
test.setTimeout(600_000);

// A string the LLM will never generate, used to detect that the editor was
// re-seeded from freshly fetched server state rather than kept on the local edit.
const SENTINEL = "ZZZ_REFRESH_PROOF_EDIT_ZZZ";

test("edit, regenerate and re-analyze reflect live on the conversation page (no manual reload)", async ({
  page,
}) => {
  // Opt-in: this hits a REAL provider (slow CPU inference) + seeded data, so it is
  // skipped by default. Run it against a stack that has a live LLM provider
  // connected in Settings: `E2E_LIVE_PROVIDER=1 pnpm e2e`.
  test.skip(
    !process.env.E2E_LIVE_PROVIDER,
    "Requires a live LLM provider; set E2E_LIVE_PROVIDER=1.",
  );

  // Open the first conversation from the list.
  await page.goto("/conversations");
  await page.locator('a[href^="/conversations/"]').first().click();
  await expect(page).toHaveURL(/\/conversations\/[0-9a-f-]{36}/);

  const draftEditor = page.getByTestId("draft-editor");
  await expect(draftEditor).toBeVisible({ timeout: 15_000 });

  // 1) EDIT → SAVE. The backend marks the draft edited_by_user=true. The "Edited"
  //    badge is rendered from server state, so it can only appear here if
  //    router.refresh() pulled the mutation into the already-open view.
  await draftEditor.fill(SENTINEL);
  await page.getByTestId("draft-save").click();
  await expect(page.getByTestId("draft-edited-badge")).toBeVisible({ timeout: 30_000 });
  await expect(draftEditor).toHaveValue(SENTINEL);

  // 2) REGENERATE. A fresh draft (edited_by_user=false) supersedes the edit, so a
  //    correctly-refreshing view must (a) move the textarea OFF the sentinel onto
  //    the newly generated body and (b) drop the "Edited" badge. This is the exact
  //    bug under test: before the fix the editor stayed on the stale text.
  await page.getByTestId("draft-tone").selectOption("casual");
  const regenerate = page.getByTestId("draft-regenerate");
  await regenerate.click();
  // Button shows a busy state, then settles; wait for it to be enabled again.
  await expect(regenerate).toBeEnabled({ timeout: 360_000 });
  await expect(page.getByTestId("draft-regenerate-error")).toHaveCount(0);

  await expect
    .poll(async () => draftEditor.inputValue(), { timeout: 30_000 })
    .not.toBe(SENTINEL);
  const afterDraft = await draftEditor.inputValue();
  expect(afterDraft.length).toBeGreaterThan(0);
  await expect(page.getByTestId("draft-edited-badge")).toHaveCount(0);
  console.log("REGEN ok — editor re-seeded off the sentinel, len=%d", afterDraft.length);

  // 3) RE-ANALYZE (full pipeline: extract + research + draft). The status line is
  //    driven by server state (extraction exists ⇒ "Analyzed"); reaching it after
  //    the click proves AnalyzeControl's refresh updates the panels.
  await page.getByTestId("analyze-button").click();
  await expect(page.getByTestId("analysis-status")).toContainText(/analyzed/i, {
    timeout: 540_000,
  });
  console.log("ANALYZE status:", await page.getByTestId("analysis-status").textContent());
});
