/**
 * viewer-flow.spec.ts — E2E tests for viewer role flows.
 *
 * Spec: rbac-viewer-no-ve-control-alta-source
 *
 * Tests:
 *   - viewer_en_sources_ve_acceso_denegado_sin_alta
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
 * ("The real RBAC coverage is in `viewer_accede_sources_page_pero_no_ve_form` [since
 * replaced by `viewer_en_sources_ve_acceso_denegado_sin_alta`], which navigates to
 * /sources where useCan actually controls the form/button visibility").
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

  // admin-acceso-completo-y-shell: `/sources` is only the ADMIN SUBJECT's. The viewer
  // is a Área+Nivel member, so it no longer "accedes the page without the form": it
  // sees, INSIDE the shell and without a redirect, the access-denied notice of
  // `AdminSubjectGate`, and no table, selector or "Nueva fuente". This test REPLACES
  // `viewer_accede_sources_page_pero_no_ve_form`, whose name and body asserted that the
  // viewer reaches the page (`frontend-e2e §rbac-viewer-no-ve-control-alta-source`).
  // The history below is kept because it explains why the assertion is by role and
  // name, which still holds.
  //
  // REACTIVATED (fix/e2e-mock-me-endpoint). Was SUSPENDED (`test.fixme`, lote 7
  // del archivado, `sources-management`) for TWO blockers, both now CLOSED:
  //
  // 1. "The live affordance — the '+ Nueva fuente' button in
  //    `components/molecules/SourcesFilterBar.tsx` — was rendered UNCONDITIONALLY:
  //    neither the page, nor the filter bar, nor `NewAreaSourceModal` consulted
  //    `useCan`. The gate stayed underneath `CreateSourceForm.tsx`, a component no
  //    production screen mounts." CLOSED in the same commit as this reactivation:
  //    `SourcesFilterBar` now takes a required `canCreateSource` prop, and
  //    `sources/page.tsx`'s `SourcesPageContent` (the container) resolves it via
  //    `useCan("gestionar_fuentes_propias")` and passes it down — same
  //    container/presentational split `CreateSourceForm.tsx` already used for the
  //    same permission.
  // 2. "`tests/e2e/helpers/auth.ts` mocks the JWT by ROLE and does not mock the
  //    `GET /me` that resolves named permissions." CLOSED on this branch:
  //    `loginAs` now calls `mockMeEndpoint(page, options.role)`
  //    (`fixtures/mock-backend.ts`), and the `viewer` fixture there
  //    (`ME_RESPONSES.viewer`) deliberately grants an empty
  //    `platform_permissions` — no `gestionar_fuentes_propias`.
  //
  // NOT A SECURITY HOLE even while this was suspended, and the distinction still
  // matters: the backend already enforced the same named permission on
  // `POST /collections/{id}/sources`
  // (`api/routers/sources.py` — `require("gestionar_fuentes_propias")`). What was
  // missing was the UI affordance gate, which the spec
  // (`alta-de-fuente-gateada-por-permiso-nombrado`) calls the primary contract and
  // the 403 "defensa adicional".
  //
  // Asserted by ROLE AND NAME, never a testid — a testid's disappearance is
  // indistinguishable from the control never being mounted at all, which is
  // exactly the shape of the old no-op this test used to be.
  test("viewer_en_sources_ve_acceso_denegado_sin_alta", async ({ page }) => {
    await page.goto("/sources");

    // Viewer IS authenticated — the page loads inside the shell, no redirect.
    await expect(page).toHaveURL("/sources");

    // The access-denied notice is the POSITIVE anchor: asserting only absences
    // would pass on a page that never rendered at all.
    // By TEXT, not `getByRole("alert")`: Next's route announcer also carries
    // `role="alert"`, so the role alone is ambiguous.
    await expect(page.getByText("No tenés permisos para ver esta sección")).toBeVisible();

    // No table, no collection selector, no "Nueva fuente".
    await expect(page.getByRole("table")).toHaveCount(0);
    await expect(page.getByRole("combobox")).toHaveCount(0);
    await expect(page.getByRole("button", { name: "Nueva fuente" })).toHaveCount(0);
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
