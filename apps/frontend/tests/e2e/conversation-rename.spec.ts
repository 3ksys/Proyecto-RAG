/**
 * conversation-rename.spec.ts — E2E: inline conversation rename via the navbar title.
 *
 * figma-conversation-chrome, slice a, unit 12
 * (e2e-mock-backend-stubs-conversation-routes PATCH scenario). Opens a conversation
 * detail route, activates the navbar title (navbar-conversation-title-renders-in-
 * left-slot), renames it (navbar-inline-rename-commits-on-enter-or-blur-cancels-on-
 * escape), and asserts a PATCH request to the conversation's detail route was
 * intercepted (never reaching a real backend) and the UI shows the new title.
 *
 * Strategy: programmatic login (helpers/auth.ts) + page.route mocks (mock-backend.ts).
 * No real backend, no Docker — mirrors analyst-flow.spec.ts/viewer-flow.spec.ts.
 *
 * Spec: e2e-mock-backend-stubs-conversation-routes,
 *       navbar-inline-rename-commits-on-enter-or-blur-cancels-on-escape
 */

import { test, expect } from "@playwright/test";
import { loginAs } from "./helpers/auth";
import { mockQueryEndpoint } from "./fixtures/mock-backend";

test.describe("conversation rename", () => {
  test.beforeEach(async ({ page }) => {
    // Inject analyst token into sessionStorage before page load
    await loginAs(page, { role: "analyst", projectId: "proj-1" });
  });

  test("renaming the active conversation's navbar title sends a PATCH and shows the new title", async ({
    page,
  }) => {
    await mockQueryEndpoint(page);
    // mockConversationEndpoints is hoisted into loginAs (helpers/auth.ts) — its
    // defaults (conversationId "conv-mock-001", title "Conversación mock") already
    // match what this test needs, so no per-spec call/options are required.

    // A single-project token auto-selects (chat/[conversationId]/page.tsx's own
    // effect, mirroring chat/page.tsx) — no combobox needed.
    await page.goto("/chat/conv-mock-001");
    await expect(page).toHaveURL("/chat/conv-mock-001", { timeout: 30000 });

    // The navbar's conversation title (ConversationTitleClient) is the rename trigger.
    const titleTrigger = page.getByRole("button", {
      name: /Renombrar conversación/i,
    });
    await expect(titleTrigger).toBeVisible({ timeout: 15000 });
    await expect(titleTrigger).toHaveText("Conversación mock");
    await titleTrigger.click();

    const titleInput = page.getByRole("textbox", {
      name: /Título de la conversación/i,
    });
    await expect(titleInput).toBeVisible();
    await titleInput.fill("Acordes renombrados");

    const patchResponsePromise = page.waitForResponse(
      (resp) =>
        resp.request().method() === "PATCH" &&
        /\/conversations\/conv-mock-001$/.test(new URL(resp.url()).pathname),
      { timeout: 20000 }
    );
    await titleInput.press("Enter");
    const patchResponse = await patchResponsePromise;

    // Req: e2e-mock-backend-stubs-conversation-routes — the PATCH must carry the
    // edited title, and the mock must answer with a fixed payload carrying it back.
    const patchRequestBody = patchResponse.request().postDataJSON() as { title?: string };
    expect(patchRequestBody.title).toBe("Acordes renombrados");
    const patchResponseBody = await patchResponse.json();
    expect(patchResponseBody.title).toBe("Acordes renombrados");

    // The navbar reflects the new title immediately (ConversationTitleClient's own
    // optimistic override), and the edit input is gone.
    await expect(page.getByText("Acordes renombrados")).toBeVisible({ timeout: 10000 });
    await expect(titleInput).not.toBeVisible();
  });
});
