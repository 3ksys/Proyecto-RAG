/**
 * HomeClient.tsx — Thin client adapter for `inicio` (`/`).
 *
 * INFERRED FILE — not listed literally in design.md's "Cambios de archivos" table,
 * even though it IS required by the table's own composition diagram (Decision 4):
 *
 *   authStore.claims -> canDoAnywhere -> visibleModules -> HomeClient -> ModuleCardList -> ModuleCard
 *
 * `app/(app)/page.tsx` is a Server Component (design.md "Movimiento de ruta"), but
 * `claims`/`activeProjectId` live in client Zustand stores (`authStore`/`projectStore`)
 * — a server component cannot read them directly. This mirrors exactly the role
 * `AppSidebarClient`/`AppTopBarClient` already play for the shell: a pure organism
 * (`GreetingHeader` + `ModuleCardList`, both pure) needs its `name` and its module
 * list injected by a client adapter that reads the real stores. Recorded here (and in
 * apply-progress.md) so design.md's file table can be reconciled in a later pass.
 *
 * Lote 9 (visual-fidelity correction against Figma `1868:2726`, no behaviour change):
 * the greeting+cards block is centred both horizontally AND vertically inside the
 * region below the topbar — Figma's own geometry proves both axes are centred
 * (greeting block centre-x `782` == cards row centre-x `782` == half the inner
 * region's width `1564/2 = 782`; content spans y=175.5..542.5, centre `359` ==
 * `718/2`, half the inner region's height). `min-h-full` (not `h-full`) is
 * deliberate: it lets the block grow taller than the viewport when content overflows
 * instead of clipping the top under `justify-center` — `<main>` (the scrolling
 * ancestor, `app/(app)/layout.tsx`) stays reachable via scroll in that case. The
 * `gap-10` (40px) between greeting and cards matches Figma's own gap
 * (`335.5 - (175.5 + 120) = 40`).
 *
 * Spec requirement: home-greeting-and-module-grid, module-visibility-role-scoped
 * Design: design.md Decision 4
 */

"use client";

import { useAuth } from "@/lib/auth/useAuth";
import { getDisplayName } from "@/lib/auth/displayName";
import { MODULE_REGISTRY, visibleModules } from "@/lib/navigation/modules";
import { GreetingHeader } from "@/components/molecules/GreetingHeader";
import { ModuleCardList } from "@/components/molecules/ModuleCardList";

export function HomeClient() {
  const { claims } = useAuth();

  const name = getDisplayName(claims?.name, claims?.email, claims?.sub);
  const modules = visibleModules(MODULE_REGISTRY, claims);

  return (
    <div className="flex min-h-full flex-col items-center justify-center gap-10 p-8">
      <GreetingHeader name={name} hasModules={modules.length > 0} />
      <ModuleCardList modules={modules} />
    </div>
  );
}
