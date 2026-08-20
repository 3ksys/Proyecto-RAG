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
    await expect(page.getByText("Rol: Analista")).toBeVisible({ timeout: 15000 });

    // sidebar-consultas: wordmark + section header.
    await expect(page.getByRole("img", { name: "Tekiio" })).toBeVisible();
    await expect(page.getByText("TUS MÓDULOS")).toBeVisible();

    // inicio greeting headline.
    await expect(page.getByText(/¡Hola,/)).toBeVisible();

    // Both batch #1 module cards, scoped to <main> (the sidebar renders the same
    // labels as nav links, so an unscoped locator would match twice).
    const main = page.getByRole("main");
    await expect(
      main.getByRole("link", { name: /Agente de Soporte/i })
    ).toBeVisible();
    await expect(
      main.getByRole("link", { name: /Asistente de Proyecto/i })
    ).toBeVisible();
  });

  // Scenario: activar una card de módulo navega a /chat
  // _Verificacion playwright:_ module_card_activation_navigates_to_chat
  test("module_card_activation_navigates_to_chat", async ({ page }) => {
    await page.goto("/");
    await expect(page).toHaveURL("/", { timeout: 30000 });

    const main = page.getByRole("main");
    const supportCard = main.getByRole("link", { name: /Agente de Soporte/i });
    await expect(supportCard).toBeVisible({ timeout: 15000 });

    await supportCard.click();

    await expect(page).toHaveURL("/chat", { timeout: 15000 });
  });
});
