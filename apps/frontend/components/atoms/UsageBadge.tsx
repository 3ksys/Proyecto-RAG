/**
 * UsageBadge.tsx — Pure atom component.
 *
 * Renders the generation token usage + estimated USD cost for an answer:
 *   usage === null → renders nothing (cost only applies when the backend reports data)
 *   usage present  → "<total> tokens (entrada <in> · salida <out>) · ~US$<cost> · <model>"
 *
 * Todo INLINE: entrada/salida de tokens + modelo visibles al lado del total y el costo
 * (NO en un tooltip). Formato determinístico (sin locale) para tests estables. El modelo
 * se omite si viene null.
 *
 * Spec: usage-badge-muestra-tokens-y-costo + frontera-arquitectonica-componentes-puros
 * Props: usage — pure, no store access, no HTTP, no side effects.
 *
 * T2-13: Wraps shadcn Badge primitive for base styling (border, transitions,
 * focus ring) while preserving Phase-1 brand token classes for color.
 */

import { Badge } from "@/components/ui/badge";
import { cn } from "@/lib/utils";
import type { QueryUsage } from "@/types/api";

interface UsageBadgeProps {
  usage: QueryUsage | null;
  className?: string;
}

/**
 * UsageBadge — pure atom.
 * No store reads, no HTTP calls, no side effects.
 * Returns null when there is no usage to report.
 * Wraps shadcn Badge for base styling; uses primary teal token for color.
 */
export function UsageBadge({ usage, className }: UsageBadgeProps) {
  if (usage === null) {
    return null;
  }

  const modelSuffix = usage.model ? ` · ${usage.model}` : "";
  const label =
    `${usage.total_tokens} tokens ` +
    `(entrada ${usage.input_tokens} · salida ${usage.output_tokens}) · ` +
    `~US$${usage.cost_usd.toFixed(4)}${modelSuffix}`;

  return (
    <Badge
      data-testid="usage-badge"
      variant="outline"
      className={cn(
        // Override shadcn outline variant with brand primary token
        "border-transparent font-medium bg-primary/10 text-primary",
        className
      )}
    >
      {label}
    </Badge>
  );
}
