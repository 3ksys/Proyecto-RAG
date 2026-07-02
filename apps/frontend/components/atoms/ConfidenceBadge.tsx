/**
 * ConfidenceBadge.tsx — Pure atom component.
 *
 * Maps confidence (number|null) to a color + label:
 *   >= 0.7          → "Alta"    green   data-variant="high"
 *   >= 0.4 && < 0.7 → "Media"   yellow  data-variant="medium"
 *   < 0.4 (not null)→ "Baja"    red     data-variant="low"
 *   null            → "Sin dato" gray   data-variant="none"
 *
 * Note: confidence===0.0 falls into "Baja" (< 0.4), NOT "Sin dato".
 * Gris is exclusively for null (backend could not compute the score).
 *
 * The numeric value is shown per PRD §5.3 (confianza visible).
 * Spec: confidence-badge-mapea-float-a-color-y-label
 *
 * T2-13: Wraps shadcn Badge primitive for base styling (border, transitions,
 * focus ring) while preserving Phase-1 semantic token classes for colors.
 */

import { Badge } from "@/components/ui/badge";
import { cn } from "@/lib/utils";

// ---------------------------------------------------------------------------
// Types
// ---------------------------------------------------------------------------

type Variant = "high" | "medium" | "low" | "none";

interface BadgeConfig {
  label: string;
  variant: Variant;
  classes: string;
}

// ---------------------------------------------------------------------------
// Mapping logic — pure function, testable in isolation
// ---------------------------------------------------------------------------

export function getConfidenceConfig(confidence: number | null): BadgeConfig {
  if (confidence === null) {
    return {
      label: "Sin dato",
      variant: "none",
      classes: "bg-muted text-muted-foreground",
    };
  }
  if (confidence >= 0.7) {
    return {
      label: "Alta",
      variant: "high",
      classes: "bg-success/10 text-success",
    };
  }
  if (confidence >= 0.4) {
    return {
      label: "Media",
      variant: "medium",
      classes: "bg-warning/10 text-warning",
    };
  }
  // confidence < 0.4 (includes 0.0)
  return {
    label: "Baja",
    variant: "low",
    classes: "bg-danger/10 text-danger",
  };
}

// ---------------------------------------------------------------------------
// Component
// ---------------------------------------------------------------------------

interface ConfidenceBadgeProps {
  confidence: number | null;
  className?: string;
}

/**
 * ConfidenceBadge — pure atom.
 * No store reads, no HTTP calls, no side effects.
 * Wraps shadcn Badge for base styling; uses semantic token classes for color.
 * Preserves: data-testid="confidence-badge", data-variant, no slate/gray on low.
 */
export function ConfidenceBadge({ confidence, className }: ConfidenceBadgeProps) {
  const config = getConfidenceConfig(confidence);

  const numericDisplay =
    confidence !== null ? ` · ${confidence.toFixed(2)}` : "";

  return (
    <Badge
      data-testid="confidence-badge"
      data-variant={config.variant}
      variant="outline"
      className={cn(
        // Override shadcn outline variant colors with semantic tokens
        "border-transparent font-medium",
        config.classes,
        className
      )}
    >
      {config.label}
      {numericDisplay}
    </Badge>
  );
}
