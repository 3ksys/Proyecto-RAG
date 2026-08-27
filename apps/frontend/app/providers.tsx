"use client";

import { NextIntlClientProvider } from "next-intl";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { useState, useEffect } from "react";
import { authStore, SESSION_STORAGE_KEY } from "@/stores/authStore";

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
 *   validates `exp` (an expired/invalid token clears -> we attempt a silent renew).
 *   NEVER touches localStorage (XSS — spec token-en-memoria-nunca-localStorage).
 * - Proactive silent-renew timer: renews ~60s before `exp` so the session does not die
 *   mid-task (spec silent-renew-antes-del-vencimiento). Cleared on unmount and whenever
 *   claims clear (covers "timer MUST be cleared on authStore.clear()").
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
