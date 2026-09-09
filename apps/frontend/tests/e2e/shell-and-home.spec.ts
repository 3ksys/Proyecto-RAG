/**
 * shell-and-home.spec.ts — E2E tests for the new shell + inicio landing (Fase 9, WU-9).
 *
 * Spec: frontend-e2e (delta) — shell-and-home-smoke
 * Requirements: shell-and-home-smoke
 *
 * Tests:
 *   - authenticated_user_sees_shell_and_home_on_root_route
 *   - module_card_activation_navigates_to_chat
 *
 * Strategy: programmatic login via `loginAs` (sessionStorage injection), no real
 * Keycloak/backend required — this smoke closes the gap the previous suite left,
 * where no scenario ever verified the root route "/".
 *
 * REWRITTEN against retired vocabulary (fix/e2e-mock-me-endpoint): the five-role
 * enum ("Rol: Analista") and the old módulo grid ("TUS MÓDULOS", one link per
 * module) are both gone. `roleLabel.ts` now renders the SUBJECT
 * (área — Nivel/alias), `AppSidebar.tsx` renamed the section header to
 * "CONSULTAS" (Bloque C), and `HomeClient.tsx` replaced the módulo grid with
 * one `General` card plus one card per `claims.area_access` entry
 * (home-cards-son-general-y-una-por-area). Assertions below match what the app
 * actually renders for the `analyst` fixture (`fixtures/mock-backend.ts`'s
 * `ME_RESPONSES.analyst`: area "Teoría Musical", level_number 2, alias null).
 */

import { test, expect } from "@playwright/test";
import { loginAs } from "./helpers/auth";

test.describe("shell and home — root route", () => {
  test.beforeEach(async ({ page }) => {
    await loginAs(page, { role: "analyst", projectId: "proj-1" });
  });

  // Scenario: el usuario autenticado carga / y ve el nuevo shell y el contenido de inicio
  // _Verificacion playwright:_ authenticated_user_sees_shell_and_home_on_root_route
  test("authenticated_user_sees_shell_and_home_on_root_route", async ({ page }) => {
    await page.goto("/");

    // Stays on "/" — AuthGuard lets an authed user through, "/" no longer redirects.
    await expect(page).toHaveURL("/", { timeout: 30000 });

    // navbar: the topbar's role line derives from the real claim (never a mock role).
    // roleLabel.ts composes "<area_name> — <levelDisplayName>"; the analyst fixture
    // (ME_RESPONSES.analyst) has area "Teoría Musical", level_number 2, alias null,
    // and levelDisplayName falls back to "Nivel N" when alias is null/empty.
    await expect(page.getByText("Rol: Teoría Musical — Nivel 2")).toBeVisible({
      timeout: 15000,
    });

    // sidebar-consultas: wordmark + section header ("CONSULTAS", AppSidebar.tsx
    // Bloque C — replaces the retired "TUS MÓDULOS" heading).
    await expect(page.getByRole("img", { name: "Tekiio" })).toBeVisible();
    await expect(
      page.getByRole("heading", { name: "CONSULTAS" })
    ).toBeVisible();

    // inicio greeting headline.
    await expect(page.getByText(/¡Hola,/)).toBeVisible();

    // The módulo grid is retired (HomeClient.tsx, PR6-C) — the row is now exactly
    // one General card plus one card per `claims.area_access` entry, scoped to
    // <main> (the sidebar renders unrelated labels, so an unscoped locator risks a
    // double match).
    const main = page.getByRole("main");
    const generalCard = main.getByRole("link", { name: /General/ });
    await expect(generalCard).toBeVisible();
    await expect(generalCard).toHaveAttribute("href", "/chat?new=1&scope=general");

    const areaCard = main.getByRole("link", { name: /Teoría Musical/ });
    await expect(areaCard).toBeVisible();
    await expect(areaCard).toHaveAttribute(
      "href",
      "/chat?new=1&scope=area&area_id=area-1"
    );
  });

  // Scenario: activar una scope card navega a /chat con el scope preseleccionado.
  // The old módulo grid (MODULE_REGISTRY -> ModuleCardList) is retired from `main` —
  // its only remaining consumer is the icon rail (AppSidebarClient.tsx), not the
  // home content area. Rewritten against the área scope card HomeClient.tsx now
  // renders there.
  // _Verificacion playwright:_ module_card_activation_navigates_to_chat
  // Spec requirement: area-card-navigates-to-chat-with-scope-preselected
  test("module_card_activation_navigates_to_chat", async ({ page }) => {
    await page.goto("/");
    await expect(page).toHaveURL("/", { timeout: 30000 });

    const main = page.getByRole("main");
    const areaCard = main.getByRole("link", { name: /Teoría Musical/ });
    await expect(areaCard).toBeVisible({ timeout: 15000 });

    await areaCard.click();

    await expect(page).toHaveURL("/chat?new=1&scope=area&area_id=area-1", {
      timeout: 15000,
    });
  });
});
