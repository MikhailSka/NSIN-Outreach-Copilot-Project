import { expect, test } from "@playwright/test";

/**
 * FR-03/FR-09/FR-12 capture journey — paste a recruiter message, confirm it is
 * tracked in the pipeline (needs-response first), and open it to read the verbatim
 * message back in the thread.
 *
 * Runs against the live stack on the default `fake` provider. The AI pipeline
 * (extract → research → draft) degrades gracefully there: the conversation and the
 * verbatim inbound message are always captured (no data loss, NFR-04), even though
 * no extraction/draft/summary is produced without a real model. Because the
 * pipeline list row shows the extracted company/role/summary (all empty under the
 * fake provider), the spec identifies its conversation by the id returned on paste
 * rather than by body text — provider-independent and robust to existing data.
 */

const UUID_RE = /[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}/i;

test.describe("Capture journey (FR-03 → FR-12)", () => {
  test("paste a recruiter message and find it needing a response in the pipeline", async ({
    page,
  }) => {
    const marker = `E2E-CAPTURE-${Date.now()}`;
    const body = `Hi Mikhail, I'm hiring a Solution Architect at Northwind Cloud. ${marker} Interested?`;

    // --- Paste the message (FR-03) -----------------------------------------
    await page.goto("/new");
    await expect(page.getByTestId("paste-form")).toBeVisible();
    await page.getByTestId("paste-body").fill(body);
    await page.getByTestId("paste-source").selectOption("linkedin");
    await page.getByTestId("paste-sender-name").fill("Jane Recruiter");
    await page.getByTestId("paste-submit").click();

    // The form confirms with the new conversation id; capture it.
    const success = page.getByTestId("paste-success");
    await expect(success).toBeVisible();
    const conversationId = (await success.innerText()).match(UUID_RE)?.[0];
    expect(conversationId, "paste should return a conversation id").toBeTruthy();

    // --- The pipeline lists conversations (FR-12) --------------------------
    await page.goto("/pipeline");
    await expect(page.getByTestId("pipeline-list")).toBeVisible();
    // At least our freshly-captured conversation is present.
    expect(await page.getByTestId("conversation-row").count()).toBeGreaterThan(0);

    // --- Open OUR conversation's detail (by id) ----------------------------
    await page.goto(`/pipeline/${conversationId}`);
    await expect(page.getByTestId("conversation-detail")).toBeVisible();

    // It needs a response: its latest (and only) message is inbound (FR-09).
    await expect(page.getByTestId("conversation-needs-response")).toBeVisible();
    // The stage starts at "New".
    await expect(page.getByTestId("conversation-stage")).toHaveText("New");

    // The thread shows the message exactly as it was pasted (verbatim, FR-09).
    const thread = page.getByTestId("thread-panel");
    await expect(thread).toContainText(body);
  });
});
