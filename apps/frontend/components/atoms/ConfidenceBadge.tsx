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
 */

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
 */
export function ConfidenceBadge({ confidence, className }: ConfidenceBadgeProps) {
  const config = getConfidenceConfig(confidence);

  const numericDisplay =
    confidence !== null ? ` · ${confidence.toFixed(2)}` : "";

  return (
    <span
      data-testid="confidence-badge"
      data-variant={config.variant}
      className={cn(
        "inline-flex items-center rounded-full px-2.5 py-0.5 text-xs font-medium",
        config.classes,
        className
      )}
    >
      {config.label}
      {numericDisplay}
    </span>
  );
}
