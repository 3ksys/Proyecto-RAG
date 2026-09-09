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
 * did not genuinely test RBAC.
 *
 * ITS REPLACEMENT BECAME THE SAME NO-OP, and this note used to claim the opposite
 * ("The real RBAC coverage is in `viewer_accede_sources_page_pero_no_ve_form`, which
 * navigates to /sources where useCan actually controls the form/button visibility").
 * That sentence is false as of PR6 and is corrected here rather than deleted, because
 * a comment asserting coverage that does not exist is worse than no comment: it is
 * what stopped anyone from re-checking. See the suspended test below for the full
 * chain. Same defect, same file, one test later — which is the argument for asserting
 * on a control that a production page actually mounts, not on a testid.
 */

import { test, expect } from "@playwright/test";
import { loginAs } from "./helpers/auth";
import { mockQueryEndpoint } from "./fixtures/mock-backend";

test.describe("viewer flow", () => {
  test.beforeEach(async ({ page }) => {
    // Inject viewer token into sessionStorage before page load
    await loginAs(page, { role: "viewer", projectId: "proj-1" });
  });

  // SUSPENDED (lote 7 del archivado, `sources-management`). This test cannot fail,
  // and fixing it needs a production change that is deliberately out of this cycle.
  //
  // WHY IT IS A NO-OP. Both testids it asserts absent live ONLY in
  // `components/organisms/CreateSourceForm.tsx` (`:671`, `:769`). That component is
  // rendered only by `CreateSourceModal`, and `CreateSourceModal` is rendered by
  // NOBODY: `app/(app)/sources/page.tsx` mounts `NewAreaSourceModal` instead, a
  // product decision taken in PR6. So both elements are absent for EVERY user, with
  // the permission or without it, and the two assertions below pass unconditionally.
  //
  // WHY REWRITING IT AGAINST THE LIVE CONTROL WOULD FAIL — and legitimately. The
  // live affordance is the "+ Nueva fuente" button in
  // `components/molecules/SourcesFilterBar.tsx:124`, and it is rendered
  // UNCONDITIONALLY: neither the page, nor the filter bar, nor `NewAreaSourceModal`
  // consults `useCan`. The gate stayed underneath the component that stopped being
  // mounted — `CreateSourceForm.tsx:272` still calls
  // `useCan("gestionar_fuentes_propias")`, which is why that component's unit tests
  // are green. So the requirement `alta-de-fuente-gateada-por-permiso-nombrado` is
  // today satisfied ONLY by dead code, and a test asserting the button is hidden
  // would go red against a real gap rather than a broken assertion.
  //
  // NOT A SECURITY HOLE, and the distinction matters: the backend enforces the same
  // named permission on `POST /sources`
  // (`api/routers/sources.py:142`, `:634` — `require("gestionar_fuentes_propias")`).
  // A user without it gets a 403. What is missing is the UI affordance gate, which
  // the spec calls the primary contract and the 403 "defensa adicional". The lived
  // symptom is a user without the permission seeing the button, filling the form,
  // and only then being refused.
  //
  // SECOND, INDEPENDENT BLOCKER: `tests/e2e/helpers/auth.ts` mocks the JWT by ROLE
  // (`role: "viewer"`) and does not mock the `GET /me` that resolves named
  // permissions. Even with the gate in place, this test would exercise a retired
  // axis. Both blockers must lift together for it to mean anything.
  //
  // TO REVIVE: gate the "+ Nueva fuente" control on
  // `useCan("gestionar_fuentes_propias")`, switch `helpers/auth.ts` to mock `GET /me`
  // with named permissions, then assert on that button by role and name — never on a
  // testid, whose disappearance is indistinguishable from the control never being
  // mounted. That is a permission change, which this repo classifies as carril Grande
  // with a full 4R regardless of diff size, and it is expected to land with the
  // Google Drive ingestion module, which touches this same create flow.
  test.fixme("viewer_accede_sources_page_pero_no_ve_form", async ({ page }) => {
    await page.goto("/sources");

    // Viewer IS authenticated — should NOT be redirected to /login
    await expect(page).toHaveURL("/sources");

    // Select the project
    await page.getByRole("combobox").selectOption("proj-1");

    // Kept verbatim ON PURPOSE rather than rewritten: these two lines are the
    // evidence of the defect described above, and a rewritten body would hide what
    // the next reader needs to see.
    await expect(page.getByTestId("create-source-form")).not.toBeVisible();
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

    // Wait for CollectionSelector to be populated with the viewer's projects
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
