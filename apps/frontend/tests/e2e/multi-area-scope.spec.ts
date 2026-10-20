/**
 * multi-area-scope.spec.ts — E2E: multi-area selection end to end, and the reset of a
 * new query by navigation INTENT (consulta-multi-area-coleccion, unit 4.11).
 *
 * Only a real browser reproduces the "Nueva consulta" defect reported twice: a `<Link>`
 * to the URL already on screen produces no navigation, so a reset hung off a route
 * change never fires. The unit tests call the draft store directly; this spec clicks
 * the real link.
 *
 * Strategy: programmatic login (helpers/auth.ts) + page.route mocks (mock-backend.ts),
 * re-registered after `loginAs` where a test needs another shape (Playwright matches
 * the LAST-registered handler first).
 *
 * Spec: frontend-e2e §e2e-seleccion-multiple-y-reinicio-de-nueva-consulta
 */

import { test, expect, type Page, type Request } from "@playwright/test";
import { loginAs } from "./helpers/auth";
import {
  mockConversationEndpoints,
  mockMeEndpoint,
  mockQueryEndpoint,
} from "./fixtures/mock-backend";
import type { ConversationTurn } from "@/types/api";

const TWO_AREAS = [
  {
    area_id: "a-1",
    area_name: "Tecnología",
    sensitivities: ["publico_interno"],
    is_own_area: true,
  },
  {
    area_id: "a-2",
    area_name: "Marketing",
    sensitivities: ["publico_interno", "confidencial"],
    is_own_area: false,
  },
];

const HIDDEN_NOTICE = "Contenido no disponible con tu acceso actual";

function scopeTrigger(page: Page) {
  return page.getByRole("button", { name: /Área de consulta/ });
}

async function toggle(page: Page, name: string) {
  const listbox = page.getByRole("listbox");
  if (!(await listbox.isVisible())) await scopeTrigger(page).click();
  await listbox.getByRole("option", { name, exact: true }).click();
}

async function ask(page: Page, question: string): Promise<Request> {
  const request = page.waitForRequest(
    // The query request on either endpoint (the stream by default, streaming-e-hilo-
    // de-conversacion); the body is the same.
    (req) => req.method() === "POST" && /\/query(\/stream)?$/.test(new URL(req.url()).pathname)
  );
  // The placeholder, not the label: "Pregunta" also matches the form's own
  // "Formulario de pregunta" (same locator `analyst-flow.spec.ts` uses).
  await page.getByPlaceholder("Escribí tu pregunta...").fill(question);
  await page.getByRole("button", { name: /enviar/i }).click();
  return request;
}

function visibleTurn(n: number): ConversationTurn {
  return {
    id: `t-${n}`,
    hidden: false,
    feedback: null,
    turn_index: n,
    question: `pregunta ${n}`,
    answer: `respuesta ${n}`,
    confidence: 0.8,
    retrieval_agreement: null,
    sources: [],
    usage: null,
    created_at: new Date(Date.UTC(2026, 9, 2, 10, n)).toISOString(),
  };
}

test.describe("multi-area query scope", () => {
  test.beforeEach(async ({ page }) => {
    await loginAs(page, { role: "analyst", projectId: "proj-1" });
    await mockMeEndpoint(page, "analyst", { area_access: TWO_AREAS });
    await mockQueryEndpoint(page);
  });

  test("mixed_selection_travels_in_the_body_and_becomes_read_only", async ({ page }) => {
    // After the answer the tab canonicalizes to /chat/conv-mock-001, whose detail
    // carries the persisted selection.
    await mockConversationEndpoints(page, {
      conversations: [
        {
          id: "conv-mock-001",
          title: "Consulta mixta",
          updated_at: new Date().toISOString(),
          message_count: 1,
          project_id: null,
          scope_kind: "selection",
          scope_entries: [
            { area_id: "a-1", area_name: "Tecnología", sensitivities: null },
            { area_id: "a-2", area_name: "Marketing", sensitivities: ["confidencial"] },
          ],
          access_state: "ok",
        },
      ],
      title: "Consulta mixta",
      turns: [visibleTurn(0)],
    });

    await page.goto("/chat?new=1&scope=area&area_id=a-1");
    await expect(scopeTrigger(page)).toContainText("Tecnología", { timeout: 30000 });

    await toggle(page, "Marketing · Confidencial");
    await page.keyboard.press("Escape");
    await expect(page).toHaveURL("/chat?new=1&scope=area&area_id=a-1");

    const request = await ask(page, "¿qué cubren las dos áreas?");
    const body = request.postDataJSON() as Record<string, unknown>;
    expect(body.scope_kind).toBe("selection");
    expect(body.entries).toEqual([
      { area_id: "a-1", sensitivities: null },
      { area_id: "a-2", sensitivities: ["confidencial"] },
    ]);
    expect(body.conversation_id).toBeNull();
    for (const key of Object.keys(body)) expect(key).not.toMatch(/collection|project/);

    await expect(page).toHaveURL("/chat/conv-mock-001", { timeout: 20000 });
    await expect(scopeTrigger(page)).toContainText("Tecnología + 1");
    await scopeTrigger(page).click();
    const options = page.getByRole("listbox").getByRole("option");
    await expect(options).toHaveCount(2);
    for (const option of await options.all()) {
      await expect(option).toHaveAttribute("aria-disabled", "true");
    }
  });

  test("new_query_link_on_the_same_url_resets_the_selection", async ({ page }) => {
    await page.goto("/chat?new=1");
    await expect(scopeTrigger(page)).toContainText("Todas", { timeout: 30000 });

    await toggle(page, "Tecnología");
    await toggle(page, "Marketing");
    await page.keyboard.press("Escape");
    await expect(scopeTrigger(page)).toContainText("Tecnología + 1");

    // The sidebar's "+ Nueva consulta" points at THIS url: no route change happens.
    await page.getByRole("link", { name: /Nueva consulta/i }).click();
    await expect(page).toHaveURL("/chat?new=1");
    await expect(scopeTrigger(page)).toContainText("Todas");

    const request = await ask(page, "¿qué es un acorde?");
    const body = request.postDataJSON() as Record<string, unknown>;
    expect(body.scope_kind).toBe("general");
    expect(body).not.toHaveProperty("entries");
  });

  test("hidden_turn_renders_the_access_notice", async ({ page }) => {
    await mockConversationEndpoints(page, {
      conversationId: "c-1",
      conversations: [
        {
          id: "c-1",
          title: "Con un turno oculto",
          updated_at: new Date().toISOString(),
          message_count: 3,
          project_id: null,
          scope_kind: "general",
          scope_entries: [],
          access_state: "partial",
        },
      ],
      title: "Con un turno oculto",
      turns: [
        visibleTurn(0),
        {
          id: "t-1",
          hidden: true,
          feedback: null,
          turn_index: 1,
          question: null,
          answer: null,
          confidence: null,
          retrieval_agreement: null,
          sources: null,
          usage: null,
          created_at: new Date(Date.UTC(2026, 9, 2, 10, 1)).toISOString(),
        },
        visibleTurn(2),
      ],
    });

    await page.goto("/chat/c-1");
    await expect(page.getByText("respuesta 2")).toBeVisible({ timeout: 30000 });
    const notice = page.getByText(HIDDEN_NOTICE);
    await expect(notice).toHaveCount(1);
    await expect(notice).toBeVisible();
    await expect(page.getByText("respuesta 0")).toBeVisible();
    // In its own place, between the two visible turns.
    const order = await page.evaluate((text) => {
      const all = Array.from(document.querySelectorAll("[data-testid='chat-transcript'] *"));
      const at = (needle: string) =>
        all.findIndex((el) => el.childElementCount === 0 && el.textContent === needle);
      return [at("respuesta 0"), at(text), at("respuesta 2")];
    }, HIDDEN_NOTICE);
    expect(order[0]).toBeGreaterThanOrEqual(0);
    expect(order[0]).toBeLessThan(order[1]);
    expect(order[1]).toBeLessThan(order[2]);
    await expect(page.getByText("pregunta 1")).toHaveCount(0);
  });

  test("blocked_conversation_is_listed_with_the_unavailable_marker", async ({ page }) => {
    await mockConversationEndpoints(page, {
      conversationId: "c-blocked",
      conversations: [
        {
          id: "c-blocked",
          title: "Contrato Arcor 2025",
          updated_at: new Date().toISOString(),
          message_count: 2,
          project_id: null,
          scope_kind: "selection",
          scope_entries: [{ area_id: "a-9", area_name: "Legales", sensitivities: ["confidencial"] }],
          access_state: "blocked",
        },
      ],
      title: "Contrato Arcor 2025",
    });

    await page.goto("/");
    await expect(
      page.getByText("Contrato Arcor 2025 (Conversación no disponible)")
    ).toBeVisible({ timeout: 30000 });
    await expect(
      page.getByRole("button", { name: /Más opciones para "Contrato Arcor 2025/ })
    ).toBeVisible();
  });
});
