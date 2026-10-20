/**
 * IconTooltipButton.tsx — Pure molecule.
 *
 * Icon-only, 20x20 (h-5 w-5) control with a PERMANENT accessible name via
 * `aria-label={description}`, independent of the Radix tooltip's open state.
 *
 * design.md Decision 5: relying on Radix's `aria-describedby` alone would
 * leave the control nameless whenever the tooltip is closed — which is most
 * of the time, since it only opens on hover/keyboard-focus. `aria-label` on
 * the trigger button guarantees the name is announced on focus regardless;
 * the Radix tooltip content shows the SAME string for visual fidelity with
 * Figma's `Plain Tooltip`. `TooltipProvider` is mounted HERE, inside the
 * component's own subtree — not hoisted to `(app)/layout.tsx` (the 5
 * instances of this molecule live in two unrelated subtrees: answer and
 * drawer; grouping their tooltip delays is an M3 detail no spec requires).
 *
 * Spec requirement: feedback-icon-controls-have-a-permanent-accessible-description
 * Design: design.md Decision 5
 *
 * Additive extension (Fase 3 / design.md Decision 6): `tooltipContent?`.
 * Decision 5's literal interface snippet only shows `description` used for
 * BOTH the aria-label and the visible tooltip text — true for 4 of the 5
 * captured tooltips. The ⓘ (confidence/usage) control needs the tooltip to
 * re-render `ConfidenceBadge` + `UsageBadge` verbatim (Decision 6), which is
 * rich content, not a string. `tooltipContent` defaults to `description`
 * when omitted, so the Fase 2 contract for the other controls is unchanged;
 * the accessible NAME (`aria-label`) always stays `description` regardless
 * of what `tooltipContent` renders — Decision 5's name/description split is
 * preserved either way.
 */

import * as React from "react";

import {
  Tooltip,
  TooltipContent,
  TooltipProvider,
  TooltipTrigger,
} from "@/components/ui/tooltip";
import { cn } from "@/lib/utils";

export interface IconTooltipButtonProps {
  /** Permanent aria-label. Also the default visible tooltip content. */
  description: string;
  icon: React.ReactNode;
  onClick?: () => void;
  /** aria-pressed. Omitted (undefined) => not a toggle control. */
  pressed?: boolean;
  className?: string;
  /** Rich visual tooltip content. Defaults to `description` when omitted. */
  tooltipContent?: React.ReactNode;
  /** Native `disabled` (streaming-e-hilo-de-conversacion: a vote in flight). */
  disabled?: boolean;
}

export function IconTooltipButton({
  description,
  icon,
  onClick,
  pressed,
  className,
  tooltipContent,
  disabled,
}: IconTooltipButtonProps) {
  return (
    <TooltipProvider>
      <Tooltip>
        <TooltipTrigger
          type="button"
          aria-label={description}
          aria-pressed={pressed}
          onClick={onClick}
          disabled={disabled}
          className={cn(
            "inline-flex h-5 w-5 items-center justify-center rounded text-muted-foreground transition-colors hover:text-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring aria-pressed:text-foreground disabled:opacity-50",
            className
          )}
        >
          {icon}
        </TooltipTrigger>
        <TooltipContent>{tooltipContent ?? description}</TooltipContent>
      </Tooltip>
    </TooltipProvider>
  );
}
