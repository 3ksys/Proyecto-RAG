/**
 * ModuleCardList.tsx — Pure molecule: renders one `ModuleCard` per visible module.
 *
 * Module-visibility filtering (`visibleModules`, role-scoped, design.md Decision 4)
 * is the caller's job (`HomeClient`) — this component only renders whatever list it
 * is given, fails closed by construction, the same purity boundary `AppSidebar`
 * establishes for its own nav list.
 *
 * 4R correction transaction (finding C3): an empty `modules` array used to render
 * `null` — silently. Denying access when no module is visible is the correct,
 * intentional fail-closed behavior; rendering NOTHING to explain it was the bug. A
 * roleless/misprovisioned session hit a completely silent dead end: a greeting saying
 * "pick a module", zero cards, no message, no log — logout was the only visible
 * action. This now renders an explicit, discoverable empty state instead.
 *
 * NOTE: the empty-state copy below is functional, neutral wording — flagged as
 * pending design/product copy review, per the correction transaction's own scope note.
 *
 * Lote 9 (visual-fidelity correction against Figma `1868:2726`, no behaviour change):
 * the row is centred (`justify-center`, was left-aligned) and the gap between cards
 * moves from `gap-4` (16px) to `gap-8` (32px) — Figma's own cards row measures
 * `x=366 width=832` for two 400px cards, so `832 - 400*2 = 32`. Card width moves from
 * an ad-hoc `280px` to Figma's own `400px` at the `sm` breakpoint and up.
 *
 * Spec requirement: module-visibility-role-scoped, home-greeting-and-module-grid
 */

import { ModuleCard } from "@/components/molecules/ModuleCard";
import type { AppModule } from "@/lib/navigation/modules";

interface ModuleCardListProps {
  modules: AppModule[];
}

export function ModuleCardList({ modules }: ModuleCardListProps) {
  if (modules.length === 0) {
    return (
      <div
        role="status"
        className="rounded-lg border border-dashed border-border p-6 text-body-md text-muted-foreground"
      >
        No hay módulos disponibles para tu cuenta todavía. Si creés que esto es un
        error, contactá a un administrador para que te asigne acceso.
      </div>
    );
  }

  return (
    <div className="flex flex-wrap justify-center gap-8">
      {modules.map((mod) => {
        const Icon = mod.icon;
        return (
          <ModuleCard
            key={mod.id}
            label={mod.label}
            description={mod.description}
            href={mod.href}
            icon={<Icon className="h-5 w-5" aria-hidden="true" />}
            className="w-full sm:w-[400px]"
          />
        );
      })}
    </div>
  );
}
