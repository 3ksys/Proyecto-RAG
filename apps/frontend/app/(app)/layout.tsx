/**
 * (app)/layout.tsx — Protected routes layout (AppShell organism).
 *
 * Renders the Tekiio app shell:
 *   - NAVY top bar (#143b54 via --nav token) with TEKIIO wordmark (teal) + AppNav
 *   - AuthGuard wraps children (redirects anon users to /login)
 *
 * Design §2: AuthGuard redirects unauthenticated users to /login.
 * T1-20: navy header + TEKIIO wordmark + AppNav (Chat / Fuentes) + AuthGuard.
 *
 * AppNavClient (client component) injects usePathname into pure AppNav molecule.
 */

import AuthGuard from "@/components/organisms/AuthGuard";
import { AppNavClient } from "@/components/molecules/AppNavClient";
import { UserMenuClient } from "@/components/organisms/UserMenuClient";

export default function AppLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    <div className="min-h-screen flex flex-col bg-muted">
      {/* Navy top bar */}
      <header className="bg-nav text-nav-foreground h-14 flex items-center px-6 gap-6 shrink-0">
        {/* TEKIIO wordmark — bright teal on navy */}
        <span
          className="text-accent font-display font-bold text-xl tracking-tight select-none"
          aria-label="Tekiio"
        >
          TEKIIO
        </span>

        {/* Navigation */}
        <AppNavClient />

        {/* User menu — pushed to the right */}
        <div className="ml-auto">
          <UserMenuClient />
        </div>
      </header>

      {/* Protected content */}
      <AuthGuard>
        <main className="flex-1">{children}</main>
      </AuthGuard>
    </div>
  );
}
