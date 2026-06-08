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
export default function Providers({ children, locale, messages }: ProvidersProps) {
  const [queryClient] = useState(
    () =>
      new QueryClient({
        defaultOptions: { queries: { staleTime: 60 * 1000 } },
      })
  );

  // Rehydration on mount — sessionStorage only, never localStorage.
  useEffect(() => {
    const stored = sessionStorage.getItem(SESSION_STORAGE_KEY);
    if (!stored) return;

    authStore.setState({ status: "authenticating" });
    // setSession decodes + validates required claims AND exp; clears if expired/invalid.
    authStore.getState().setSession(stored);
    if (authStore.getState().status !== "authed") {
      // The stored token was expired/invalid — attempt a silent renew (self-redirects on fail).
      silentRenew().catch(() => {
        /* silentRenew handles its own redirect to /login */
      });
    }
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
    <NextIntlClientProvider locale={locale} messages={messages}>
      <QueryClientProvider client={queryClient}>{children}</QueryClientProvider>
    </NextIntlClientProvider>
  );
}
