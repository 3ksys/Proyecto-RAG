/**
 * ModuleCard.tsx — Pure atom. Figma `1885:21495` `card modulos - inicio`.
 *
 * A link-card: icon chip + label + description, navigating to `href` when
 * activated (click or keyboard) — both batch #1 modules point to `/chat`
 * (decisión zanjada 7, design.md Decision 4). Uses `next/link` so keyboard
 * activation (Enter on a focused link) works with zero extra wiring, the same
 * way `AppNav`'s items do.
 *
 * `Property 1=Variant2` (`1885:21496`) is implemented as hover/focus — elevation
 * `elevation-1` (design.md Decision 6, `boxShadow['m3-1']`) + outline emphasis via
 * `ring`. This is an ASSUMPTION (design.md open question, tasks.md Riesgos): the
 * orchestrator could not confirm the variant's actual fills/effects in Figma. If it
 * turns out to be a "selected" or "compact" state instead, this component gains a
 * prop — do not silently promote this assumption to a confirmed spec.
 *
 * Spec requirement: module-card-navigates-to-chat
 */

import Link from "next/link";
import { cn } from "@/lib/utils";

interface ModuleCardProps {
  label: string;
  description: string;
  href: string;
  icon: React.ReactNode;
  className?: string;
}

export function ModuleCard({ label, description, href, icon, className }: ModuleCardProps) {
  return (
    <Link
      href={href}
      className={cn(
        "flex flex-col gap-3 rounded-2xl border border-border bg-card p-6",
        "shadow-sm transition-shadow",
        // Property 1=Variant2 assumption — see file header.
        "hover:shadow-m3-1 hover:border-ring",
        "focus-visible:outline-none focus-visible:shadow-m3-1 focus-visible:ring-2 focus-visible:ring-ring",
        className
      )}
    >
      <span
        className="flex h-10 w-10 items-center justify-center rounded-full bg-accent text-accent-foreground"
        aria-hidden="true"
      >
        {icon}
      </span>
      <span className="text-title-sm font-semibold text-foreground">{label}</span>
      <span className="text-body-sm text-muted-foreground">{description}</span>
    </Link>
  );
}
