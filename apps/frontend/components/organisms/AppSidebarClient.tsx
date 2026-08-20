/**
 * AppSidebarClient.tsx — Thin client adapter for AppSidebar.
 *
 * Mirrors `AppNavClient`'s role for `AppNav`: injects the two things the pure
 * `AppSidebar` organism cannot read itself — `usePathname()` and the user's visible
 * modules (`claims` -> `visibleModules`, design.md Decision 4). Keeps `AppSidebar`
 * free of hooks/store reads (purity boundary), same as `AppNav`/`AppNavClient`.
 *
 * 4R correction transaction (finding C2): the deleted `AppNavClient.tsx` carried the
 * only unconditional `{ href: "/sources", label: "Fuentes" }` entry in the repo. It is
 * NOT a `MODULE_REGISTRY` entry — "gestión de fuentes" ships as a module in a LATER
 * batch — so it is appended here directly, unconditionally, after the role-scoped
 * module items, restoring the exact affordance the shell rewrite dropped without
 * misrepresenting it as a batch-1 module card.
 *
 * Dedicated test file: `tests/unit/components/AppSidebarClient.test.tsx` (added in the
 * same correction — the fail-closed module filtering and the always-on `/sources` link
 * both needed their own coverage; see that file's header for why).
 *
 * Lote 9 (visual-fidelity correction against Figma `1868:2726`, no behaviour change):
 * module icons bump from `h-4 w-4` to `h-5 w-5` — the prompt's "larger icons" note is
 * scoped to "sidebar module items" specifically. `SOURCES_NAV_ITEM`'s icon is
 * deliberately left untouched at `h-4 w-4` — the prompt's own instruction for
 * `/sources` is "leave it exactly as it is" (a separate, pending product decision).
 *
 * Spec requirement: sidebar-consultas-shell
 */

"use client";

import { usePathname } from "next/navigation";
import { Database } from "lucide-react";
import { AppSidebar } from "@/components/organisms/AppSidebar";
import type { NavItem } from "@/components/molecules/AppNav";
import { useAuth } from "@/lib/auth/useAuth";
import { MODULE_REGISTRY, visibleModules } from "@/lib/navigation/modules";

/**
 * Pre-existing, unconditional affordance (formerly `AppNavClient.tsx`'s hardcoded
 * `NAV_ITEMS`). Not gated by `visibleModules` — the sources page itself scopes access
 * via `claims.project_ids` (see `app/(app)/sources/page.tsx`).
 */
const SOURCES_NAV_ITEM: NavItem = {
  href: "/sources",
  label: "Fuentes",
  icon: <Database className="h-4 w-4" aria-hidden="true" />,
};

export function AppSidebarClient() {
  const pathname = usePathname();
  const { claims } = useAuth();

  const moduleItems: NavItem[] = visibleModules(MODULE_REGISTRY, claims).map(
    (mod) => {
      const Icon = mod.icon;
      return {
        href: mod.href,
        label: mod.label,
        icon: <Icon className="h-5 w-5" aria-hidden="true" />,
      };
    }
  );

  const items: NavItem[] = [...moduleItems, SOURCES_NAV_ITEM];

  return <AppSidebar items={items} activePath={pathname} />;
}
