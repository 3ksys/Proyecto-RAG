/**
 * HomeClient.tsx — Thin client adapter for `inicio` (`/`).
 *
 * PR6-C (Home V2, Figma `1868:2726`): FULL REWRITE. The row below the greeting
 * used to be a role-scoped módulo grid (`visibleModules(MODULE_REGISTRY,
 * claims)` -> `ModuleCardList`); it is now exactly one `General` card plus one
 * card per `claims.area_access` entry, badge "Tu área" on the subject's own
 * área (`is_own_area`), never on `General` or a cross-area card. The empty set
 * (a Miembro recién asignado, sin ningún acceso todavía) renders the `General`
 * card alone — never zero cards, never an error: General is always available
 * (UC-A5) and degrades to 0 chunks without error.
 *
 * `claims.area_access` is what makes this possible: until PR6-C it was read
 * ONLY inside `authStore.setSession`'s session gate and discarded — see that
 * store's history. The badge itself needs `is_own_area`, added to the
 * identity contract in this same change (`level-access-grants
 * §la-resolucion-de-accesos-viaja-en-la-respuesta-de-identidad`) — it is NOT
 * derivable from anything else: an Admin has access to every área, so "the
 * first of the set" or "the only one" both give silently wrong answers for
 * them.
 *
 * `app/(app)/page.tsx` is a Server Component (design.md "Movimiento de ruta"),
 * but `claims` lives in the client Zustand store (`authStore`) — a server
 * component cannot read it directly, so this adapter exists (same role
 * `AppSidebarClient`/`AppTopBarClient` play for the shell).
 *
 * Spec requirement: home-greeting-and-scope-cards,
 * home-cards-son-general-y-una-por-area,
 * area-card-navigates-to-chat-with-scope-preselected
 * Design: design.md Decision 4
 */

"use client";

import { useTranslations } from "next-intl";
import { useAuth } from "@/lib/auth/useAuth";
import { getDisplayName } from "@/lib/auth/displayName";
import { GreetingHeader } from "@/components/molecules/GreetingHeader";
import { ScopeCardList, type ScopeCard } from "@/components/molecules/ScopeCardList";
import { chatQueryDraftStore } from "@/stores/chatQueryDraftStore";
import { GENERAL_SCOPE, type ChatScope } from "@/lib/chat/scopeSelection";

// consulta-multi-area-coleccion D13: activating a card starts a NEW query draft on the
// card's scope, even when its URL is the one already on screen (chat-query
// §la-seleccion-de-una-consulta-nueva-se-reinicia-por-intencion-de-navegacion).
function startDraft(entry: ChatScope) {
  return () => chatQueryDraftStore.getState().startNewQuery(entry);
}

export function HomeClient() {
  const { claims } = useAuth();
  const t = useTranslations("home");

  const name = getDisplayName(claims?.name, claims?.email, claims?.sub);

  const cards: ScopeCard[] = [
    {
      id: "general",
      kind: "general",
      label: "General",
      description: "Consultá el corpus general de la organización",
      href: "/chat?new=1&scope=general",
      onActivate: startDraft(GENERAL_SCOPE),
    },
    ...(claims?.area_access ?? []).map(
      (area): ScopeCard => ({
        id: area.area_id,
        kind: "area",
        label: area.area_name,
        description: `Consultá el contenido de ${area.area_name}`,
        href: `/chat?new=1&scope=area&area_id=${area.area_id}`,
        onActivate: startDraft({ scopeKind: "area", areaId: area.area_id }),
        badge: area.is_own_area ? t("ownArea") : undefined,
      })
    ),
  ];

  return (
    <div className="flex min-h-full flex-col items-center justify-center gap-10 pb-20 pt-8">
      <GreetingHeader name={name} />
      <ScopeCardList cards={cards} />
    </div>
  );
}
