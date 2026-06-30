/**
 * UsageBadge.tsx — Pure atom component.
 *
 * Renders the generation token usage + estimated USD cost for an answer:
 *   usage === null → renders nothing (cost only applies when the backend reports data)
 *   usage present  → "<total_tokens> tokens · ~US$<cost_usd to 4 decimals>"
 *
 * The format is deterministic (NO locale formatting) so tests are stable across
 * machines. A title tooltip shows the input/output breakdown (not tested).
 *
 * Spec: usage-badge-muestra-tokens-y-costo + frontera-arquitectonica-componentes-puros
 * Props: usage — pure, no store access, no HTTP, no side effects.
 */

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
 */
export function UsageBadge({ usage, className }: UsageBadgeProps) {
  if (usage === null) {
    return null;
  }

  const tooltip = `Entrada: ${usage.input_tokens} · Salida: ${usage.output_tokens}${
    usage.model ? ` · ${usage.model}` : ""
  }`;

  return (
    <span
      data-testid="usage-badge"
      title={tooltip}
      className={cn(
        "inline-flex items-center rounded-full px-2.5 py-0.5 text-xs font-medium",
        "bg-blue-50 text-blue-700",
        className
      )}
    >
      {usage.total_tokens} tokens · ~US${usage.cost_usd.toFixed(4)}
    </span>
  );
}
