/**
 * AuthGuard.tsx — Client component that protects routes.
 *
 * Design §2 / spec auth-guard-redirige-no-autenticados:
 * - status === 'authed' → renders children
 * - status === 'anon'   → router.replace('/login') + renders null
 * - status === 'authenticating' → renders spinner (no redirect, no content flash)
 * - status === 'resolving' → renders spinner (no redirect, no content flash)
 *
 * identity-authz-and-areas (frontend-auth delta): 'resolving' means the JWT is valid
 * (identity proven) but GET /me is still in flight — permissions are UNKNOWN, not
 * denied. Treating it like 'anon' would redirect to /login (and flash a wrong "no
 * access") before the response even arrived; treating it like 'authed' would render
 * protected content before permissions are known. Only the spinner branch is safe.
 *
 * Used in app/(app)/layout.tsx to wrap all protected routes.
 * Architectural boundary: this component reads authStore via hook, not directly.
 */

"use client";

import { useEffect } from "react";
import { useRouter } from "next/navigation";
import { useStore } from "zustand";
import { authStore } from "@/stores/authStore";

interface AuthGuardProps {
  children: React.ReactNode;
}

export default function AuthGuard({ children }: AuthGuardProps) {
  const router = useRouter();
  const status = useStore(authStore, (s) => s.status);

  useEffect(() => {
    if (status === "anon") {
      // Defer the redirect by one tick to allow the authStore to eagerly rehydrate
      // from sessionStorage (module-level sync code) before deciding to redirect.
      // This handles the production build case where SSR renders 'anon' and the
      // client-side rehydration needs one microtask to propagate to subscribers.
      const timer = setTimeout(() => {
        if (authStore.getState().status === "anon") {
          router.replace("/login");
        }
      }, 0);
      return () => clearTimeout(timer);
    }
  }, [status, router]);

  if (status === "authed") {
    return <>{children}</>;
  }

  // Both 'anon' and 'authenticating'/'resolving' show null/spinner
  // During 'anon': useEffect triggers redirect, render null to avoid content flash
  // During 'authenticating'/'resolving': wait for resolution without redirecting
  if (status === "authenticating" || status === "resolving") {
    return (
      <div
        className="flex min-h-screen items-center justify-center"
        data-testid="auth-spinner"
        role="status"
        aria-label="Loading"
      >
        <div className="animate-spin h-8 w-8 rounded-full border-4 border-primary border-t-transparent" />
      </div>
    );
  }

  // 'anon' — redirect is fired in useEffect, render null to prevent flash
  return null;
}
