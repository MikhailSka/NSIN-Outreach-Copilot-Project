import { expect, test } from "@playwright/test";

/**
 * FR-01 setup journey — upload a document and save goals, then confirm it is listed.
 *
 * Runs against the live stack (http://localhost:3000 → api:8000). The default
 * `fake` LLM provider is fine here: the document upload and goals save are pure
 * backend persistence and do not call the model. The setup surface now supports
 * MULTIPLE documents (CV / cover letter / other), so the spec uploads one and
 * asserts it appears in the documents list afterwards.
 */
test.describe("Setup journey (FR-01)", () => {
  test("upload a document and save goals, then see it listed", async ({ page }) => {
    await page.goto("/setup");

    // The setup surface and its upload form are present.
    await expect(page.getByTestId("profile-setup")).toBeVisible();
    await expect(page.getByTestId("document-upload-form")).toBeVisible();

    // Upload a small in-memory Markdown CV via the real file input + doc-type select.
    const filename = `cv-e2e-${Date.now()}.md`;
    await page.getByTestId("document-file-input").setInputFiles({
      name: filename,
      mimeType: "text/markdown",
      buffer: Buffer.from(
        "# Mikhail Skarakhodau\n\nSolution Architect. SAP B1if integration, Azure, FastAPI, Next.js.\n",
      ),
    });
    await page.getByTestId("document-type-select").selectOption("cv");

    // The submit button enables once a file is chosen; upload it.
    const submit = page.getByTestId("document-upload-submit");
    await expect(submit).toBeEnabled();
    await submit.click();

    // Success confirmation names the uploaded file.
    await expect(page.getByTestId("document-upload-success")).toContainText(filename);

    // Save goals (target roles + priorities) through the FR-01 goals form.
    await page.getByTestId("goals-target-roles").fill("Solution Architect\nCloud Architect");
    await page.getByTestId("goals-priorities").fill("remote\ngrowth");
    await page.getByTestId("goals-submit").click();
    await expect(page.getByTestId("goals-success")).toBeVisible();

    // After a reload the server renders the documents list (FR-01): the empty
    // state is gone and the uploaded document is listed by filename.
    await page.reload();
    await expect(page.getByTestId("document-list-empty")).toHaveCount(0);
    const list = page.getByTestId("document-list");
    await expect(list).toBeVisible();
    await expect(list).toContainText(filename);
  });
});
