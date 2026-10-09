/**
 * chat-pinned-question-no-oscillation.spec.ts — E2E, geometric (RELIABILITY-001).
 *
 * Spec: chat-query §la-pregunta-de-cada-turno-queda-fija-mientras-se-lee-su-respuesta
 * (change `chat-shell-unificado`).
 *
 * Test:
 *   - test_a_long_pinned_question_does_not_oscillate_when_the_scroller_rests_inside_the_clamp_band
 *
 * THE DEFECT. A turn's question sticks (and is clamped to two lines) once the
 * turn's 1px sentinel leaves the transcript through its top. For a question
 * taller than two lines the clamp shrinks the row by `delta` px. Measured in
 * Chromium (2026-10-01, 1280x720, a 9-line question: 236px full, 68px clamped,
 * delta = 168): resting with the sentinel `s` px above the top, for every
 * 0 < s < delta + 2, approached from the UNSTUCK state, scroll anchoring moves
 * scrollTop by exactly -delta on clamp and +delta on unclamp, which re-exposes
 * and re-hides the sentinel: the stuck state toggles on EVERY animation frame
 * (90-91 transitions in 1500 ms) with no input at all. Approached from the stuck
 * state the same positions are stable, and s >= delta + 2 settles after one
 * transition — so the band is the whole clamp height, not a 16px sliver.
 *
 * WHY A REAL BROWSER. Scroll anchoring and IntersectionObserver geometry do not
 * exist in jsdom.
 */

import { test, expect, type Page } from "@playwright/test";
import { loginAs } from "./helpers/auth";
import { mockConversationEndpoints } from "./fixtures/mock-backend";

const LONG_PARAGRAPH =
  "Un acorde es la combinacion de tres o mas notas que suenan a la vez, y su " +
  "funcion depende de la tonalidad en la que aparece y de las notas que lo rodean. ";

const LONG_QUESTION =
  "Pregunta larga numero 2: " +
  "quiero entender en detalle como se relacionan las funciones tonales de los acordes " +
  "dentro de una progresion, por que la dominante tiende a resolver en la tonica, " +
  "que papel juega la subdominante en la preparacion de esa resolucion, como cambia " +
  "todo cuando la tonalidad es menor en lugar de mayor, y que ocurre con los acordes " +
  "prestados del modo paralelo cuando aparecen en medio de una cadencia perfecta, " +
  "ademas de como se analizan las dominantes secundarias en una cancion popular.";

const TURNS = Array.from({ length: 4 }, (_, index) => ({
  id: `turn-${index + 1}`,
  hidden: false as const,
  feedback: null,
  turn_index: index,
  question: index === 1 ? LONG_QUESTION : `Pregunta corta numero ${index + 1}`,
  answer: `Respuesta ${index + 1}. ${LONG_PARAGRAPH.repeat(40)}`,
  confidence: 0.8,
  retrieval_agreement: null,
  sources: [],
  usage: null,
  created_at: new Date(Date.UTC(2026, 9, 1, 10, index)).toISOString(),
}));

const ROUTE = "/chat/conv-osc-001";

interface Probe {
  s: number;
  transitions: number;
  scrollTopRange: number;
  endsStuck: boolean;
}

/**
 * Starts with turn 2 unstuck (its top 100px below the transcript's top), jumps
 * to "sentinel `s` px above the top" and, with no further input, samples every
 * animation frame for 1500 ms. `scrollTopRange` covers only the last 1000 ms.
 */
async function probeFromUnstuck(page: Page, s: number): Promise<Probe> {
  return page.evaluate(async (offset) => {
    const scroller = document.querySelector("[data-testid='chat-transcript']") as HTMLElement;
    const turn = Array.from(document.querySelectorAll("[data-testid='transcript-turn']")).find(
      (element) => element.textContent?.includes("Pregunta larga numero 2")
    ) as HTMLElement;
    // Stuck = the turn's pinned overlay shows its bar's control (the in-flow
    // question row never changes, so it cannot be the marker).
    const isStuck = () =>
      turn.querySelector("[data-testid='transcript-turn-pinned'] button") !== null;
    const turnTop = () =>
      scroller.scrollTop +
      (turn.getBoundingClientRect().top - scroller.getBoundingClientRect().top);
    const nextFrame = () => new Promise<number>((resolve) => requestAnimationFrame(resolve));

    scroller.scrollTop = turnTop() - 100;
    await new Promise((resolve) => setTimeout(resolve, 300));
    if (isStuck()) throw new Error("precondition: turn 2 must start unstuck");

    scroller.scrollTop = turnTop() + offset;
    let previous = isStuck();
    let transitions = 0;
    let min = Number.POSITIVE_INFINITY;
    let max = Number.NEGATIVE_INFINITY;
    const start = performance.now();
    while (performance.now() - start < 1500) {
      await nextFrame();
      const current = isStuck();
      if (current !== previous) transitions++;
      previous = current;
      if (performance.now() - start >= 500) {
        min = Math.min(min, scroller.scrollTop);
        max = Math.max(max, scroller.scrollTop);
      }
    }
    return { s: offset, transitions, scrollTopRange: max - min, endsStuck: isStuck() };
  }, s);
}

test.describe("chat pinned question — no oscillation", () => {
  test.use({ viewport: { width: 1280, height: 720 } });

  test.beforeEach(async ({ page }) => {
    await loginAs(page, { role: "analyst", projectId: "proj-1" });
    await mockConversationEndpoints(page, {
      conversationId: "conv-osc-001",
      conversations: [
        {
          id: "conv-osc-001",
          title: "Oscilacion",
          updated_at: new Date().toISOString(),
          message_count: TURNS.length,
          project_id: null,
          scope_kind: "general",
          scope_entries: [],
          access_state: "ok",
        },
      ],
      title: "Oscilacion",
      turns: TURNS,
    });
    await page.goto(ROUTE);
    await expect(page).toHaveURL(ROUTE, { timeout: 30000 });
    await expect(page.getByText("Pregunta corta numero 4")).toBeVisible({ timeout: 15000 });
    await page.waitForTimeout(1500);
  });

  test("test_a_long_pinned_question_does_not_oscillate_when_the_scroller_rests_inside_the_clamp_band", async ({
    page,
  }) => {
    // Anti-vacuity: the question really is taller than its clamp, by more than
    // the positions probed below — otherwise there is no band to rest in.
    // Measured UNSTUCK (the history load leaves the transcript at its end, where
    // turn 2 is stuck and already clamped).
    const delta = await page.evaluate(async () => {
      const scroller = document.querySelector("[data-testid='chat-transcript']") as HTMLElement;
      const turn = Array.from(document.querySelectorAll("[data-testid='transcript-turn']")).find(
        (element) => element.textContent?.includes("Pregunta larga numero 2")
      ) as HTMLElement;
      scroller.scrollTop =
        scroller.scrollTop +
        (turn.getBoundingClientRect().top - scroller.getBoundingClientRect().top) -
        100;
      await new Promise((resolve) => setTimeout(resolve, 300));
      const bubble = turn.querySelector("[data-testid='transcript-turn-question']")
        ?.firstElementChild as HTMLElement;
      const lineHeight = parseFloat(getComputedStyle(bubble).lineHeight);
      return bubble.getBoundingClientRect().height - 2 * lineHeight;
    });
    expect(delta).toBeGreaterThan(120);

    // Low, middle and the refuter's narrow band (delta-16 < s < delta).
    for (const s of [8, 60, Math.round(delta) - 8]) {
      const probe = await probeFromUnstuck(page, s);
      // At most ONE transition (unstuck -> stuck, or none), and the scroller is
      // still once it has settled. A single anchoring adjustment right after the
      // jump is legitimate, so the stillness window skips the first 500 ms.
      expect(probe.transitions, `stuck-state transitions at s=${s}`).toBeLessThanOrEqual(1);
      expect(probe.scrollTopRange, `scrollTop range at s=${s}`).toBeLessThanOrEqual(1);
      // Anti-vacuity: the sentinel IS above the top, so the turn ends stuck —
      // a marker that never matched would report zero transitions too.
      expect(probe.endsStuck, `ends stuck at s=${s}`).toBe(true);
    }

    // Anti-vacuity of the clamp: the pinned control really is two lines while
    // the in-flow bubble shows the whole question.
    const heights = await page.evaluate(() => {
      const turn = Array.from(document.querySelectorAll("[data-testid='transcript-turn']")).find(
        (element) => element.textContent?.includes("Pregunta larga numero 2")
      ) as HTMLElement;
      const pinned = turn.querySelector("[data-testid='transcript-turn-pinned'] button");
      const inFlow = turn.querySelector("[data-testid='transcript-turn-question']")
        ?.firstElementChild as HTMLElement;
      return {
        pinned: pinned?.getBoundingClientRect().height ?? 0,
        inFlow: inFlow.getBoundingClientRect().height,
      };
    });
    expect(heights.pinned).toBeGreaterThan(0);
    expect(heights.inFlow - heights.pinned).toBeGreaterThan(120);
  });
});
