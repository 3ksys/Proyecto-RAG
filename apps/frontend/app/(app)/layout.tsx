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
 *       └── div.flex-1.flex-col.pt-4
 *           ├── div.px-6 > AppTopBarClient  h-[54px]  <- identity (UserIdentityBlock + UserMenuClient)
 *           └── main.flex-1.overflow-y-auto.px-6 -> {children}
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
import { ToastHost } from "@/components/organisms/ToastHost";

export default function AppLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    <AuthGuard>
      <div className="flex h-screen">
        <AppSidebarClient />
        {/*
          Gutters come from the Figma frame (`1868:2726`): the navbar instance sits at
          x=24, y=16 inside the 1612-wide content area, and the region below it at x=24.
          So: 24px side gutters (`px-6`) and a 16px top inset (`pt-4`) — the topbar floats
          rather than spanning edge to edge.

          One deliberate deviation: the navbar instance is 1572 wide, which leaves 24px on
          the left but only 16px on the right, while the content region below it is
          symmetric at 24/24. That 8px asymmetry reads as a drift in the design file, not
          an intention, so both are aligned to 24px here. Revisit if a Figma measurement
          says otherwise.

          WHERE THE 24px LIVES. The side gutter is declared on the `<main>` scroller and,
          separately, on the topbar's wrapper — NOT on this container. On the container it
          pushed the scroller itself 24px inside the window, so its scrollbar floated away
          from the edge (frontend-app-shell
          §la-barra-de-scroll-del-area-de-contenido-queda-en-el-borde-de-la-ventana). Inside
          the scroller, the padding scrolls with the content and the scrollbar sits at the
          window's right edge. `<main>` is the scroller of every page EXCEPT a bounded
          one: the two chat routes fill it (`h-full min-h-0 overflow-hidden`) and scroll
          their own transcript instead, so there `<main>` never overflows (frontend-app-shell
          §la-barra-de-scroll-del-area-de-contenido-queda-en-el-borde-de-la-ventana, the
          bounded-page exception).
        */}
        {/*
          `min-w-0` on the column AND on `<main>` (chat-markdown-y-desborde,
          frontend-app-shell §el-documento-nunca-desborda-en-horizontal). This column is a
          ROW flex item, so its automatic minimum width is its min-content width: one
          unbreakable token in a page (a long filename in a chat answer, a wide table)
          raised it past the space left by the sidebar and the DOCUMENT overflowed
          sideways, clipping the sidebar (measured: 2275px in a 1280px window). Being
          `overflow-y-auto` does not exempt `<main>`: a scroll container still reports
          its content's min-content size to its flex parent.
        */}
        <div className="flex min-w-0 flex-1 flex-col pt-4">
          <div className="px-6">
            <AppTopBarClient />
          </div>
          <main className="min-w-0 flex-1 overflow-y-auto px-6">{children}</main>
        </div>
      </div>
      {/* Mounted exactly ONCE, at the shell level — identity-authz-and-areas, task
          5.9 (F.28). This is what keeps the toast from ever coexisting with
          ChatPanel's own `role="status"` elements: ChatPanel.test.tsx/
          AnswerFeedbackControls.test.tsx mount ChatPanel directly, never this
          shell (see ToastHost.tsx's own docstring). */}
      <ToastHost />
    </AuthGuard>
  );
}
