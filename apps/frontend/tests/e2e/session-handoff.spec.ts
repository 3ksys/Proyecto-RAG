/**
 * session-handoff.spec.ts — two pages of ONE browser context share the session.
 *
 * Spec (frontend-e2e delta, sesion-multipestana-y-proyectos-admin):
 *   una-pestana-nueva-entra-con-la-sesion-de-otra-del-mismo-contexto
 *     - pestana_nueva_entra_con_la_sesion_de_otra_pestana
 *     - logout_en_una_pestana_cierra_las_demas
 * Spec (frontend-auth delta): logout-limpia-token-y-revoca-sesion — the notice leaves always
 *     - abrir_logout_en_otra_pestana_cierra_las_demas
 *
 * Page A is seeded with `loginAs`, whose `page.addInitScript` is PER PAGE: page B, opened
 * in the same context, starts with an empty sessionStorage and no token of its own. The
 * only way B can enter a protected route is the `BroadcastChannel` handoff
 * (`lib/auth/sessionHandoff.ts`), which is what this file proves end to end.
 *
 * It is also the FIRST real measurement of the handoff latency against
 * `HANDOFF_WAIT_MS = 400`, which the design declares a hypothesis. An init script in B
 * timestamps the moment B POSTS its `session-request` (by wrapping
 * `BroadcastChannel.prototype.postMessage`, because the 400 ms timer starts right there)
 * and the moment a listener channel in B RECEIVES the `session-offer`. The difference is
 * attached as an annotation and printed, so the number survives in the report.
 *
 * Timestamping the request on RECEIPT by the listener instead was tried first and read
 * 0.0 ms: while B is busy hydrating, the echo of its own request and A's offer queue up
 * as two tasks and are dispatched back to back, so receipt-to-receipt measures nothing.
 *
 * The backend is mocked per page (`fixtures/mock-backend.ts`): B gets the same `GET /me`
 * stubs as A, because adopting a token runs `setSession`, which calls `GET /me`.
 */

import { test, expect, type BrowserContext, type Page } from "@playwright/test";
import { loginAs, SESSION_STORAGE_KEY } from "./helpers/auth";
import {
  mockCollectionsEndpoint,
  mockConversationEndpoints,
  mockMeEndpoint,
} from "./fixtures/mock-backend";

const HANDOFF_CHANNEL_NAME = "mobeats_kb.session";

/** Opens page B in `context` with backend mocks but NO token, and the latency probe. */
async function openTokenlessPage(context: BrowserContext): Promise<{ page: Page; visited: string[] }> {
  const page = await context.newPage();
  await mockMeEndpoint(page, "analyst");
  await mockCollectionsEndpoint(page);
  await mockConversationEndpoints(page);

  await page.addInitScript((channelName: string) => {
    const marks: { requestAt?: number; offerAt?: number } = {};
    (window as unknown as { __handoffMarks: typeof marks }).__handoffMarks = marks;
    const post = BroadcastChannel.prototype.postMessage;
    BroadcastChannel.prototype.postMessage = function (this: BroadcastChannel, message: unknown) {
      const type = (message as { type?: string } | null)?.type;
      if (type === "session-request" && marks.requestAt === undefined) {
        marks.requestAt = performance.now();
      }
      return post.call(this, message);
    };
    const probe = new BroadcastChannel(channelName);
    probe.onmessage = (event: MessageEvent) => {
      const message = event.data as { type?: string };
      if (message?.type === "session-offer" && marks.offerAt === undefined) {
        marks.offerAt = performance.now();
      }
    };
  }, HANDOFF_CHANNEL_NAME);

  // Every URL the main frame lands on, client-side replaces included, so a bounce
  // through /login is visible even if B came back afterwards.
  const visited: string[] = [];
  page.on("framenavigated", (frame) => {
    if (frame === page.mainFrame()) visited.push(frame.url());
  });

  return { page, visited };
}

async function localStorageKeys(page: Page): Promise<string[]> {
  return page.evaluate(() => Object.keys(localStorage));
}

test.describe("session handoff between pages of one context", () => {
  test("pestana_nueva_entra_con_la_sesion_de_otra_pestana", async ({ context, page: pageA }) => {
    await loginAs(pageA, { role: "analyst" });
    await pageA.goto("/chat");
    await expect(pageA).toHaveURL("/chat", { timeout: 10000 });
    await pageA.waitForFunction(
      () => (window as any).__authStore?.getState().status === "authed",
      undefined,
      { timeout: 10000 }
    );

    const { page: pageB, visited } = await openTokenlessPage(context);
    await pageB.goto("/chat");

    await pageB.waitForFunction(
      () => (window as any).__authStore?.getState().status === "authed",
      undefined,
      { timeout: 10000 }
    );
    await expect(pageB).toHaveURL("/chat");
    // Hold past the handoff wait: a late redirect would show up here.
    await pageB.waitForTimeout(1000);
    await expect(pageB).toHaveURL("/chat");
    expect(visited.filter((url) => new URL(url).pathname === "/login")).toEqual([]);

    // B adopted A's token (the handoff), not one of its own.
    const tokenA = await pageA.evaluate((key) => sessionStorage.getItem(key), SESSION_STORAGE_KEY);
    const tokenB = await pageB.evaluate((key) => sessionStorage.getItem(key), SESSION_STORAGE_KEY);
    expect(tokenA).toBeTruthy();
    expect(tokenB).toBe(tokenA);

    // Never localStorage, on either page.
    for (const keys of [await localStorageKeys(pageA), await localStorageKeys(pageB)]) {
      expect(keys.some((k) => k.includes("token") || k.includes("mobeats") || k.includes("oidc"))).toBe(false);
    }

    const marks = await pageB.evaluate(
      () => (window as unknown as { __handoffMarks: { requestAt?: number; offerAt?: number } }).__handoffMarks
    );
    expect(marks.requestAt).toBeDefined();
    expect(marks.offerAt).toBeDefined();
    const latencyMs = (marks.offerAt as number) - (marks.requestAt as number);
    test.info().annotations.push({
      type: "handoff-latency-ms",
      description: latencyMs.toFixed(1),
    });
    console.log(`[e2e] session handoff latency: ${latencyMs.toFixed(1)} ms (HANDOFF_WAIT_MS = 400)`);
  });

  test("logout_en_una_pestana_cierra_las_demas", async ({ context, page: pageA }) => {
    await loginAs(pageA, { role: "analyst" });
    // `logout()` starts DELETE /auth/session; answer it so the run does not depend on an
    // unroutable host failing fast.
    await pageA.route("**/auth/session", async (route, request) => {
      if (request.method() === "DELETE") await route.fulfill({ status: 204 });
      else await route.continue();
    });
    await pageA.goto("/chat");
    await expect(pageA).toHaveURL("/chat", { timeout: 10000 });

    const { page: pageB } = await openTokenlessPage(context);
    await pageB.goto("/chat");
    await pageB.waitForFunction(
      () => (window as any).__authStore?.getState().status === "authed",
      undefined,
      { timeout: 10000 }
    );
    await expect(pageB).toHaveURL("/chat");

    await pageA.bringToFront();
    await pageA.getByRole("button", { name: "Abrir menú de usuario" }).click();
    await pageA.getByRole("menuitem", { name: /cerrar sesión/i }).click();

    await expect(pageA).toHaveURL("/login", { timeout: 10000 });
    await expect(pageB).toHaveURL("/login", { timeout: 10000 });
    expect(
      await pageB.evaluate((key) => sessionStorage.getItem(key), SESSION_STORAGE_KEY)
    ).toBeNull();
  });

  // A full-page load of /logout runs `logout()` from the page's mount effect, which React
  // runs BEFORE the effect of its parent `Providers` that starts the handoff. The notice
  // used to be dropped there (no channel yet); it now leaves on a one-shot channel.
  test("abrir_logout_en_otra_pestana_cierra_las_demas", async ({ context, page: pageA }) => {
    await loginAs(pageA, { role: "analyst" });
    await pageA.goto("/chat");
    await expect(pageA).toHaveURL("/chat", { timeout: 10000 });
    await pageA.waitForFunction(
      () => (window as any).__authStore?.getState().status === "authed",
      undefined,
      { timeout: 10000 }
    );

    // Page B has no token of its own: there is nothing to revoke (design V11), only the
    // notice to send.
    const { page: pageB } = await openTokenlessPage(context);
    await pageB.goto("/logout");
    await expect(pageB).toHaveURL("/login", { timeout: 10000 });

    await expect(pageA).toHaveURL("/login", { timeout: 10000 });
    expect(
      await pageA.evaluate((key) => sessionStorage.getItem(key), SESSION_STORAGE_KEY)
    ).toBeNull();
  });
});
