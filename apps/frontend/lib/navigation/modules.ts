/**
 * lib/navigation/modules.ts — single module registry for the app shell.
 *
 * One registry, one selector (`visibleModules`), consumed by BOTH the sidebar
 * (`AppSidebarClient`, Fase 6) and the home cards (`HomeClient`/`ModuleCardList`, Fase 7).
 * They share this exact selector so the two surfaces can never disagree about which
 * modules a given user sees (design.md Decision 4).
 *
 * Deliberately reuses `canDoAnywhere` (which reuses the single `ROLE_PERMISSIONS` table
 * in `useCan.ts`) instead of forking a parallel permission map here — AD-B6-4 exists
 * precisely to prevent that duplication. The backend remains the authority; this only
 * hides/shows chrome.
 *
 * Spec requirement: module-visibility-role-scoped
 */

import type { LucideIcon } from "lucide-react";
import { Headset, FileText } from "lucide-react";
import { canDoAnywhere } from "@/lib/auth/useCan";
import type { Action } from "@/lib/auth/useCan";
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
  requires: Action;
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
    requires: "READ",
  },
  {
    id: "project-assistant",
    label: "Asistente de Proyecto",
    description: "Consultá la información específica de proyectos",
    href: "/project-assistant",
    icon: FileText,
    requires: "READ",
  },
];

// ---------------------------------------------------------------------------
// Selector
// ---------------------------------------------------------------------------

/**
 * Filters `registry` to the modules the user can access in AT LEAST one of their
 * projects. Fails closed: no claims, no memberships, or no recognized role in any
 * project all resolve to an empty list — never "visible by default".
 *
 * Uses `canDoAnywhere` rather than `useCan(action, activeProjectId)`: `inicio` has no
 * active project selected yet, and `useCan` would deny everything in that state,
 * making every card disappear (design.md Decision 4, alternativas rechazadas).
 */
export function visibleModules(registry: AppModule[], claims: Claims | null): AppModule[] {
  return registry.filter((mod) => canDoAnywhere(mod.requires, claims));
}
