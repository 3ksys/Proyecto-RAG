/**
 * (app)/layout.tsx — Protected routes layout (AppShell organism).
 *
 * Fase 6 (WU-6) rewrite — replaces the legacy 56px navy header with the Figma shell
 * (design.md Decision 3): a 309px sidebar + a 54px topbar around every authenticated
 * route.
 *
 *   AuthGuard                              <- MOVED: now wraps chrome + content
 *   └── div.flex.h-screen
 *       ├── AppSidebarClient   w-[309px]   <- claims -> visibleModules
 *       └── div.flex-1.flex-col
 *           ├── AppTopBarClient  h-[54px]  <- identity (UserIdentityBlock + UserMenuClient)
 *           └── main.flex-1.overflow-y-auto -> {children}
 *
 * `AuthGuard` wrapping the WHOLE shell (not just `<main>`) is a deliberate threat-matrix
 * fix, not a style choice: the chrome itself renders the authenticated user's module
 * list and identity, so an anonymous visitor must never see it flash before the
 * redirect fires (design.md, "Frontera de ruta/guard";
 * `tests/unit/app/app-layout.test.tsx::test_shell_renders_nothing_when_not_authed`).
 *
 * The legacy `AppNavClient` (hardcoded [Chat, Fuentes] list) is REMOVED in this same
 * commit — superseded by the module registry consumed through `AppSidebarClient`.
 */

import AuthGuard from "@/components/organisms/AuthGuard";
import { AppSidebarClient } from "@/components/organisms/AppSidebarClient";
import { AppTopBarClient } from "@/components/organisms/AppTopBarClient";

export default function AppLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    <AuthGuard>
      <div className="flex h-screen">
        <AppSidebarClient />
        <div className="flex flex-1 flex-col">
          <AppTopBarClient />
          <main className="flex-1 overflow-y-auto">{children}</main>
        </div>
      </div>
    </AuthGuard>
  );
}
