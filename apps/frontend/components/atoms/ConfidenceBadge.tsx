/**
 * ConfidenceBadge.tsx — Pure atom component.
 *
 * Maps confidence (number|null) to a color + label:
 *   >= 0.7          → "Alta concordancia de búsqueda"    green   data-variant="high"
 *   >= 0.4 && < 0.7 → "Concordancia media de búsqueda"    yellow  data-variant="medium"
 *   < 0.4 (not null)→ "Baja concordancia de búsqueda"     red     data-variant="low"
 *   null            → "Sin dato"                          gray   data-variant="none"
 *
 * Note: confidence===0.0 falls into "Baja..." (< 0.4), NOT "Sin dato".
 * Gris is exclusively for null (backend could not compute the score, or the
 * query was explicitly declined — tabular-aggregation-guard).
 *
 * Label wording (tabular-aggregation-guard D4): names retrieval/search
 * AGREEMENT between the semantic and lexical rankings — NOT an assessment of
 * answer quality/correctness. The prop is still literally `confidence` for
 * backward compatibility with existing callers; only the displayed copy
 * changed, since the underlying value never measured answer confidence in the
 * first place (it is an RRF retrieval-fusion score — see reranker.py D5).
 *
 * i18n debt (post-apply-review W7): `messages/{es,en}.json`'s `chat.confidence.*`
 * keys exist but are read by NO component — this component hardcodes its labels
 * as literals below instead of calling `useTranslations()`. The two sites can
 * drift; this comment exists so whoever edits EITHER one discovers the other.
 * `chat.confidence.noData` is kept aligned to the literal "Sin dato"/"No data"
 * rendered below (NOT the relabeled "concordancia" wording used for the
 * high/medium/low keys) precisely because nothing reads it today — the keys
 * that are silently ignored are the ones by definition most likely to drift
 * silently, so they are pinned to the actual rendered string rather than to
 * the aspirational, unwired copy. Wiring `useTranslations()` here is a
 * separate, deliberately out-of-scope change (needs test-provider plumbing).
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
      label: "Alta concordancia de búsqueda",
      variant: "high",
      classes: "bg-success/10 text-success",
    };
  }
  if (confidence >= 0.4) {
    return {
      label: "Concordancia media de búsqueda",
      variant: "medium",
      classes: "bg-warning/10 text-warning",
    };
  }
  // confidence < 0.4 (includes 0.0)
  return {
    label: "Baja concordancia de búsqueda",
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
