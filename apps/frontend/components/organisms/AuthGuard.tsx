/**
 * AuthGuard.tsx — Client component that protects routes.
 *
 * Design §2 / spec auth-guard-redirige-no-autenticados:
 * - status === 'authed' → renders children
 * - status === 'anon'   → router.replace('/login') + renders null
 * - status === 'authenticating' → renders spinner (no redirect, no content flash)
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
      router.replace("/login");
    }
  }, [status, router]);

  if (status === "authed") {
    return <>{children}</>;
  }

  // Both 'anon' and 'authenticating' show null/spinner
  // During 'anon': useEffect triggers redirect, render null to avoid content flash
  // During 'authenticating': wait for resolution without redirecting
  if (status === "authenticating") {
    return (
      <div
        className="flex min-h-screen items-center justify-center"
        data-testid="auth-spinner"
        role="status"
        aria-label="Loading"
      >
        <div className="animate-spin h-8 w-8 rounded-full border-4 border-blue-600 border-t-transparent" />
      </div>
    );
  }

  // 'anon' — redirect is fired in useEffect, render null to prevent flash
  return null;
}
