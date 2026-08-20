/**
 * viewer-flow.spec.ts — E2E tests for viewer role flows.
 *
 * Spec: rbac-viewer-no-ve-control-alta-source
 *
 * Tests:
 *   - viewer_accede_sources_page_pero_no_ve_form
 *   - viewer_puede_preguntar_y_ver_respuesta
 *
 * Strategy: programmatic login via page.addInitScript (sessionStorage injection)
 * + page.route for backend mock. No real Keycloak required.
 *
 * NOTE: the previous test `viewer_no_ve_control_alta_source` (navigating to /chat and
 * asserting add-source-btn is absent) was removed because /chat never renders that
 * control regardless of role — the assertion was a no-op that passed for everyone and
 * did not genuinely test RBAC. The real RBAC coverage is in
 * `viewer_accede_sources_page_pero_no_ve_form` (navigates to /sources where useCan
 * actually controls the form/button visibility).
 */

import { test, expect } from "@playwright/test";
import { loginAs } from "./helpers/auth";
import { mockQueryEndpoint } from "./fixtures/mock-backend";

test.describe("viewer flow", () => {
  test.beforeEach(async ({ page }) => {
    // Inject viewer token into sessionStorage before page load
    await loginAs(page, { role: "viewer", projectId: "proj-1" });
  });

  test("viewer_accede_sources_page_pero_no_ve_form", async ({ page }) => {
    await page.goto("/sources");

    // Viewer IS authenticated — should NOT be redirected to /login
    await expect(page).toHaveURL("/sources");

    // Select the project
    await page.getByRole("combobox").selectOption("proj-1");

    // The create-source-form should NOT be visible for viewer
    await expect(page.getByTestId("create-source-form")).not.toBeVisible();

    // The add-source-btn should NOT be visible for viewer
    await expect(page.getByTestId("add-source-btn")).not.toBeVisible();
  });

  test("viewer_puede_preguntar_y_ver_respuesta", async ({ page }) => {
    // Mock backend with a response (viewer has READ permission)
    await mockQueryEndpoint(page, {
      answer: "Respuesta de prueba",
      sources: [],
      confidence: 0.0,
      status: "ok",
    });

    await page.goto("/chat", { waitUntil: "networkidle" });
    await expect(page).toHaveURL("/chat", { timeout: 20000 });

    // Wait for ProjectSelector to be populated with the viewer's projects
    const projectCombobox = page.getByRole("combobox");
    await expect(projectCombobox).toBeVisible({ timeout: 15000 });
    await projectCombobox.selectOption("proj-1");

    // Wait for ChatPanel to render (it renders after project is selected)
    const questionInput = page.getByPlaceholder("Escribí tu pregunta...");
    await expect(questionInput).toBeVisible({ timeout: 10000 });
    await questionInput.fill("pregunta de prueba");

    // Submit via keyboard (Enter key) to avoid DOM detach issues during React re-renders
    // Wait for the /query response before asserting on the answer
    const queryResponsePromise = page.waitForResponse(
      (resp) => resp.url().includes("/query") && resp.status() === 200,
      { timeout: 20000 }
    );
    await questionInput.press("Enter");
    await queryResponsePromise;

    // Viewer can see the answer (READ is allowed)
    await expect(page.getByText("Respuesta de prueba")).toBeVisible({
      timeout: 10000,
    });

    // ConfidenceBadge now lives inside the ⓘ ("Confianza y consumo") tooltip
    // (design.md Decisión 6 of `figma-support-agent-migration`, Fase 8/WU-8) — this
    // assertion has the exact same defect Decisión 6 already documented for
    // `analyst-flow.spec.ts`, just in a file that batch's own task list (8.6) did not
    // name. Fixed here too so it does not become a silent trap once the pre-existing
    // `projectIds.length > 1` combobox gate (the cause this test fails on today) is
    // eventually fixed and this line becomes reachable.
    await page.getByRole("button", { name: "Confianza y consumo" }).focus();
    await expect(page.getByTestId("confidence-badge")).toBeVisible();
    // confidence 0.0 -> Baja/red, not hidden
    await expect(page.getByTestId("confidence-badge")).toHaveAttribute(
      "data-variant",
      "low"
    );
  });
});
