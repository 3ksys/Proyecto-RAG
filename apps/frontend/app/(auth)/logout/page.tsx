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
 * identity-authz-and-areas §5: logout() is purely client-side for every IdP except
 * local Keycloak (see lib/auth/oidc.ts::logout docstring) — it no longer redirects
 * anywhere on its own for Google/production, so this page must. For local Keycloak,
 * logout() itself navigates away via signoutRedirect() before this line would run;
 * router.replace here is then a harmless no-op on an already-departing page.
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
