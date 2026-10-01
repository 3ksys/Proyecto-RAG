/**
 * lib/navigation/modules.ts — single module registry for the app shell.
 *
 * One registry, one selector (`visibleModules`). PR6-C (Home V2) retired its
 * SECOND consumer: `HomeClient` no longer renders a role-scoped módulo grid —
 * the row is now `General` + one card per área
 * (`frontend-home §home-cards-son-general-y-una-por-area`), an axis this
 * registry has no concept of. The remaining consumer is `AppSidebarClient`'s
 * `tipo=Agente de Soporte` icon rail (untouched by Bloque C).
 *
 * Deliberately reuses `canDo` (`useCan.ts`) instead of forking a parallel
 * permission map here — AD-B6-4 exists precisely to prevent that duplication.
 * The backend remains the authority; this only hides/shows chrome.
 *
 * Spec requirement: (none — the requirement that used to govern this,
 * `module-visibility-role-scoped`, was REMOVED by `frontend-home`'s PR6-C
 * delta; its last consumer, the `/chat` icon rail, was retired by
 * chat-shell-unificado, so this registry has no production consumer today —
 * see that change's tasks.md follow-up F2)
 */

import type { LucideIcon } from "lucide-react";
import { Headset, FileText } from "lucide-react";
import { canDo } from "@/lib/auth/useCan";
import type { PermissionKey } from "@/lib/auth/useCan";
import type { Claims } from "@/types/api";

// ---------------------------------------------------------------------------
// Types
// ---------------------------------------------------------------------------

export interface AppModule {
  id: "support-agent" | "project-assistant";
  /** Sidebar + card title. */
  label: string;
  /** Card body text. */
  description: string;
  /**
   * Batch #1 pointed BOTH modules at /chat (decisión zanjada 7) because
   * per-module routing hadn't landed yet. Batch #3 (B.7,
   * figma-migration-ledger.json batch "B") gives `project-assistant` its own
   * route (`/project-assistant`) — this is what resolves the double
   * module-highlight declared deviation (CHANGELOG.md:39,
   * chat-module-rail-double-highlight-declared-deviation): `AppNav.tsx`'s
   * `isCurrentPage` exclusivity guard only suppresses `aria-current` when more
   * than one item matches `activePath`; a distinct href removes the collision
   * at the source instead of masking it.
   */
  href: string;
  icon: LucideIcon;
  /**
   * El `permission_key` que el módulo exige, o `null` si sólo exige poder LEER
   * contenido.
   *
   * PR2b: era `Action` (un tier de la escalera retirada) y los dos módulos
   * pedían `"READ"`. `null` dice lo mismo en el vocabulario nuevo y dice algo
   * más honesto: la lectura de contenido no es una capacidad, es la ausencia de
   * una. El tipo se conserva para los módulos futuros que SÍ exijan una.
   */
  requires: PermissionKey | null;
}

// ---------------------------------------------------------------------------
// Registry — exactly the two modules delivered in this batch
// ---------------------------------------------------------------------------

export const MODULE_REGISTRY: AppModule[] = [
  {
    id: "support-agent",
    label: "Agente de Soporte",
    description: "Consultá la documentación oficial de NetSuite",
    href: "/chat",
    icon: Headset,
    requires: null,
  },
  {
    id: "project-assistant",
    label: "Asistente de Proyecto",
    description: "Consultá la información específica de proyectos",
    href: "/project-assistant",
    icon: FileText,
    requires: null,
  },
];

// ---------------------------------------------------------------------------
// Selector
// ---------------------------------------------------------------------------

/**
 * Filtra `registry` a los módulos que el usuario puede usar. Fail-closed: sin
 * claims, lista vacía — nunca "visible por default".
 *
 * PR2b: usaba `canDoAnywhere(action, claims)`, que recorría `claims.project_ids`
 * preguntando por cada colección. Ese barrido existía para el problema que
 * `inicio` tenía —no hay proyecto activo, así que `useCan(action, activeProjectId)`
 * negaba todo y las tarjetas desaparecían— y el problema DESAPARECIO con su
 * causa: el permiso nombrado no es por colección, así que no hay ningún
 * proyecto que recorrer.
 *
 * `requires: null` significa "sólo hay que poder leer contenido", y eso lo
 * garantiza el gate de sesión (`authStore`): si el usuario llegó acá, tiene
 * acceso por alguno de los dos sujetos. Se exige `claims !== null` igual, para
 * que la lista siga siendo vacía en estado anónimo en vez de mostrarse por
 * default.
 */
export function visibleModules(registry: AppModule[], claims: Claims | null): AppModule[] {
  if (!claims) return [];
  return registry.filter((mod) => (mod.requires === null ? true : canDo(mod.requires, claims)));
}
