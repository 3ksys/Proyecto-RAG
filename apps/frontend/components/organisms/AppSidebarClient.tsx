/**
 * AppSidebarClient.tsx — Thin client adapter for AppSidebar.
 *
 * Mirrors `AppNavClient`'s role for `AppNav`: injects the two things the pure
 * `AppSidebar` organism cannot read itself — `usePathname()` and the user's visible
 * modules (`claims` -> `visibleModules`, design.md Decision 4). Keeps `AppSidebar`
 * free of hooks/store reads (purity boundary), same as `AppNav`/`AppNavClient`.
 *
 * No dedicated test file, same accepted pattern as `AppNavClient` (Riesgos,
 * tasks.md): its own logic is a thin composition of two already-tested units
 * (`visibleModules` in `tests/unit/lib/navigation/modules.test.ts`, rendering in
 * `tests/unit/AppSidebar.test.tsx`) — confirmed by grep, not a dedicated suite.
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
        icon: <Icon className="h-4 w-4" aria-hidden="true" />,
      };
    }
  );

  return <AppSidebar items={items} activePath={pathname} />;
}
