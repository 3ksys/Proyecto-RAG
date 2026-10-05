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
 * Strategy: no loginAs — browser starts with no token in sessionStorage, and each test
 * gets a fresh context, so no other authenticated page can hand it a session.
 * AuthGuard must redirect unauthenticated users to /login.
 */

import { test, expect } from "@playwright/test";

test.describe("unauthenticated access", () => {
  test("ruta_protegida_sin_token_redirige_a_login", async ({ page }) => {
    // No loginAs — browser has no token
    await page.goto("/chat");

    // Should redirect to /login (AuthGuard fires router.replace('/login')) after the
    // bounded handoff wait. Exactly `/login`: the frontend has no `redirect=` parameter
    // (frontend-e2e delta, sesion-multipestana-y-proyectos-admin).
    await expect(page).toHaveURL("/login", { timeout: 10000 });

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

    // Should redirect to exactly /login — no `redirect=` query
    await expect(page).toHaveURL("/login", { timeout: 10000 });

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

  // Fase 9 (WU-9) — frontend-e2e (delta) unauthenticated-root-redirects-to-login.
  // "/" used to be a bare redirect("/chat") OUTSIDE the (app) group (unprotected by
  // construction). Since Fase 7 moved inicio to app/(app)/page.tsx, "/" is now behind
  // AuthGuard like every other protected route — this closes that coverage gap.
  // _Verificacion playwright:_ unauthenticated_root_visit_redirects_to_login
  test("unauthenticated_root_visit_redirects_to_login", async ({ page }) => {
    // No loginAs — browser has no token
    await page.goto("/");

    await expect(page).toHaveURL(/\/login/, { timeout: 10000 });
    await expect(
      page.getByRole("button", { name: /iniciar sesión|sign in|login/i })
    ).toBeVisible();
  });
});
