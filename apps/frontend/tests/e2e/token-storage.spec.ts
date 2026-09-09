/**
 * token-storage.spec.ts — E2E tests verifying token storage security.
 *
 * Spec: token-nunca-en-localstorage, login-programatico-por-rol
 *
 * Tests:
 *   - login_programatico_no_usa_localstorage
 *   - login_programatico_configura_claims_por_rol (viewer)
 *   - login_programatico_configura_claims_por_rol_org_admin
 *   - token_no_en_localstorage_tras_login
 *   - token_no_en_localstorage_tras_reload
 *
 * Critical security requirement (AD-B6-2): token in memory + sessionStorage ONLY.
 * NEVER in localStorage (XSS vector).
 */

import { test, expect } from "@playwright/test";
import { loginAs, SESSION_STORAGE_KEY } from "./helpers/auth";

const OIDC_TOKEN_KEY = SESSION_STORAGE_KEY; // "mobeats_kb.access_token"

test.describe("token storage security", () => {
  test("login_programatico_no_usa_localstorage", async ({ page }) => {
    await loginAs(page, { role: "analyst", projectId: "proj-1" });
    await page.goto("/chat");

    // Wait for auth to complete (authStore eager rehydration)
    await expect(page).toHaveURL("/chat", { timeout: 10000 });

    // sessionStorage MUST contain the token
    const sessionToken = await page.evaluate(
      (key: string) => sessionStorage.getItem(key),
      OIDC_TOKEN_KEY
    );
    expect(sessionToken).not.toBeNull();
    expect(sessionToken).toBeTruthy();

    // localStorage MUST NOT contain the token (any oidc-related key)
    const localStorageKeys = await page.evaluate(() => Object.keys(localStorage));
    const oidcInLocalStorage = localStorageKeys.some(
      (k) => k.includes("oidc") || k.includes("token") || k.includes("mobeats")
    );
    expect(oidcInLocalStorage).toBe(false);
  });

  // `claims.roles`/`claims.project_ids` are retired (identity-authz-and-areas,
  // PR2b) along with `role_grants` — `authStore.ts`'s `setSession` (:342-366) now
  // builds `Claims` from `GET /me` as `{sub, org_id, jti, exp, is_admin,
  // platform_permissions, admin_permissions, level, area_access, email?, name?}`,
  // no `roles` field at all. Rewritten against the SUBJECT axis, split into two
  // runs — the test name says "por rol" and one role cannot prove per-role
  // scoping.
  test("login_programatico_configura_claims_por_rol", async ({ page }) => {
    await loginAs(page, { role: "viewer", projectId: "proj-1" });
    await page.goto("/chat");

    // Wait for page to settle and __authStore to be exposed by Providers useEffect
    await expect(page).toHaveURL("/chat", { timeout: 10000 });
    await page.waitForFunction(() => !!(window as any).__authStore, { timeout: 5000 });

    // Evaluate authStore claims via the window.__authStore exposed in dev/test builds
    const claims = await page.evaluate(() => {
      // eslint-disable-next-line @typescript-eslint/no-explicit-any
      const store = (window as any).__authStore;
      if (!store) return null;
      return store.getState().claims;
    });

    expect(claims).not.toBeNull();
    expect(claims.org_id).toBe("org-test");
    // Viewer fixture (ME_RESPONSES.viewer, mock-backend.ts): not an admin, one
    // area ("Teoría Musical", level_number 1, alias null), no named permissions.
    expect(claims.sub).toBe("u-viewer");
    expect(claims.is_admin).toBe(false);
    expect(claims.level?.area_name).toBe("Teoría Musical");
    expect(claims.level?.level_number).toBe(1);
    expect(claims.platform_permissions).toEqual([]);
    expect(claims.area_access).toHaveLength(1);
  });

  test("login_programatico_configura_claims_por_rol_org_admin", async ({ page }) => {
    await loginAs(page, { role: "org_admin", projectId: "proj-1" });
    await page.goto("/chat");

    await expect(page).toHaveURL("/chat", { timeout: 10000 });
    await page.waitForFunction(() => !!(window as any).__authStore, { timeout: 5000 });

    const claims = await page.evaluate(() => {
      // eslint-disable-next-line @typescript-eslint/no-explicit-any
      const store = (window as any).__authStore;
      if (!store) return null;
      return store.getState().claims;
    });

    expect(claims).not.toBeNull();
    expect(claims.org_id).toBe("org-test");
    // Admin fixture (ME_RESPONSES.org_admin, mock-backend.ts): no Área/Nivel by
    // definition, and the two admin permissions the fixture grants.
    expect(claims.is_admin).toBe(true);
    expect(claims.admin_permissions).toContain("gestionar_usuarios");
  });

  test("token_no_en_localstorage_tras_login", async ({ page }) => {
    await loginAs(page, { role: "analyst", projectId: "proj-1" });
    await page.goto("/chat");

    // Wait for auth to settle and __authStore to be exposed by Providers useEffect
    await expect(page).toHaveURL("/chat", { timeout: 10000 });
    await page.waitForFunction(() => !!(window as any).__authStore, { timeout: 5000 });

    // Verify via window.__authStore that status is authed
    const status = await page.evaluate(() => {
      // eslint-disable-next-line @typescript-eslint/no-explicit-any
      const store = (window as any).__authStore;
      if (!store) return null;
      return store.getState().status;
    });
    expect(status).toBe("authed");

    // localStorage must NOT contain any token-related key
    const localStorageKeys = await page.evaluate(() => Object.keys(localStorage));
    const hasTokenInLocalStorage = localStorageKeys.some(
      (k) => k.includes("token") || k.includes("oidc") || k.includes("access")
    );
    expect(hasTokenInLocalStorage).toBe(false);

    // sessionStorage MUST have the token
    const sessionToken = await page.evaluate(
      (key: string) => sessionStorage.getItem(key),
      OIDC_TOKEN_KEY
    );
    expect(sessionToken).not.toBeNull();
  });

  test("token_no_en_localstorage_tras_reload", async ({ page }) => {
    await loginAs(page, { role: "analyst", projectId: "proj-1" });
    await page.goto("/chat");
    await expect(page).toHaveURL("/chat", { timeout: 10000 });

    // Reload the page
    await page.reload();

    // After reload, the auth should be rehydrated from sessionStorage
    // (Providers useEffect or authStore eager rehydration)
    await expect(page).toHaveURL("/chat", { timeout: 10000 });
    await page.waitForFunction(() => !!(window as any).__authStore, { timeout: 5000 });

    // authStore status should still be authed after reload
    const statusAfterReload = await page.evaluate(() => {
      // eslint-disable-next-line @typescript-eslint/no-explicit-any
      const store = (window as any).__authStore;
      if (!store) return null;
      return store.getState().status;
    });
    expect(statusAfterReload).toBe("authed");

    // localStorage MUST NOT contain the token after reload either
    const localStorageKeysAfterReload = await page.evaluate(() =>
      Object.keys(localStorage)
    );
    const hasTokenAfterReload = localStorageKeysAfterReload.some(
      (k) => k.includes("token") || k.includes("oidc") || k.includes("access")
    );
    expect(hasTokenAfterReload).toBe(false);
  });
});
