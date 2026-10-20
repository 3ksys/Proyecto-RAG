/**
 * chat-no-horizontal-overflow.spec.ts — E2E, geometric.
 *
 * Spec: frontend-app-shell §el-documento-nunca-desborda-en-horizontal and
 * chat-query §render-answer-y-sources-como-citaciones (change
 * `chat-markdown-y-desborde`).
 *
 * Test:
 *   - test_chat_answer_with_long_tokens_never_widens_the_document
 *
 * THE DEFECT. QA on the dev deploy (2026-10-01): on a conversation whose answer
 * carried long unbroken filenames, the whole page was shifted right ~95px — the
 * sidebar clipped ("o" of the wordmark), `<main>` starting at x~211 instead of
 * 309. The DOCUMENT was wider than the window.
 *
 * WHY. The shell's content column (`app/(app)/layout.tsx`, `div.flex-1.flex-col`)
 * is a ROW flex item, so its automatic minimum width is its min-content width.
 * A single unbreakable token in the answer (a filename, a long code line, a wide
 * table) raises that min-content above the space left by the 309px sidebar, the
 * column refuses to shrink, and the document overflows horizontally. `<main>`
 * being `overflow-y-auto` does not help: a scroll container still reports its
 * content's min-content size to its flex parent.
 *
 * WHY A REAL BROWSER. jsdom computes no layout (every scrollWidth is 0); the
 * vitest guards pin the classes, this measures the geometry.
 */

import { test, expect } from "@playwright/test";
import { loginAs } from "./helpers/auth";
import { mockConversationEndpoints } from "./fixtures/mock-backend";

const LONG_FILENAME = "Tekiio_-_NetSuite_AI_Connector_Service_Companion_Extended_Edition_v2_FINAL.pdf";

const ANSWER = [
  "## Técnicas de conexión",
  "",
  `Según el documento ${LONG_FILENAME} el conector se configura así [Fuente: IA-Desarrollo-Presentacion-Version-Larga-Sin-Espacios.pdf]:`,
  "",
  "- **Consultar**: revisar la ficha del servicio.",
  "- **Configurar**: aplicar el token.",
  "",
  "```",
  `const conector = crearConector({ archivo: "${LONG_FILENAME}", reintentos: 3, timeoutMs: 30000, modo: "produccion-con-auditoria-completa" });`,
  "```",
  "",
  "| Archivo | Descripción | Estado | Responsable | Última revisión |",
  "| --- | --- | --- | --- | --- |",
  `| ${LONG_FILENAME} | Guía completa del conector de NetSuite con IA | Vigente | Equipo de integraciones | 2026-09-30 |`,
].join("\n");

test.describe("chat has no horizontal overflow", () => {
  test.use({ viewport: { width: 1280, height: 720 } });

  test.beforeEach(async ({ page }) => {
    await loginAs(page, { role: "analyst", projectId: "proj-1" });
    await mockConversationEndpoints(page, {
      conversations: [
        {
          id: "conv-mock-001",
          title: "Conversación con nombres largos",
          updated_at: new Date().toISOString(),
          message_count: 1,
          project_id: null,
          scope_kind: "general",
          scope_entries: [],
          access_state: "ok",
        },
      ],
      title: "Conversación con nombres largos",
      turns: [
        {
          id: "turn-1",
          hidden: false as const,
          feedback: null,
          turn_index: 0,
          question: "Cómo conecto NetSuite",
          answer: ANSWER,
          confidence: 0.8,
          retrieval_agreement: null,
          sources: [],
          usage: null,
          created_at: new Date(Date.UTC(2026, 8, 30, 10, 0)).toISOString(),
        },
      ],
    });
  });

  test("test_chat_answer_with_long_tokens_never_widens_the_document", async ({ page }) => {
    await page.goto("/chat/conv-mock-001");
    await expect(page.getByText("Técnicas de conexión")).toBeVisible({ timeout: 15000 });

    const geometry = await page.evaluate(() => {
      const root = document.documentElement;
      const main = document.querySelector("main") as HTMLElement;
      const transcript = document.querySelector('[data-testid="chat-transcript"]') as HTMLElement;
      return {
        docScrollWidth: root.scrollWidth,
        docClientWidth: root.clientWidth,
        mainLeft: main.getBoundingClientRect().left,
        mainRight: main.getBoundingClientRect().right,
        transcriptScrollWidth: transcript.scrollWidth,
        transcriptClientWidth: transcript.clientWidth,
      };
    });

    // 1. The document is never wider than the window.
    expect(geometry.docScrollWidth, "the document overflows horizontally").toBeLessThanOrEqual(
      geometry.docClientWidth
    );
    // 2. The shell column starts after the 309px sidebar and ends inside the window.
    expect(geometry.mainLeft).toBeGreaterThanOrEqual(309);
    expect(geometry.mainRight).toBeLessThanOrEqual(geometry.docClientWidth);
    // 3. The transcript does not scroll sideways either: long filenames wrap and
    //    code/tables scroll inside their own wrapper.
    expect(
      geometry.transcriptScrollWidth,
      "the transcript overflows horizontally"
    ).toBeLessThanOrEqual(geometry.transcriptClientWidth);

    // 4. The code block and the table are reachable: they scroll in place.
    const pre = page.locator("pre").first();
    await expect(pre).toBeVisible();
    const preScrolls = await pre.evaluate((el) => el.scrollWidth > el.clientWidth);
    expect(preScrolls, "the long code line scrolls inside its own block").toBe(true);
  });
});
