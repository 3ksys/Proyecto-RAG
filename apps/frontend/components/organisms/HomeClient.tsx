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
    <div className="flex flex-col gap-8 p-8">
      <GreetingHeader name={name} hasModules={modules.length > 0} />
      <ModuleCardList modules={modules} />
    </div>
  );
}
