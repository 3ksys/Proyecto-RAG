/**
 * chat-pinned-question.spec.ts — E2E, geometric.
 *
 * Spec: chat-query §la-pregunta-de-cada-turno-queda-fija-mientras-se-lee-su-respuesta
 * (change `chat-shell-unificado`).
 *
 * Tests:
 *   - test_the_question_of_the_turn_being_read_is_pinned_to_the_top_of_the_transcript
 *   - test_the_pinned_bar_is_pushed_away_by_the_end_of_its_own_turn
 *   - test_clicking_the_pinned_question_returns_to_the_start_of_its_turn
 *
 * WHY A REAL BROWSER. The pinning is `position: sticky`, and whether a sticky
 * element actually sticks depends on layout — its containing block, the scroll
 * container, the heights of the turns. jsdom computes none of it, so the vitest
 * suite pins the classes and the IntersectionObserver contract and this spec
 * measures the geometry: the pinned bar's top equals the transcript's top while
 * the reader is inside its turn, the end of its own turn pushes it away, and the
 * next turn's bar takes its place.
 *
 * The pinned bar is an OVERLAY (RELIABILITY-001): it lives in an absolutely
 * positioned track spanning its turn, so it takes no in-flow space; the in-flow
 * question bubble never changes.
 */

import { test, expect, type Locator, type Page } from "@playwright/test";
import { loginAs } from "./helpers/auth";
import { mockConversationEndpoints } from "./fixtures/mock-backend";

const LONG_PARAGRAPH =
  "Un acorde es la combinacion de tres o mas notas que suenan a la vez, y su " +
  "funcion depende de la tonalidad en la que aparece y de las notas que lo rodean. ";

const TURNS = Array.from({ length: 4 }, (_, index) => ({
  id: `turn-${index + 1}`,
  hidden: false as const,
  feedback: null,
  turn_index: index,
  question: `Pregunta fijable numero ${index + 1}`,
  answer: `Respuesta ${index + 1}. ${LONG_PARAGRAPH.repeat(30)}`,
  confidence: 0.8,
  retrieval_agreement: null,
  sources: [],
  usage: null,
  created_at: new Date(Date.UTC(2026, 9, 1, 10, index)).toISOString(),
}));

const ROUTE = "/chat/conv-pin-001";

function turn(page: Page, index: number): Locator {
  return page.getByTestId("transcript-turn").filter({ hasText: `Pregunta fijable numero ${index}` });
}

function pinnedBar(page: Page, index: number): Locator {
  return turn(page, index).getByTestId("transcript-turn-pinned-bar");
}

function pinnedButton(page: Page, index: number): Locator {
  return turn(page, index).getByRole("button", {
    name: new RegExp(`^Ir al inicio de la consulta: .*Pregunta fijable numero ${index}`),
  });
}

/** Waits until the transcript's scrollTop stops changing (smooth scrolling is async). */
async function waitForTranscriptToSettle(page: Page): Promise<void> {
  const transcript = page.getByTestId("chat-transcript");
  let previous = -1;
  let stableReads = 0;
  for (let attempt = 0; attempt < 60 && stableReads < 3; attempt++) {
    const current = await transcript.evaluate((element) => element.scrollTop);
    stableReads = current === previous ? stableReads + 1 : 0;
    previous = current;
    await page.waitForTimeout(120);
  }
}

/** Scrolls the transcript (instantly) to `offset` px below the top of turn `index`. */
async function scrollIntoTurn(page: Page, index: number, offset: number): Promise<void> {
  const target = await turn(page, index).evaluate((element, extra) => {
    const scroller = element.parentElement as HTMLElement;
    const top =
      scroller.scrollTop +
      (element.getBoundingClientRect().top - scroller.getBoundingClientRect().top);
    return top + extra;
  }, offset);
  await page.getByTestId("chat-transcript").evaluate((element, top) => {
    element.scrollTo({ top, behavior: "auto" });
  }, target);
  await waitForTranscriptToSettle(page);
}

async function topOf(locator: Locator): Promise<number> {
  return locator.evaluate((element) => element.getBoundingClientRect().top);
}

async function bottomOf(locator: Locator): Promise<number> {
  return locator.evaluate((element) => element.getBoundingClientRect().bottom);
}

test.describe("chat pinned question", () => {
  test.use({ viewport: { width: 1280, height: 720 } });

  test.beforeEach(async ({ page }) => {
    await loginAs(page, { role: "analyst", projectId: "proj-1" });
    await mockConversationEndpoints(page, {
      conversationId: "conv-pin-001",
      conversations: [
        {
          id: "conv-pin-001",
          title: "Conversación fijable",
          updated_at: new Date().toISOString(),
          message_count: TURNS.length,
          project_id: null,
          scope_kind: "general",
          scope_entries: [],
          access_state: "ok",
        },
      ],
      title: "Conversación fijable",
      turns: TURNS,
    });
    await page.goto(ROUTE);
    await expect(page).toHaveURL(ROUTE, { timeout: 30000 });
    await expect(page.getByText("Pregunta fijable numero 4")).toBeVisible({ timeout: 15000 });
    // The panel auto-scrolls to the end once the history lands; let it rest.
    await waitForTranscriptToSettle(page);
  });

  test("test_the_question_of_the_turn_being_read_is_pinned_to_the_top_of_the_transcript", async ({
    page,
  }) => {
    const transcript = page.getByTestId("chat-transcript");

    // Anti-vacuity: each turn is taller than the transcript, so "inside a turn"
    // is a real position and a non-sticky bubble would have scrolled away.
    const geometry = await turn(page, 2).evaluate((element) => ({
      turnHeight: element.getBoundingClientRect().height,
      scrollerHeight: (element.parentElement as HTMLElement).clientHeight,
    }));
    expect(geometry.turnHeight).toBeGreaterThan(geometry.scrollerHeight);

    // 1. Deep inside turn 2's answer: its question sits on the transcript's top.
    await scrollIntoTurn(page, 2, 300);
    const transcriptTop = await topOf(transcript);
    expect(Math.abs((await topOf(pinnedBar(page, 2))) - transcriptTop)).toBeLessThanOrEqual(1);
    // It is the stuck form: a control named with its question, clamped (the
    // IntersectionObserver path really ran in a browser).
    const stuck = pinnedButton(page, 2);
    await expect(stuck).toBeVisible();
    await expect(stuck.locator(".line-clamp-2")).toHaveCount(1);
    // Opaque backdrop: the bar paints a real colour, never transparent, and
    // covers the full transcript width.
    const row = await pinnedBar(page, 2).evaluate((element) => ({
      background: getComputedStyle(element).backgroundColor,
      width: element.getBoundingClientRect().width,
      scrollerWidth: (element.closest("[data-testid='chat-transcript']") as HTMLElement)
        .clientWidth,
    }));
    expect(row.background).not.toBe("rgba(0, 0, 0, 0)");
    expect(row.background).not.toBe("transparent");
    expect(Math.abs(row.width - row.scrollerWidth)).toBeLessThanOrEqual(1);

    // 2. Into turn 3: ITS question takes the top, turn 2's has been pushed away.
    await scrollIntoTurn(page, 3, 300);
    const transcriptTopAgain = await topOf(transcript);
    expect(Math.abs((await topOf(pinnedBar(page, 3))) - transcriptTopAgain)).toBeLessThanOrEqual(1);
    expect(await topOf(pinnedBar(page, 2))).toBeLessThan(transcriptTopAgain - 1);
    await expect(pinnedButton(page, 3)).toBeVisible();

    // Still one scroller: the document and the shell <main> did not move.
    const documentScroll = await page.evaluate(() => window.scrollY);
    expect(documentScroll).toBe(0);
    const mainScroll = await page.locator("main").first().evaluate((element) => element.scrollTop);
    expect(mainScroll).toBe(0);
  });

  test("test_the_pinned_bar_is_pushed_away_by_the_end_of_its_own_turn", async ({ page }) => {
    // 20px of turn 2 left under the transcript's top: its bar is still the
    // stuck one, but it must end where its turn ends — never slide over the
    // start of turn 3 (a zero-height sticky box would let it overhang by its
    // own height).
    const turnHeight = await turn(page, 2).evaluate(
      (element) => element.getBoundingClientRect().height
    );
    await scrollIntoTurn(page, 2, turnHeight - 20);
    await expect(pinnedButton(page, 2)).toHaveCount(1);
    const barHeight = await pinnedBar(page, 2).evaluate(
      (element) => element.getBoundingClientRect().height
    );
    expect(barHeight).toBeGreaterThan(20);
    expect(await bottomOf(pinnedBar(page, 2))).toBeLessThanOrEqual(
      (await bottomOf(turn(page, 2))) + 1
    );
    expect(await topOf(pinnedBar(page, 2))).toBeLessThan(
      (await topOf(page.getByTestId("chat-transcript"))) - 1
    );
  });

  test("test_clicking_the_pinned_question_returns_to_the_start_of_its_turn", async ({ page }) => {
    await scrollIntoTurn(page, 2, 400);
    await pinnedButton(page, 2).click();
    await waitForTranscriptToSettle(page);

    // The turn's top is back on the transcript's top, and the pinned bar is
    // gone (the turn is no longer stuck).
    const transcriptTop = await topOf(page.getByTestId("chat-transcript"));
    expect(Math.abs((await topOf(turn(page, 2))) - transcriptTop)).toBeLessThanOrEqual(1);
    await expect(pinnedButton(page, 2)).toHaveCount(0);
    await expect(turn(page, 2)).toBeFocused();
  });
});
