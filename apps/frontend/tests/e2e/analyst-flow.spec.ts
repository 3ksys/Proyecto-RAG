/**
 * analyst-flow.spec.ts — E2E tests for analyst role flows.
 *
 * Spec: flujo-oidc-completo-analyst
 * Requirements: flujo-oidc-completo-analyst, boundary-arquitectonico-verificado-en-e2e
 *
 * Tests:
 *   - analyst_login_oidc_pregunta_ve_respuesta_con_fuentes_y_confidence
 *   - confidence_badge_verde_para_confidence_alto
 *   - analyst_ve_control_alta_source  (test.fixme — see the comment above it)
 *   - post_query_envia_authorization_bearer
 *
 * Strategy: programmatic login via page.addInitScript (sessionStorage injection)
 * + page.route for backend mock. No real Keycloak required.
 */

import { test, expect } from "@playwright/test";
import { loginAs } from "./helpers/auth";
import { mockQueryEndpoint } from "./fixtures/mock-backend";

test.describe("analyst flow", () => {
  test.beforeEach(async ({ page }) => {
    // Inject analyst token into sessionStorage before page load
    await loginAs(page, { role: "analyst", projectId: "proj-1" });
  });

  test("analyst_login_oidc_pregunta_ve_respuesta_con_fuentes_y_confidence", async ({
    page,
  }) => {
    // Mock the backend /query endpoint
    await mockQueryEndpoint(page, {
      answer: "Un acorde es la combinacion de tres o mas notas",
      sources: [
        { source_url: "s3://mobeats-kb/teoria-musical.pdf", chunk_index: 2 },
      ],
      confidence: 0.82,
      status: "ok",
    });
    // ChatPanel (slice b) also calls the two conversation GET routes on mount
    // (resume-latest + turn history) — now hoisted into loginAs (helpers/auth.ts),
    // no per-spec call needed.

    // Navigate to chat — AuthGuard should let us through (analyst is authed)
    await page.goto("/chat");

    // Wait for the page to load — use long timeout to account for dev server warm-up
    await expect(page).toHaveURL("/chat", { timeout: 30000 });

    // Select the project (proj-1 is in the analyst's project_ids)
    const projectSelector = page.getByRole("combobox");
    await expect(projectSelector).toBeVisible();
    await projectSelector.selectOption("proj-1");

    // Type the question and submit
    const questionInput = page.getByPlaceholder("Escribí tu pregunta...");
    await expect(questionInput).toBeVisible();
    await questionInput.fill("que es un acorde?");

    // Wait for /query response and use Enter to avoid HMR detach issues
    const queryResponsePromise1 = page.waitForResponse(
      (resp) => resp.url().includes("/query") && resp.status() === 200,
      { timeout: 20000 }
    );
    await questionInput.press("Enter");

    // Wait for /query response then verify the answer is rendered
    const queryResponse1 = await queryResponsePromise1;
    // Req: e2e-flujo-chat-completo-analyst — the mock /query response MUST carry
    // conversation_id/message_id alongside answer/sources/confidence.
    const queryBody1 = await queryResponse1.json();
    expect(queryBody1.conversation_id).toBeTruthy();
    expect(queryBody1.message_id).toBeTruthy();
    await expect(
      page.getByText("Un acorde es la combinacion de tres o mas notas")
    ).toBeVisible({ timeout: 10000 });

    // Sources now live behind the "Fundamentado en N fuentes" affordance, which opens
    // a drawer (design.md Decisión 3/4, Fase 6/7). The previous assertions here expected
    // a link with accessible name "{sourceUrl} [#{chunkIndex}]" — a format ONLY produced
    // by `components/molecules/SourceCitation.tsx`, a component with ZERO production
    // consumers (MessageBubble has always rendered its own internal `CitationChip` for
    // inline citations, never `SourceCitation` — confirmed by reading the code, true
    // since before this whole change started). `SourceCitation.tsx` was deleted in Fase 8
    // (WU-8) as dead code; this assertion is updated to the format the app actually
    // renders (`SourceGroupList`'s numbered card: document title + fragment count),
    // same original intent — verify the source is visible with its citation detail.
    await page.getByRole("button", { name: /Fundamentado en 1 fuente/ }).click();
    const sourcesDialog = page.getByRole("dialog");
    await expect(sourcesDialog).toBeVisible();
    await expect(
      sourcesDialog.getByRole("link", { name: /teoria-musical\.pdf/ })
    ).toBeVisible();
    await expect(sourcesDialog.getByText("1 fragmento")).toBeVisible();
    await page.keyboard.press("Escape");

    // Confidence now lives inside the ⓘ ("Confianza y consumo") tooltip (design.md
    // Decisión 6), not visible by default — focus opens it (Radix opens on keyboard
    // focus with no hover delay; design.md/tooltip.tsx verified against the real source).
    await page.getByRole("button", { name: "Confianza y consumo" }).focus();
    await expect(page.getByTestId("confidence-badge")).toBeVisible();
    await expect(page.getByTestId("confidence-badge")).toContainText("0.82");
  });

  test("confidence_badge_verde_para_confidence_alto", async ({ page }) => {
    // Mock backend with confidence 0.82 (>= 0.7 -> green)
    await mockQueryEndpoint(page, { confidence: 0.82 });

    await page.goto("/chat");
    await expect(page).toHaveURL("/chat", { timeout: 30000 });

    // Select project and ask question
    const combobox = page.getByRole("combobox");
    await expect(combobox).toBeVisible({ timeout: 15000 });
    await combobox.selectOption("proj-1");

    const questionInput = page.getByPlaceholder("Escribí tu pregunta...");
    await expect(questionInput).toBeVisible({ timeout: 10000 });
    await questionInput.fill("test");

    // Use Enter to submit; wait for /query response to avoid timing issues
    const confidenceQueryResponse = page.waitForResponse(
      (resp) => resp.url().includes("/query") && resp.status() === 200,
      { timeout: 20000 }
    );
    await questionInput.press("Enter");
    await confidenceQueryResponse;

    // Confidence lives inside the ⓘ tooltip now (design.md Decisión 6) — open it
    // before checking the badge underneath.
    const infoButton = page.getByRole("button", { name: "Confianza y consumo" });
    await expect(infoButton).toBeVisible({ timeout: 10000 });
    await infoButton.focus();

    const badge = page.getByTestId("confidence-badge");
    await expect(badge).toBeVisible({ timeout: 10000 });
    await expect(badge).toHaveAttribute("data-variant", "high", { timeout: 10000 });
    await expect(badge).toContainText("0.82", { timeout: 10000 });
  });

  // SUSPENDED (`test.fixme`) — PERMANENTLY RED, NOT FLAKY.
  //
  // It asserts `toBeVisible()`/`toBeEnabled()` on `add-source-btn`. That testid
  // exists in exactly ONE place, `components/organisms/CreateSourceForm.tsx:769`,
  // and that component is rendered only by `CreateSourceModal`, which NO production
  // call site mounts: `app/(app)/sources/page.tsx:189` mounts `NewAreaSourceModal`
  // instead (a product decision taken in PR6). The element is absent for every user,
  // so this test cannot pass — it is not a timing problem and no timeout fixes it.
  //
  // IT IS THE TWIN OF `viewer_accede_sources_page_pero_no_ve_form`
  // (`viewer-flow.spec.ts:79`), and that is the reusable part. Both assert on the
  // same dead testid; the viewer half asserted its ABSENCE and therefore passed
  // unconditionally, this half asserts its PRESENCE and therefore fails
  // unconditionally. The viewer half was reviewed and suspended and this one was
  // not — the second occurrence in the same pair of files of reviewing one side of
  // a symmetric pair. When a no-op turns up, look for its mirror image.
  //
  // Nobody was watching this red: ZERO CI jobs invoke Playwright (`test:e2e` exists
  // in `apps/frontend/package.json:13` and nothing calls it).
  //
  // Suite-level context — the login helper, the retired role axis, and why redoing
  // the E2E surface is its own batch — is NOT repeated here: see
  // `openspec/specs/frontend-e2e/spec.md` § "Declaración de estado de la suite E2E".
  //
  // The body below is kept VERBATIM on purpose (same treatment as the twin): those
  // two assertions are the evidence of the defect, and a rewritten body would hide
  // what the next reader needs to see.
  test.fixme("analyst_ve_control_alta_source", async ({ page }) => {
    await page.goto("/chat");
    await expect(page).toHaveURL("/chat");

    // Navigate to sources page where the add-source-btn lives
    await page.goto("/sources");

    // Select the project first (CreateSourceForm requires an active project)
    await page.getByRole("combobox").selectOption("proj-1");

    // The add-source-btn should be visible and enabled for analyst (WRITE allowed)
    await expect(page.getByTestId("add-source-btn")).toBeVisible();
    await expect(page.getByTestId("add-source-btn")).toBeEnabled();
  });

  test("post_query_envia_authorization_bearer", async ({ page }) => {
    let capturedAuthHeader: string | null = null;

    // Intercept /query and capture the Authorization header
    await page.route("**/query", async (route, request) => {
      capturedAuthHeader = request.headers()["authorization"] ?? null;

      // Fulfill with a valid response so the UI doesn't hang
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify({
          answer: "Test answer",
          sources: [],
          confidence: 0.5,
          status: "ok",
        }),
      });
    });

    await page.goto("/chat");
    await expect(page).toHaveURL("/chat", { timeout: 30000 });

    // Select project and send a question to trigger the API call
    const combobox = page.getByRole("combobox");
    await expect(combobox).toBeVisible();
    await combobox.selectOption("proj-1");

    const questionInput = page.getByPlaceholder("Escribí tu pregunta...");
    await expect(questionInput).toBeVisible();
    await questionInput.fill("test query");

    // Wait for the /query response — set up BEFORE press to avoid race
    const queryResponsePromise = page.waitForResponse(
      (resp) => resp.url().includes("/query") && resp.status() === 200,
      { timeout: 20000 }
    );
    await questionInput.press("Enter");
    await queryResponsePromise;
    await expect(page.getByText("Test answer")).toBeVisible({ timeout: 10000 });

    // Verify the Authorization header was sent and has Bearer format
    expect(capturedAuthHeader).not.toBeNull();
    expect(capturedAuthHeader).toMatch(/^Bearer .+/);
    expect(capturedAuthHeader).not.toBe("Bearer null");
    expect(capturedAuthHeader).not.toBe("Bearer undefined");
  });

  // Req: e2e-mock-backend-stubs-conversation-routes. On mount, /chat calls
  // GET /conversations?limit=1 (useLatestConversation, resume-latest),
  // GET /conversations (useConversations, the sidebar's person-scoped history) and
  // GET /conversations/{cid} (useConversationTurns). A3 moved the LAST of the
  // three off the nested route, so all three now share the "/conversations"
  // prefix and the fixture's two globs have to stay distinguishable — the
  // assertion below is that a list GET and a detail GET are BOTH intercepted,
  // which is exactly what a too-wide detail glob would break.
  test("mock_backend_intercepts_conversation_get_routes", async ({ page }) => {
    await mockQueryEndpoint(page);
    // mockConversationEndpoints is hoisted into loginAs (helpers/auth.ts) now —
    // this test asserts against that default stub, not a per-spec call.

    const conversationResponses: { url: string; status: number }[] = [];
    page.on("response", (response) => {
      if (/\/conversations(\?|\/|$)/.test(response.url())) {
        conversationResponses.push({ url: response.url(), status: response.status() });
      }
    });

    await page.goto("/chat");
    await expect(page).toHaveURL("/chat", { timeout: 30000 });
    // A single-project token auto-selects (chat/page.tsx's own effect) — no combobox
    // needed. Wait for ChatPanel's composer instead, which only mounts once
    // activeCollectionId resolves.
    await expect(page.getByPlaceholder("Escribí tu pregunta...")).toBeVisible({
      timeout: 15000,
    });

    // Give ChatPanel's mount-time queries a moment to fire and resolve/fail.
    await page.waitForTimeout(4000);

    const listResponse = conversationResponses.find((r) =>
      /\/conversations\?/.test(r.url)
    );
    expect(listResponse?.status).toBe(200);

    // The list response resolves to `conv-mock-001` (the fixture default), which
    // ChatPanel then loads via useConversationTurns — the detail GET route.
    const detailResponse = conversationResponses.find((r) =>
      /\/conversations\/conv-mock-001/.test(r.url)
    );
    expect(detailResponse?.status).toBe(200);
  });
});
