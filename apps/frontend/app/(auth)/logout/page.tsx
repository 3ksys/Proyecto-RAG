"use client";

import { useEffect } from "react";
import { logout } from "@/lib/auth/oidc";

/**
 * Logout page — clears auth state and redirects to Keycloak SLO.
 * Design §2: logout() calls authStore.clear() then signoutRedirect() (SLO).
 */
export default function LogoutPage() {
  useEffect(() => {
    logout();
  }, []);

  return (
    <main className="flex min-h-screen items-center justify-center">
      <p>Logging out...</p>
    </main>
  );
}
