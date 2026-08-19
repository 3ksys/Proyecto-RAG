/**
 * ModuleCardList.tsx — Pure molecule: renders one `ModuleCard` per visible module.
 *
 * Module-visibility filtering (`visibleModules`, role-scoped, design.md Decision 4)
 * is the caller's job (`HomeClient`) — this component only renders whatever list it
 * is given, fails closed by construction (an empty `modules` array renders nothing),
 * the same purity boundary `AppSidebar` establishes for its own nav list.
 *
 * Spec requirement: module-visibility-role-scoped, home-greeting-and-module-grid
 */

import { ModuleCard } from "@/components/atoms/ModuleCard";
import type { AppModule } from "@/lib/navigation/modules";

interface ModuleCardListProps {
  modules: AppModule[];
}

export function ModuleCardList({ modules }: ModuleCardListProps) {
  if (modules.length === 0) return null;

  return (
    <div className="flex flex-wrap gap-4">
      {modules.map((mod) => {
        const Icon = mod.icon;
        return (
          <ModuleCard
            key={mod.id}
            label={mod.label}
            description={mod.description}
            href={mod.href}
            icon={<Icon className="h-5 w-5" aria-hidden="true" />}
            className="w-full sm:w-[280px]"
          />
        );
      })}
    </div>
  );
}
