/**
 * analyst-flow.spec.ts — E2E tests for analyst role flows.
 *
 * Spec: flujo-oidc-completo-analyst
 * Requirements: flujo-oidc-completo-analyst, boundary-arquitectonico-verificado-en-e2e
 *
 * Tests:
 *   - analyst_login_oidc_pregunta_ve_respuesta_con_fuentes_y_confidence
 *   - confidence_badge_verde_para_confidence_alto
 *   - admin_ve_control_alta_source  (own describe: the Admin subject, not the analyst)
 *   - post_query_envia_authorization_bearer
 *   - feedback_vote_survives_a_reload
 *
 * streaming-e-hilo-de-conversacion: the E2E run with streaming ON (the default), so
 * the browser asks through POST /query/stream; the mock serves the whole SSE body at
 * once, with `final` equal to the JSON `/query` answer. Incremental rendering is NOT
 * proven here (declared limit) — vitest covers it.
 *
 * Strategy: programmatic login via page.addInitScript (sessionStorage injection)
 * + page.route for backend mock. No real Keycloak required.
 */

import { test, expect } from "@playwright/test";
import { loginAs } from "./helpers/auth";
import {
  mockConversationEndpoints,
  mockQueryEndpoint,
  queryStreamBody,
} from "./fixtures/mock-backend";
import type { QueryResponse } from "@/types/api";

/** The `final` event's data of a complete SSE body. */
function finalEventData(sse: string): QueryResponse {
  const block = sse.split("\n\n").find((frame) => frame.includes("event: final"));
  if (!block) throw new Error("the stream carried no final event");
  const data = block.split("\n").find((line) => line.startsWith("data: "));
  return JSON.parse((data ?? "").slice("data: ".length)) as QueryResponse;
}

/** The fragment the model saw — rendered as plain text in the sources panel. */
const FRAGMENT_TEXT =
  "Un acorde mayor se forma con la tonica, la tercera mayor y la quinta justa";

test.describe("analyst flow", () => {
  test.beforeEach(async ({ page }) => {
    // Inject analyst token into sessionStorage before page load
    await loginAs(page, { role: "analyst", projectId: "proj-1" });
  });

  test("analyst_login_oidc_pregunta_ve_respuesta_con_fuentes_y_confidence", async ({
    page,
  }) => {
    // Mock the backend /query endpoint
    const queryMock = await mockQueryEndpoint(page, {
      answer: "Un acorde es la combinacion de tres o mas notas",
      sources: [
        {
          source_url: "s3://mobeats-kb/teoria-musical.pdf",
          chunk_index: 2,
          text: FRAGMENT_TEXT,
        },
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

    // hide-chat-collection-selector: chat renders no collection control any more, so there is nothing to select; the composer below is the anchor.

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
    // Req: e2e-flujo-chat-completo-analyst — the mock response MUST carry
    // conversation_id/message_id alongside answer/sources/confidence.
    // Streaming is on by default: the request emitted is the STREAM, and its `final`
    // carries the same QueryResponse the JSON endpoint would.
    expect(new URL(queryResponse1.url()).pathname).toMatch(/\/query\/stream$/);
    // The body the browser received is the one the mock served (see mockQueryEndpoint:
    // `response.text()` on a consumed SSE stream is unreliable in Chromium).
    expect(queryMock.streamBodies).toHaveLength(1);
    const queryBody1 = finalEventData(queryMock.streamBodies[0]);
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
    // fragmentos-en-panel-de-fuentes: the card is text, never a link (source_url is a
    // file name, not a navigable URL), and it shows the fragment the model saw.
    await page.getByRole("button", { name: /Fundamentado en 1 fuente/ }).click();
    const sourcesDialog = page.getByRole("dialog");
    await expect(sourcesDialog).toBeVisible();
    await expect(sourcesDialog.getByText("teoria-musical.pdf")).toBeVisible();
    await expect(sourcesDialog.getByText("1 fragmento")).toBeVisible();
    await expect(sourcesDialog.getByText(FRAGMENT_TEXT)).toBeVisible();
    await expect(page.getByRole("link", { name: /teoria-musical\.pdf/ })).toHaveCount(0);
    await expect(page.locator('[href*="teoria-musical.pdf"]')).toHaveCount(0);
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

    // hide-chat-collection-selector: chat renders no collection control any more, so there is nothing to select; the composer below is the anchor.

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

  // `analyst_ve_control_alta_source` (a `test.fixme`, permanently red) was RETIRED by
  // admin-acceso-completo-y-shell and replaced by `admin_ve_control_alta_source`, in
  // its own describe below. Two defects, both closed by the replacement:
  //   1. It asserted the control for an ANALYST — a Área+Nivel member. Upload by
  //      hand is now only the Admin subject's
  //      (`sources-management §alta-de-fuente-gateada-por-permiso-nombrado`).
  //   2. It looked for `add-source-btn`, a testid that lives only in
  //      `CreateSourceForm`, which no production screen mounts. It was the mirror
  //      image of the viewer's old `viewer_accede_sources_page_pero_no_ve_form`, which
  //      asserted the same dead testid's ABSENCE and so passed unconditionally. The
  //      replacement asserts, by role and name, on the control the page really mounts.

  test("post_query_envia_authorization_bearer", async ({ page }) => {
    // BOTH query endpoints are intercepted (frontend-e2e
    // §boundary-arquitectonico-verificado-en-e2e): watching only one would go vacuous
    // the day the client used the other.
    const queryRequests: { path: string; authorization: string | null }[] = [];
    const answer: QueryResponse = {
      answer: "Test answer",
      sources: [],
      confidence: 0.5,
      status: "ok",
      usage: null,
      conversation_id: "conv-bearer",
      message_id: "msg-bearer",
      scope_notice: null,
    };
    for (const pattern of ["**/query", "**/query/stream"]) {
      await page.route(pattern, async (route, request) => {
        if (request.method() !== "POST") return route.continue();
        queryRequests.push({
          path: new URL(request.url()).pathname,
          authorization: request.headers()["authorization"] ?? null,
        });
        const isStream = new URL(request.url()).pathname.endsWith("/stream");
        await route.fulfill({
          status: 200,
          contentType: isStream ? "text/event-stream; charset=utf-8" : "application/json",
          body: isStream ? queryStreamBody(answer) : JSON.stringify(answer),
        });
      });
    }

    await page.goto("/chat");
    await expect(page).toHaveURL("/chat", { timeout: 30000 });

    // hide-chat-collection-selector: chat renders no collection control any more, so there is nothing to select; the composer below is the anchor.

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
    // Exactly one query request was observed — not green by vacuity.
    expect(queryRequests).toHaveLength(1);
    const capturedAuthHeader = queryRequests[0].authorization;
    expect(capturedAuthHeader).not.toBeNull();
    expect(capturedAuthHeader).toMatch(/^Bearer .+/);
    expect(capturedAuthHeader).not.toBe("Bearer null");
    expect(capturedAuthHeader).not.toBe("Bearer undefined");
  });

  // chat-query §e2e-mock-backend-stubs-conversation-routes, scenario "el voto
  // sobrevive a la recarga en E2E": the stub persists the PUT and the detail reads it
  // back, the way the endpoint does.
  test("feedback_vote_survives_a_reload", async ({ page }) => {
    await mockConversationEndpoints(page, {
      conversationId: "conv-vote-001",
      turns: [
        {
          id: "turn-vote-1",
          hidden: false,
          feedback: null,
          turn_index: 0,
          question: "que es un acorde?",
          answer: "Un acorde es la combinacion de tres o mas notas",
          confidence: 0.82,
          retrieval_agreement: null,
          sources: [],
          usage: null,
          created_at: new Date().toISOString(),
        },
      ],
    });

    await page.goto("/chat/conv-vote-001");
    const down = page.getByRole("button", { name: "Marcar como no relevante" });
    await expect(down).toHaveAttribute("aria-pressed", "false", { timeout: 15000 });

    const put = page.waitForResponse(
      (resp) =>
        resp.request().method() === "PUT" &&
        resp.url().includes("/conversations/conv-vote-001/messages/turn-vote-1/feedback"),
      { timeout: 10000 }
    );
    await down.click();
    expect((await put).status()).toBe(200);

    await page.reload();
    await expect(page.getByRole("button", { name: "Marcar como no relevante" })).toHaveAttribute(
      "aria-pressed",
      "true",
      { timeout: 15000 }
    );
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
    // No collection control in chat (hide-chat-collection-selector) and no collection
    // precondition on the route (A5). Wait for ChatPanel's composer.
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

// ---------------------------------------------------------------------------
// admin-acceso-completo-y-shell — the Admin subject is the only one with the
// "+ Nueva fuente" control (`frontend-e2e §flujo-oidc-completo-analyst`, scenario
// "el sujeto Admin ve el control de alta de source"). Own describe so the analyst
// `beforeEach` above does not log in the wrong subject first.
//
// `org_admin` IS the Admin subject fixture: `ME_RESPONSES.org_admin` in
// `fixtures/mock-backend.ts` answers `GET /me` with `is_admin: true`, which is all
// `AdminSubjectGate` and `useIsAdminSubject` read. No new role was needed.
// ---------------------------------------------------------------------------

test.describe("admin subject — sources", () => {
  test.beforeEach(async ({ page }) => {
    await loginAs(page, { role: "org_admin", projectId: "proj-1" });
  });

  test("admin_ve_control_alta_source", async ({ page }) => {
    await page.goto("/sources");
    await expect(page).toHaveURL("/sources");

    // The page itself, not the access-denied notice.
    await expect(page.getByRole("heading", { name: "Gestión de fuentes" })).toBeVisible();
    await expect(page.getByText("No tenés permisos para ver esta sección")).toHaveCount(0);

    // selector-multiple-de-colecciones: no `selectOption` any more. `/sources` enters
    // on "Todas" and no longer carries the chat's single-collection `<select>`, and
    // "Nueva fuente" never depended on a chosen collection (`NewAreaSourceModal`
    // picks its destination by Área + Tipo de carpeta).

    // Asserted by ROLE AND NAME on the control the page really mounts
    // (`SourcesFilterBar`), never on a testid of an unmounted component.
    const nuevaFuente = page.getByRole("button", { name: "Nueva fuente" });
    await expect(nuevaFuente).toBeVisible();
    await expect(nuevaFuente).toBeEnabled();
  });
});
