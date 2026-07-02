/**
 * AppNav.tsx — Pure molecule component.
 *
 * Renders a navigation list with next/link items. Active link receives
 * aria-current="page" and teal styling. No hooks, no store, no HTTP.
 *
 * Spec: T1-18/T1-19 — AppNav pure molecule
 * Props: items (NavItem[]), activePath (string) — pure, no side effects.
 */

import Link from "next/link";
import { cn } from "@/lib/utils";

// ---------------------------------------------------------------------------
// Types
// ---------------------------------------------------------------------------

export interface NavItem {
  href: string;
  label: string;
}

interface AppNavProps {
  items: NavItem[];
  activePath: string;
  className?: string;
}

// ---------------------------------------------------------------------------
// Component
// ---------------------------------------------------------------------------

/**
 * AppNav — pure molecule.
 * No store reads, no HTTP calls, no react-query, no zustand, no side effects.
 */
export function AppNav({ items, activePath, className }: AppNavProps) {
  return (
    <nav
      aria-label="Main navigation"
      className={cn("flex items-center gap-1", className)}
    >
      {items.map((item) => {
        const isActive = activePath === item.href;
        return (
          <Link
            key={item.href}
            href={item.href}
            aria-current={isActive ? "page" : undefined}
            className={cn(
              "px-3 py-1.5 rounded-md text-sm font-medium transition-colors",
              isActive
                ? "bg-accent/20 text-accent-foreground text-white font-semibold"
                : "text-nav-foreground/70 hover:text-white hover:bg-accent/10"
            )}
          >
            {item.label}
          </Link>
        );
      })}
    </nav>
  );
}
