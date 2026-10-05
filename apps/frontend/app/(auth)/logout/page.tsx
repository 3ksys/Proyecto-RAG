"use client";

import { useEffect } from "react";
import { useRouter } from "next/navigation";
import { logout } from "@/lib/auth/oidc";

/**
 * Logout page — clears auth state, then returns to /login.
 *
 * This route is NOT wrapped by AuthGuard (it lives in the `(auth)` group, same as
 * /login), so unlike the "Cerrar sesión" menu item (inside the AuthGuard-wrapped app
 * shell, where clear() alone is enough — AuthGuard's own effect redirects once status
 * flips to 'anon'), this page owns its own redirect explicitly.
 *
 * logout() (see lib/auth/oidc.ts::logout) starts the server-side revoke
 * (`DELETE /auth/session`) without waiting for it, clears locally and notifies the other
 * tabs; on a full-page load of this route, before `Providers` starts the handoff, that
 * notice goes out on a one-shot channel (`sessionHandoff.ts::broadcastLogout`). For
 * every IdP except local Keycloak it does not redirect anywhere on its own, so this
 * page must. For local Keycloak, logout() awaits the bounded revoke and navigates away
 * via signoutRedirect(); router.replace here is then a harmless no-op on an
 * already-departing page.
 */
export default function LogoutPage() {
  const router = useRouter();

  useEffect(() => {
    void (async () => {
      await logout();
      router.replace("/login");
    })();
  }, [router]);

  return (
    <main className="flex min-h-screen items-center justify-center">
      <p>Logging out...</p>
    </main>
  );
}
