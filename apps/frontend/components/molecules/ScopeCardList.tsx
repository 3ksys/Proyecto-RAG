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
 * rebrand-tekiio-ui (frontend-home §home-contrato-visual-del-rebrand): a 3-column grid
 * (400px columns, gap 32 on desktop) in which `General` spans the whole row. Only
 * `General` gets an icon tile and a description; área cards are a single horizontal row
 * (title + arrow), so their description is not passed down.
 *
 * Spec requirement: home-cards-son-general-y-una-por-area,
 * area-card-navigates-to-chat-with-scope-preselected, home-contrato-visual-del-rebrand
 */

import { Search } from "lucide-react";
import { ModuleCard } from "@/components/molecules/ModuleCard";

export interface ScopeCard {
  id: string;
  kind: "general" | "area";
  label: string;
  description: string;
  href: string;
  /** "Tu área" on exactly the subject's own área card, otherwise absent. */
  badge?: string;
  /** Activation, before the navigation (the home starts a new query draft here). */
  onActivate?: () => void;
}

interface ScopeCardListProps {
  cards: ScopeCard[];
}

export function ScopeCardList({ cards }: ScopeCardListProps) {
  return (
    <div className="grid w-full max-w-[1264px] grid-cols-1 gap-8 sm:grid-cols-2 lg:grid-cols-3">
      {cards.map((card) =>
        card.kind === "general" ? (
          <ModuleCard
            key={card.id}
            variant="general"
            label={card.label}
            description={card.description}
            href={card.href}
            onClick={card.onActivate}
            icon={<Search className="h-6 w-6" aria-hidden="true" />}
            className="col-span-full"
          />
        ) : (
          <ModuleCard
            key={card.id}
            variant="area"
            label={card.label}
            href={card.href}
            onClick={card.onActivate}
            badge={card.badge}
          />
        )
      )}
    </div>
  );
}
