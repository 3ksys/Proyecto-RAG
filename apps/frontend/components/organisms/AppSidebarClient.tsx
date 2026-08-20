/**
 * AppSidebarClient.tsx — Thin client adapter for AppSidebar.
 *
 * Mirrors `AppNavClient`'s role for `AppNav`: injects the two things the pure
 * `AppSidebar` organism cannot read itself — `usePathname()` and the user's visible
 * modules (`claims` -> `visibleModules`, design.md Decision 4). Keeps `AppSidebar`
 * free of hooks/store reads (purity boundary), same as `AppNav`/`AppNavClient`.
 *
 * History (4R correction, finding C2): the deleted `AppNavClient.tsx` carried the only
 * unconditional `{ href: "/sources", label: "Fuentes" }` entry in the repo; it was
 * restored here, unconditionally, after the role-scoped module items.
 *
 * Lote 10 (product decision D1): the Figma frame with the user menu OPEN shows
 * "Gestión de fuentes" as a MENU entry (`UserMenuClient.tsx`), not a sidebar entry —
 * the sidebar in Figma contains ONLY the two modules. The unconditional `/sources`
 * link is REMOVED from here; the sidebar now renders exclusively `visibleModules(...)`.
 * The C2 invariant ("the shell always has a live route to `/sources`") is NOT deleted
 * with it — it is RELOCATED to `UserMenuClient.tsx`
 * (`test_user_menu_renders_gestion_de_fuentes_link`, `UserMenuClient.test.tsx`).
 *
 * Dedicated test file: `tests/unit/components/AppSidebarClient.test.tsx` (see that
 * file's header for the relocation note).
 *
 * Lote 9 (visual-fidelity correction against Figma `1868:2726`, no behaviour change):
 * module icons bump from `h-4 w-4` to `h-5 w-5` — the prompt's "larger icons" note is
 * scoped to "sidebar module items" specifically.
 *
 * Spec requirement: sidebar-consultas-shell
 */

"use client";

import { usePathname } from "next/navigation";
import { AppSidebar } from "@/components/organisms/AppSidebar";
import type { NavItem } from "@/components/molecules/AppNav";
import { useAuth } from "@/lib/auth/useAuth";
import { MODULE_REGISTRY, visibleModules } from "@/lib/navigation/modules";

export function AppSidebarClient() {
  const pathname = usePathname();
  const { claims } = useAuth();

  const items: NavItem[] = visibleModules(MODULE_REGISTRY, claims).map(
    (mod) => {
      const Icon = mod.icon;
      return {
        href: mod.href,
        label: mod.label,
        icon: <Icon className="h-5 w-5" aria-hidden="true" />,
      };
    }
  );

  return <AppSidebar items={items} activePath={pathname} />;
}
