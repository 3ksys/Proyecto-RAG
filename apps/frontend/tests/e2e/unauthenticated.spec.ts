/**
 * unauthenticated.spec.ts — E2E tests for unauthenticated access.
 *
 * Spec: ruta-protegida-redirige-a-login-sin-token
 *
 * Tests:
 *   - ruta_protegida_sin_token_redirige_a_login
 *   - ruta_sources_sin_token_redirige_a_login
 *   - login_page_accesible_sin_autenticacion
 *
 * Strategy: no loginAs — browser starts with no token in sessionStorage.
 * AuthGuard must redirect unauthenticated users to /login.
 */

import { test, expect } from "@playwright/test";

test.describe("unauthenticated access", () => {
  test("ruta_protegida_sin_token_redirige_a_login", async ({ page }) => {
    // No loginAs — browser has no token
    await page.goto("/chat");

    // Should redirect to /login (AuthGuard fires router.replace('/login'))
    await expect(page).toHaveURL(/\/login/, { timeout: 10000 });

    // The login page should be visible (the "Iniciar sesión" button)
    await expect(
      page.getByRole("button", { name: /iniciar sesión|sign in|login/i })
    ).toBeVisible();

    // ChatPanel content should NOT be visible
    await expect(page.getByRole("main")).not.toContainText("Chat");
  });

  test("ruta_sources_sin_token_redirige_a_login", async ({ page }) => {
    // No loginAs — browser has no token
    await page.goto("/sources");

    // Should redirect to /login
    await expect(page).toHaveURL(/\/login/, { timeout: 10000 });

    // Create-source-form should NOT be visible
    await expect(page.getByTestId("create-source-form")).not.toBeVisible();
  });

  test("login_page_accesible_sin_autenticacion", async ({ page }) => {
    // No loginAs — navigate to /login directly
    await page.goto("/login");

    // Should stay on /login (no redirect loop)
    await expect(page).toHaveURL("/login");

    // The login action button should be visible
    await expect(
      page.getByRole("button", { name: /iniciar sesión|sign in|login/i })
    ).toBeVisible();
  });
});
