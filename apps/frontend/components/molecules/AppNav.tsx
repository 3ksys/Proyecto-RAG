/**
 * AppNav.tsx — Pure molecule component.
 *
 * Renders a navigation list with next/link items. Active link receives
 * aria-current="page" and token-driven styling. No hooks, no store, no HTTP.
 *
 * Generalized in Fase 6 (WU-6, design.md Decision 3) for the shell rewrite:
 * `icon` (per-item) and `orientation` are both OPTIONAL and default to the exact
 * prior behavior (no icon, horizontal) — the original 8 tests stay green untouched.
 * The two hardcoded light-literal classes this component used to carry are gone;
 * every class is now token-driven (`no-hardcoded-colors.test.ts`, task 6.7 empties
 * its allowlist).
 *
 * 4R follow-up correction (finding F2): `aria-current="page"` identifies THE current
 * page — at most one element may carry it. The module registry (Fase 4) deliberately
 * points more than one item at the same `href` (both batch-1 modules open `/chat` until
 * per-module routing lands — decisión zanjada 7, see the `key` comment below), so on
 * `/chat` more than one item matches `activePath`. Marking all of them "current" is
 * invalid ARIA; silently picking the first would falsely claim the user is in a
 * specific module they may not be in. So `aria-current="page"` is applied ONLY when
 * exactly one item matches `activePath` — ambiguous matches get none. Visual "active"
 * styling is kept independent and still highlights every matching item, so the
 * active-tab affordance isn't lost while the ambiguity exists (explicit choice,
 * documented here rather than folded silently into the aria decision). This resolves
 * cleanly once per-module routing lands and the hrefs diverge — every href becomes
 * unique and both signals coincide again.
 *
 * Spec: T1-18/T1-19 — AppNav pure molecule; frontend-app-shell `sidebar-consultas-shell`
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
  /** Optional leading icon (e.g. a lucide-react element). Purely decorative. */
  icon?: React.ReactNode;
}

interface AppNavProps {
  items: NavItem[];
  activePath: string;
  className?: string;
  /** Defaults to "horizontal" — the topbar's original layout. */
  orientation?: "horizontal" | "vertical";
}

// ---------------------------------------------------------------------------
// Component
// ---------------------------------------------------------------------------

/**
 * AppNav — pure molecule.
 * No store reads, no HTTP calls, no react-query, no zustand, no side effects.
 */
export function AppNav({
  items,
  activePath,
  className,
  orientation = "horizontal",
}: AppNavProps) {
  // Exclusivity guard for `aria-current="page"` — see the header comment (finding F2).
  // Computed once against the full list, not per item, so ambiguity is a property of
  // the whole nav, not of whichever item happens to render first.
  const activeMatchCount = items.filter((item) => item.href === activePath).length;

  return (
    <nav
      aria-label="Main navigation"
      className={cn(
        "flex gap-1",
        orientation === "vertical"
          ? "flex-col items-stretch"
          : "flex-row items-center",
        className
      )}
    >
      {items.map((item) => {
        const isActive = activePath === item.href;
        // Only assert aria-current="page" when the match is unambiguous.
        const isCurrentPage = isActive && activeMatchCount === 1;
        return (
          <Link
            // Composite key: the module registry (Fase 4) deliberately points more than
            // one item at the same href (decisión zanjada 7 — both modules open /chat
            // until per-module routing lands), so `href` alone is not a stable React key.
            key={`${item.href}-${item.label}`}
            href={item.href}
            aria-current={isCurrentPage ? "page" : undefined}
            className={cn(
              "flex items-center gap-2 px-3 py-1.5 rounded-md text-sm font-medium transition-colors",
              isActive
                ? "bg-accent/20 text-foreground font-semibold"
                : "text-nav-foreground/70 hover:text-foreground hover:bg-accent/10"
            )}
          >
            {item.icon}
            {item.label}
          </Link>
        );
      })}
    </nav>
  );
}
