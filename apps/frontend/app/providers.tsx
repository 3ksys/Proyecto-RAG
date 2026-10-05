"use client";

import { NextIntlClientProvider } from "next-intl";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { useState, useEffect } from "react";
import { authStore, SESSION_STORAGE_KEY } from "@/stores/authStore";
import { startSessionHandoff } from "@/lib/auth/sessionHandoff";

interface ProvidersProps {
  children: React.ReactNode;
  locale: string;
  messages: Record<string, unknown>;
  timeZone?: string;
}

/**
 * Application-level providers (client-side):
 * - NextIntlClientProvider: i18n (es/en)
 * - QueryClientProvider: TanStack Query (server-state cache)
 * - Auth rehydration: reads sessionStorage on mount (reload survival). `setSession`
 *   validates `exp`; an expired or refused token CLEARS the store and AuthGuard takes it
 *   from there. There is NO renewal attempt — see below.
 *   NEVER touches localStorage (XSS — spec token-en-memoria-nunca-localStorage).
 * - Session handoff between tabs (frontend-auth `la-sesion-se-entrega-entre-pestanas-del-mismo-origen`,
 *   design D1): a mount effect calls `startSessionHandoff()` and returns its `stop`. A tab
 *   that loads with no token asks the other tabs of the origin for theirs and waits
 *   `HANDOFF_WAIT_MS` in `authenticating` before AuthGuard may redirect to /login.
 *   Started HERE and not at import, so importing the store never opens a channel; and
 *   `Providers` mounts once per full load (SPA navigation does not remount it), so the
 *   request happens only on the initial load. Returning `stop` is what makes Strict
 *   Mode's `start → stop → start` safe. AuthGuard's effect runs BEFORE this one (child
 *   first) and sees `anon`, but its redirect is deferred one tick and re-reads the
 *   store, which by then is `authenticating` — `providers.test.tsx` pins that ordering.
 * - NO proactive renew timer, and NO silent renew (design D8). Both existed here and both
 *   are gone. `signinSilent` needs a hidden iframe and Google answers its authorize
 *   endpoint with `X-Frame-Options: DENY` (measured), so the transport does not exist —
 *   this is deleted code, not a dropped feature. The spec requirement
 *   `silent-renew-antes-del-vencimiento` is under REMOVED in the frontend-auth delta.
 *   Consequence, stated here because it is what a reader of this file needs to know: a
 *   session lasts its full TTL and then ends. A request in flight at that moment gets a
 *   401 and the person logs in again.
 *
 *   Two independent 4R lenses flagged this docstring for describing the removed
 *   mechanisms as live. Worth recording WHY the earlier grep missed it: that grep looked
 *   for the identifier `silentRenew`, and this text said "silent renew" in prose. An
 *   identifier grep cannot see prose, so it is not a substitute for reading the
 *   top-of-file docs when a mechanism is removed.
 */
export default function Providers({ children, locale, messages, timeZone }: ProvidersProps) {
  const [queryClient] = useState(
    () =>
      new QueryClient({
        defaultOptions: {
          queries: { staleTime: 60 * 1000 },
          // Moved here from the now-retired nested QueryClient in
          // app/(app)/chat/page.tsx (single-query-client-for-app).
          mutations: { retry: false },
        },
      })
  );

  // E2E test hook: expose authStore on window in test builds or dev mode.
  // This allows Playwright tests to call getState() programmatically without
  // the real OIDC flow (spec: login-programatico-por-rol).
  // Enabled when NEXT_PUBLIC_E2E_TEST=true (set by Playwright webServer env) or dev.
  useEffect(() => {
    if (
      process.env.NODE_ENV !== "production" ||
      process.env.NEXT_PUBLIC_E2E_TEST === "true"
    ) {
      // eslint-disable-next-line @typescript-eslint/no-explicit-any
      (window as any).__authStore = authStore;
    }
  }, []);

  // Session handoff between tabs — see the docstring. `stop` is the cleanup.
  useEffect(() => startSessionHandoff(), []);

  // Rehydration on mount — sessionStorage only, never localStorage.
  useEffect(() => {
    const stored = sessionStorage.getItem(SESSION_STORAGE_KEY);
    if (!stored) return;

    // The module-level eager rehydration (authStore.ts) already fired synchronously
    // on import and may already be into 'resolving' or settled by the time this
    // effect runs — this second call is idempotent (setSession always re-decodes +
    // re-validates from scratch) and exists so this effect still works in isolation
    // (e.g. under test, or if the eager call were ever removed).
    void (async () => {
      const result = await authStore.getState().setSession(stored);
      if (!result.ok) {
        // NOTHING to attempt: there is no renewal any more (design D8). setSession has
        // already cleared the store, so AuthGuard sees status 'anon' and redirects to
        // /login. Adding a second redirect here would put two things in a race to
        // navigate.
        //
        // The reason is LOGGED rather than swallowed. "It just kicked me out" with an
        // empty console is the defect this file already fixed once.
        console.warn("[auth] stored session refused on rehydration:", result);
      }
    })();
  }, []);

  // The proactive renew timer is GONE (design D8). It fired ~60s before `exp` to
  // renew silently; with no renewal mechanism there is nothing to schedule, and
  // scheduling a logout instead would end sessions EARLIER than they expire — worse
  // than letting the next request 401 and bounce through AuthGuard.
  //
  // The observable consequence, stated so nobody rediscovers it as a bug: a session
  // lasts its full TTL and then ends. A request in flight at that moment gets a 401 and
  // the person logs in again.

  return (
    <NextIntlClientProvider
      locale={locale}
      messages={messages}
      timeZone={timeZone ?? "America/Argentina/Buenos_Aires"}
    >
      <QueryClientProvider client={queryClient}>{children}</QueryClientProvider>
    </NextIntlClientProvider>
  );
}
