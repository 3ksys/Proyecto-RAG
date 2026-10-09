/**
 * chat-single-scroller.spec.ts — E2E, geometric.
 *
 * Spec: frontend-app-shell §el-chat-tiene-un-solo-scroller, and the
 * "página acotada" exception of
 * §la-barra-de-scroll-del-area-de-contenido-queda-en-el-borde-de-la-ventana.
 *
 * Tests:
 *   - test_chat_has_a_single_scroller_and_the_main_never_moves
 *   - test_chat_conversation_route_has_a_single_scroller_and_the_main_never_moves
 *
 * WHY A REAL BROWSER. The defect is layout: which element overflows and which
 * one moves when the transcript scrolls to its end. jsdom computes no layout
 * (every `scrollHeight` is 0), so no vitest can see it. The reported symptom was
 * "the page goes down and I lose the chat": `scrollIntoView` scrolls EVERY
 * scrollable ancestor. Measured against the old tree, the ancestor that moved
 * was the DOCUMENT, not `<main>`: the composer's `sr-only` label escaped the
 * old scroll wrapper and made the document scrollable. So the document is
 * asserted first; `<main>` (the spec's wording) stays as a regression net.
 *
 * The conversation is resumed from the mock (`GET /conversations?limit=1` ->
 * `conv-mock-001` with long turns), so the answer to the new question is
 * appended to the SAME conversation and `/chat` never navigates away: the
 * measurement is taken on the route under test. `/chat/conv-mock-001` loads the
 * same mocked conversation by id, so its answer does not navigate either.
 */

import { test, expect, type Page } from "@playwright/test";
import { loginAs } from "./helpers/auth";
import { mockConversationEndpoints, mockQueryEndpoint } from "./fixtures/mock-backend";

const LONG_PARAGRAPH =
  "Un acorde es la combinacion de tres o mas notas que suenan a la vez, y su " +
  "funcion depende de la tonalidad en la que aparece y de las notas que lo rodean. ";

function longAnswer(label: string): string {
  return `${label}. ${LONG_PARAGRAPH.repeat(12)}`;
}

const TURNS = Array.from({ length: 5 }, (_, index) => ({
  id: `turn-${index + 1}`,
  hidden: false as const,
  feedback: null,
  turn_index: index,
  question: `Pregunta larga numero ${index + 1}`,
  answer: longAnswer(`Respuesta previa ${index + 1}`),
  confidence: 0.8,
  retrieval_agreement: null,
  sources: [],
  usage: null,
  created_at: new Date(Date.UTC(2026, 8, 20, 10, index)).toISOString(),
}));

const LAST_ANSWER_MARK = "Respuesta final del chat";

/**
 * Waits until no scroller is still moving: smooth scrolling is asynchronous,
 * and measuring mid-animation would read a position the user never rests on.
 * Reads the `<main>` AND every element that scrolls, so the wait does not
 * depend on the transcript's testid existing.
 */
async function waitForScrollToSettle(page: Page): Promise<void> {
  let previous = "";
  let stableReads = 0;
  for (let attempt = 0; attempt < 60 && stableReads < 3; attempt++) {
    const snapshot = await page.evaluate(() =>
      Array.from(document.querySelectorAll("*"))
        .filter((element) => element.scrollTop > 0 || element.scrollHeight > element.clientHeight)
        .map((element) => `${element.tagName}:${element.scrollTop}`)
        .join("|")
    );
    stableReads = snapshot === previous ? stableReads + 1 : 0;
    previous = snapshot;
    await page.waitForTimeout(150);
  }
}

/**
 * The geometric contract, measured on one chat route. Both routes mount the
 * same `ChatPanel` inside the same bounded page layout, so the same four facts
 * must hold on each: the document and the shell `<main>` neither overflow nor
 * move, the transcript is the one that scrolls, and the composer stays out of it.
 */
async function expectASingleScroller(page: Page, route: string): Promise<void> {
  await page.goto(route);
  await expect(page).toHaveURL(route, { timeout: 30000 });

  // hide-chat-collection-selector: chat renders no collection control any more, so there is nothing to select; the composer below is the anchor.

  // The resumed history is on screen before the new question.
  await expect(page.getByText("Pregunta larga numero 5")).toBeVisible({ timeout: 15000 });

  const input = page.getByPlaceholder("Escribí tu pregunta...");
  await expect(input).toBeEnabled();
  await input.fill("Ultima pregunta");
  const answered = page.waitForResponse(
    (resp) => resp.url().includes("/query") && resp.status() === 200,
    { timeout: 20000 }
  );
  await input.press("Enter");
  await answered;
  await expect(page.getByText(LAST_ANSWER_MARK, { exact: false })).toBeAttached({
    timeout: 10000,
  });
  await waitForScrollToSettle(page);

  // Still on the route under test: the answer joined the resumed
  // conversation, it did not adopt a new one.
  await expect(page).toHaveURL(route);

  // 1. The DOCUMENT neither overflows nor moved. This is the half that was
  //    red against the old tree, measured: the composer's `sr-only` label is
  //    `position: absolute` with no positioned ancestor, so it escaped the
  //    old scroll wrapper and stretched the document to the transcript's full
  //    height (2934px in a 720px window). `scrollIntoView` then scrolled the
  //    DOCUMENT (642px), not `<main>` — "the page goes down".
  const documentBox = await page.evaluate(() => {
    const root = document.scrollingElement as HTMLElement;
    return {
      scrollHeight: root.scrollHeight,
      clientHeight: root.clientHeight,
      scrollY: window.scrollY,
    };
  });
  expect(documentBox.scrollHeight, "the document overflows").toBeLessThanOrEqual(
    documentBox.clientHeight
  );
  expect(documentBox.scrollY, "the document moved").toBe(0);

  // 2. The shell's `<main>` neither overflows nor moved. Neither chat route nests any
  //    other `<main>`, so the first one is the shell's. (Green against the
  //    old tree too: it is the spec's statement, kept as a regression net.)
  const main = await page
    .locator("main")
    .first()
    .evaluate((element) => ({
      scrollHeight: element.scrollHeight,
      clientHeight: element.clientHeight,
      scrollTop: element.scrollTop,
    }));
  expect(main.scrollHeight, "the shell <main> overflows").toBeLessThanOrEqual(main.clientHeight);
  expect(main.scrollTop, "the shell <main> moved").toBe(0);

  // 3. The transcript is the one that scrolls, and it rests at its end.
  const transcript = await page.getByTestId("chat-transcript").evaluate((element) => ({
    scrollHeight: element.scrollHeight,
    clientHeight: element.clientHeight,
    scrollTop: element.scrollTop,
  }));
  expect(transcript.scrollHeight).toBeGreaterThan(transcript.clientHeight);
  expect(
    transcript.scrollTop + transcript.clientHeight,
    "the transcript is not at its end"
  ).toBeGreaterThanOrEqual(transcript.scrollHeight - 2);

  // 4. The composer is on screen, below the transcript and outside it.
  await expect(input).toBeInViewport();
  const composerInsideTranscript = await page
    .getByTestId("chat-transcript")
    .evaluate((element, placeholder) => {
      const field = document.querySelector(`[placeholder="${placeholder}"]`);
      return field !== null && element.contains(field);
    }, "Escribí tu pregunta...");
  expect(composerInsideTranscript).toBe(false);
}

test.describe("chat single scroller", () => {
  test.use({ viewport: { width: 1280, height: 720 } });

  test.beforeEach(async ({ page }) => {
    await loginAs(page, { role: "analyst", projectId: "proj-1" });
    // Registered after `loginAs`: Playwright matches the last-registered
    // handler first, so these turns win over the empty default.
    await mockConversationEndpoints(page, {
      conversations: [
        {
          id: "conv-mock-001",
          title: "Conversación larga",
          updated_at: new Date().toISOString(),
          message_count: TURNS.length,
          project_id: null,
          scope_kind: "general",
          scope_entries: [],
          access_state: "ok",
        },
      ],
      title: "Conversación larga",
      turns: TURNS,
    });
    await mockQueryEndpoint(page, {
      answer: longAnswer(LAST_ANSWER_MARK),
      sources: [],
      conversation_id: "conv-mock-001",
      message_id: "msg-final",
    });
  });

  test("test_chat_has_a_single_scroller_and_the_main_never_moves", async ({ page }) => {
    await expectASingleScroller(page, "/chat");
  });

  // ledger RELIABILITY-004: `/chat/[conversationId]` mirrors the layout of
  // `/chat` verbatim (root `overflow-hidden`, a `flex-1 min-h-0` wrapper that
  // does not scroll) and had no test of its own. The mocked conversation loads
  // by id and the answer carries the same id, so the route does not change.
  test("test_chat_conversation_route_has_a_single_scroller_and_the_main_never_moves", async ({
    page,
  }) => {
    await expectASingleScroller(page, "/chat/conv-mock-001");
  });
});
