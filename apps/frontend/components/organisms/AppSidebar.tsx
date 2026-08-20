/**
 * AppSidebar.tsx — Pure `sidebar-consultas` structural organism (`tipo=inicio`).
 *
 * Renders the shell's left rail (Figma `1868:17121`, variant `tipo=inicio`, 309x916):
 * wordmark + "TUS MÓDULOS" section header + one `AppNav` (vertical) entry per module
 * the caller passes in. Deliberately independent of the old /chat two-pane sidebar
 * (`DocumentsSidebar`, deleted in Fase 8/WU-8 of `figma-support-agent-migration` —
 * design.md Decision 5) — used only as a structural template (full-height `<aside>`
 * with a header and a list), not extended in place: different content model (modules
 * vs. project sources), no react-query, no async states.
 *
 * Pure — module-visibility filtering (`visibleModules`) happens in `AppSidebarClient`,
 * the same way `AppTopBar` stays pure and `AppTopBarClient` injects the identity
 * derivation (see that still-open pair for a live example of the same split).
 *
 * Spec requirement: sidebar-consultas-shell
 * Design: design.md Decision 3, Decision 5
 */

import { TekiioWordmark } from "@/components/atoms/TekiioWordmark";
import { AppNav, type NavItem } from "@/components/molecules/AppNav";
import { cn } from "@/lib/utils";

interface AppSidebarProps {
  items: NavItem[];
  activePath: string;
  className?: string;
}

export function AppSidebar({ items, activePath, className }: AppSidebarProps) {
  return (
    <aside
      className={cn(
        "flex h-full w-[309px] shrink-0 flex-col border-r border-border bg-card",
        className
      )}
    >
      <div className="flex items-center px-6 py-5">
        <TekiioWordmark height={28} className="select-none text-foreground" />
      </div>

      <div className="px-6 pb-2">
        <h2 className="text-xs font-semibold uppercase tracking-wide text-muted-foreground">
          TUS MÓDULOS
        </h2>
      </div>

      <AppNav
        items={items}
        activePath={activePath}
        orientation="vertical"
        className="px-3"
      />
    </aside>
  );
}
