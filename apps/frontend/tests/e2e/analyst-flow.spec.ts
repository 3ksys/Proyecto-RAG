/**
 * analyst-flow.spec.ts — E2E tests for analyst role flows.
 *
 * Spec: flujo-oidc-completo-analyst
 * Requirements: flujo-oidc-completo-analyst, boundary-arquitectonico-verificado-en-e2e
 *
 * Tests:
 *   - analyst_login_oidc_pregunta_ve_respuesta_con_fuentes_y_confidence
 *   - confidence_badge_verde_para_confidence_alto
 *   - analyst_ve_control_alta_source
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
    await queryResponsePromise1;
    await expect(
      page.getByText("Un acorde es la combinacion de tres o mas notas")
    ).toBeVisible({ timeout: 10000 });

    // Verify source_url is rendered (the link text contains the URL)
    await expect(
      page.getByRole("link", { name: /s3:\/\/mobeats-kb\/teoria-musical\.pdf/ })
    ).toBeVisible();

    // Verify chunk_index is rendered (part of the source citation link text)
    await expect(
      page.getByRole("link", { name: /#2/ })
    ).toBeVisible();

    // Verify confidence badge shows 0.82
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

    // Wait for the response and verify badge content
    const badge = page.getByTestId("confidence-badge");
    await expect(badge).toBeVisible({ timeout: 10000 });
    await expect(badge).toHaveAttribute("data-variant", "high", { timeout: 10000 });
    await expect(badge).toContainText("0.82", { timeout: 10000 });
  });

  test("analyst_ve_control_alta_source", async ({ page }) => {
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
});
