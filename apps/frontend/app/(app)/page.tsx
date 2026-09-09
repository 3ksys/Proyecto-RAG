/**
 * app/(app)/page.tsx — inicio, serves "/".
 *
 * Fase 7 (WU-7) — replaces the old `app/page.tsx` (a bare redirect to the chat route),
 * which lived OUTSIDE the `(app)` group and therefore was unprotected. Moving `inicio` here is
 * what puts "/" behind `AuthGuard` (design.md "Correcciones verificadas" / Decision 4
 * "Movimiento de ruta") — `app/page.tsx` MUST be deleted in the same unit, since both
 * files resolving to "/" is a Next.js build error, not a style choice.
 *
 * Server component — inherits the shell (`AppSidebarClient` + `AppTopBarClient`) and
 * `AuthGuard` from `app/(app)/layout.tsx`. `claims`/`activeCollectionId` live in client
 * Zustand stores, so the actual content is delegated to `HomeClient` (see its header
 * for why that file is inferred, not listed in design.md's file table).
 *
 * Spec requirement: root-route-renders-inicio
 * Design: design.md Decision 4
 */

import { HomeClient } from "@/components/organisms/HomeClient";

export default function HomePage() {
  return <HomeClient />;
}
