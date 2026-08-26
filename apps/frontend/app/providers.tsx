"use client";

import { NextIntlClientProvider } from "next-intl";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { useState, useEffect } from "react";
import { authStore, SESSION_STORAGE_KEY } from "@/stores/authStore";
import { silentRenew } from "@/lib/auth/oidc";
import type { Claims } from "@/types/api";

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
        // The stored token was expired/invalid/refused — attempt a silent renew
        // (self-redirects on fail). This also fires for a settled 'no_access', which
        // is a wasted round trip (re-authing won't grant access) but not incorrect:
        // silentRenew will get a fresh token, setSession will resolve no_access again,
        // and clear() + the /login redirect still happen — just one hop later.
        silentRenew().catch(() => {
          /* silentRenew handles its own redirect to /login */
        });
      }
    })();
  }, []);

  // Proactive silent-renew timer: fire ~60s before exp. Re-schedules when claims change.
  // The cleanup clears the pending timer on unmount AND whenever claims change to null
  // (authStore.clear() -> subscriber re-schedules with no claims -> timer cleared).
  useEffect(() => {
    const RENEW_LEAD_MS = 60_000;
    let timer: ReturnType<typeof setTimeout> | undefined;

    const schedule = (claims: Claims | null) => {
      if (timer) {
        clearTimeout(timer);
        timer = undefined;
      }
      if (!claims) return;
      const delay = Math.max(0, claims.exp * 1000 - Date.now() - RENEW_LEAD_MS);
      timer = setTimeout(() => {
        silentRenew().catch(() => {
          /* self-redirects on failure */
        });
      }, delay);
    };

    schedule(authStore.getState().claims);
    const unsubscribe = authStore.subscribe((state) => schedule(state.claims));

    return () => {
      if (timer) clearTimeout(timer);
      unsubscribe();
    };
  }, []);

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
