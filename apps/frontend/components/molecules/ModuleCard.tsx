/**
 * ModuleCard.tsx — Pure molecule. Figma `1885:21495` `card modulos - inicio`.
 *
 * MOVED from `components/atoms/` (lote 13, finding #14 of the 4R readability
 * follow-up): a link wrapper + icon chip + label + description + a trailing icon is
 * several atoms combined, not a single indivisible UI primitive — it never belonged
 * in `atoms/`. `ModuleCardList` (the molecule that renders one of these per visible
 * module) now composes another molecule instead of a mis-tiered "atom".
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
 * Lote 9 (visual-fidelity correction against Figma `1868:2726`, no behaviour change):
 * content is centred (`items-center text-center`, matching the frame's centred chip/
 * title/description), the icon chip is a rounded SQUARE (`rounded-xl`, not a circle)
 * filled with `bg-secondary`/`text-secondary-foreground` (Secondary Container, the
 * closest existing token to the dark chip fill Figma renders — verified against
 * `app/globals.css` before picking it; no new token, no colour literal), the title
 * moves from `text-title-sm` to `text-headline-sm` (still `font-semibold`, and
 * `headline-sm` bakes in no conflicting fontWeight of its own, so the two utilities
 * never race for the same CSS property) and the description from `text-body-sm` to
 * `text-body-md` — both bigger, matching the prompt's "card typography is larger"
 * note. A trailing `ArrowRight` (lucide-react, already a dependency — zero new npm
 * packages) is pinned to the bottom via `mt-auto` inside the card's fixed
 * `min-h-[207px]` (Figma's own card height), reproducing the bottom-of-card arrow
 * affordance the prior build was missing entirely.
 *
 * PR6-C (Home V2, `frontend-home §home-cards-son-general-y-una-por-area`):
 * optional `badge` — the "Tu área" pill rendered on exactly the subject's own
 * área card, none other (never on `General`, never on a cross-area card).
 * Reuses the generic `Badge` atom (`components/ui/badge.tsx`, `variant="secondary"`)
 * — same token pair already verified for contrast elsewhere, no new token.
 *
 * rebrand-tekiio-ui (frontend-home §area-card-navigates-to-chat-with-scope-preselected,
 * §home-contrato-visual-del-rebrand) REPLACES the centred layout above: every card is a
 * horizontal row with the arrow TRAILING (last child). Two variants:
 *   - `general`: On Secondary Fixed fill, 1.5px On Primary border, the icon tile (Secondary
 *     state layer at 16%), `title-lg` title and `title-md` description.
 *   - `area` (default): Surface, 1px On Secondary border, title only. With `badge` (the
 *     subject's own área — "Tu área" is the only badge any caller passes) the border turns
 *     On Primary Container and the chip is On Primary Container text on its own 16% layer.
 * The `Badge`/`bg-secondary` chip pair above is retired from this card.
 *
 * Spec requirement: module-card-navigates-to-chat, home-cards-son-general-y-una-por-area,
 * home-contrato-visual-del-rebrand
 */

import Link from "next/link";
import { ArrowRight } from "lucide-react";
import { cn } from "@/lib/utils";

interface ModuleCardProps {
  label: string;
  /** Rendered under the label; the `general` card is the only one the home passes it to. */
  description?: string;
  href: string;
  /** Rendered inside the icon tile when present (the `general` card only). */
  icon?: React.ReactNode;
  className?: string;
  /** Rendered next to `label` when present — "Tu área", on the subject's own área. */
  badge?: string;
  variant?: "general" | "area";
  /**
   * Runs on activation, before the navigation. The home cards start a new query draft
   * here (consulta-multi-area-coleccion D13): a `<Link>` to the URL already on screen
   * changes no route, so the click is the only signal of the intent.
   */
  onClick?: () => void;
}

export function ModuleCard({
  label,
  description,
  href,
  icon,
  className,
  badge,
  variant = "area",
  onClick,
}: ModuleCardProps) {
  const isGeneral = variant === "general";
  return (
    <Link
      href={href}
      onClick={onClick}
      className={cn(
        "flex items-center rounded-xl pl-5 pr-8 transition-shadow",
        isGeneral
          ? "gap-8 border-[1.5px] border-primary-foreground bg-on-secondary-fixed py-6"
          : cn(
              "min-h-[78px] gap-4 border bg-card py-4",
              badge ? "border-on-primary-container" : "border-accent-foreground"
            ),
        // Property 1=Variant2 assumption — see file header.
        "hover:shadow-m3-1",
        "focus-visible:outline-none focus-visible:shadow-m3-1 focus-visible:ring-2 focus-visible:ring-ring",
        className
      )}
    >
      {icon && (
        <span
          data-testid="scope-card-icon-tile"
          className="flex shrink-0 items-center justify-center rounded-xl bg-accent/16 p-2.5 text-accent"
          aria-hidden="true"
        >
          {icon}
        </span>
      )}
      <span className="flex min-w-0 flex-1 flex-col gap-1">
        <span className="flex items-center gap-2">
          <span className="text-title-lg text-foreground">{label}</span>
          {badge && (
            <span className="rounded-[20px] bg-on-primary-container/16 px-3 py-0.5 text-label-md text-on-primary-container">
              {badge}
            </span>
          )}
        </span>
        {description && (
          <span className="text-title-md text-muted-foreground">{description}</span>
        )}
      </span>
      <ArrowRight
        aria-hidden="true"
        data-testid="module-card-arrow"
        className="h-6 w-6 shrink-0 text-foreground"
      />
    </Link>
  );
}
