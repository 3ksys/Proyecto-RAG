/**
 * ScopeCardList.tsx — Pure molecule: renders one `ModuleCard` per query scope.
 *
 * REPLACES `ModuleCardList.tsx` (retired, PR6-C / Home V2). The Home rediseño
 * (Figma `1868:2726`) drops the "módulo" concept entirely: the scope row is
 * now `General` plus one card per área the subject can reach
 * (`frontend-home §home-cards-son-general-y-una-por-area`), never role-scoped
 * módulos. `HomeClient` builds the `cards` array (General always first, then
 * one per `claims.area_access` entry) — this component only renders whatever
 * it is handed, the same purity boundary `ModuleCardList` used to establish.
 *
 * NO EMPTY STATE, unlike `ModuleCardList`: `General` is unconditional (UC-A5,
 * always available, 0 chunks without error when the corpus is empty), so
 * `cards` can never legitimately be `[]` — the empty-state message that used
 * to cover a roleless session (4R finding C3) does not apply to an axis that
 * has no "no access" shape.
 *
 * Spec requirement: home-cards-son-general-y-una-por-area, module-card-navigates-to-chat
 */

import { Layers, Building2 } from "lucide-react";
import { ModuleCard } from "@/components/molecules/ModuleCard";

export interface ScopeCard {
  id: string;
  kind: "general" | "area";
  label: string;
  description: string;
  href: string;
  /** "Tu área" on exactly the subject's own área card, otherwise absent. */
  badge?: string;
}

interface ScopeCardListProps {
  cards: ScopeCard[];
}

export function ScopeCardList({ cards }: ScopeCardListProps) {
  return (
    <div className="flex flex-wrap justify-center gap-8">
      {cards.map((card) => {
        const Icon = card.kind === "general" ? Layers : Building2;
        return (
          <ModuleCard
            key={card.id}
            label={card.label}
            description={card.description}
            href={card.href}
            icon={<Icon className="h-5 w-5" aria-hidden="true" />}
            badge={card.badge}
            className="w-full sm:w-[400px]"
          />
        );
      })}
    </div>
  );
}
