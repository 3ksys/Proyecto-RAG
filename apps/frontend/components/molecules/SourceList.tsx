/**
 * SourceList.tsx — Pure molecule component.
 *
 * Tasks: T2-11 (implementation for T2-10 RED tests)
 * Spec: R-DP-01, R-DP-02
 *
 * Renders a read-only list of SourceSummary items. Each row shows:
 *   - source name
 *   - type badge (SourceType)
 *   - status badge (color-coded via token language)
 *   - chunk_count (integer, or '—' if 0)
 *
 * Status color mapping (Phase-1 Tekiio tokens):
 *   completed          → success (green)
 *   failed             → danger  (red)
 *   queued             → muted   (gray)
 *   processing         → warning (yellow/orange)
 *   pending_transcription → muted (gray, same as queued)
 *
 * NO delete/edit/re-ingest controls — read-only panel.
 * PURE: no hooks, no store reads, no HTTP calls.
 */

import { cn } from "@/lib/utils";
import type { SourceSummary, SourceStatus, SourceType } from "@/types/api";

// ---------------------------------------------------------------------------
// Status badge config
// ---------------------------------------------------------------------------

interface StatusBadgeConfig {
  label: string;
  variant: "success" | "danger" | "warning" | "muted";
  classes: string;
}

function getStatusConfig(status: SourceStatus): StatusBadgeConfig {
  switch (status) {
    case "completed":
      return { label: "Completado", variant: "success", classes: "bg-success/10 text-success" };
    case "failed":
      return { label: "Fallido", variant: "danger", classes: "bg-danger/10 text-danger" };
    case "processing":
      return { label: "Procesando", variant: "warning", classes: "bg-warning/10 text-warning" };
    case "queued":
    case "pending_transcription":
      return { label: status === "pending_transcription" ? "Transcripción pendiente" : "En cola", variant: "muted", classes: "bg-muted text-muted-foreground" };
  }
}

// ---------------------------------------------------------------------------
// Type badge labels
// ---------------------------------------------------------------------------

const TYPE_LABELS: Record<SourceType, string> = {
  google_drive: "Google Drive",
  openproject: "OpenProject",
  transcript: "Transcript",
  video: "Video",
  manual: "Manual",
};

// ---------------------------------------------------------------------------
// StatusBadge atom
// ---------------------------------------------------------------------------

interface StatusBadgeProps {
  status: SourceStatus;
}

function StatusBadge({ status }: StatusBadgeProps) {
  const config = getStatusConfig(status);
  return (
    <span
      data-testid={`status-badge-${status}`}
      data-variant={config.variant}
      className={cn(
        "inline-flex items-center rounded-full px-2 py-0.5 text-xs font-medium",
        config.classes
      )}
    >
      {config.label}
    </span>
  );
}

// ---------------------------------------------------------------------------
// TypeBadge atom
// ---------------------------------------------------------------------------

interface TypeBadgeProps {
  type: SourceType;
}

function TypeBadge({ type }: TypeBadgeProps) {
  return (
    <span
      data-testid={`type-badge-${type}`}
      className="inline-flex items-center rounded-full px-2 py-0.5 text-xs font-medium bg-primary/10 text-primary"
    >
      {TYPE_LABELS[type]}
    </span>
  );
}

// ---------------------------------------------------------------------------
// SourceRow atom
// ---------------------------------------------------------------------------

interface SourceRowProps {
  source: SourceSummary;
}

function SourceRow({ source }: SourceRowProps) {
  const chunkDisplay = source.chunk_count > 0 ? String(source.chunk_count) : "—";

  return (
    <li className="flex items-center justify-between gap-3 rounded-lg border border-border bg-card px-4 py-3">
      {/* Name */}
      <span className="flex-1 truncate text-sm font-medium text-foreground">
        {source.name}
      </span>

      {/* Type badge */}
      <TypeBadge type={source.type} />

      {/* Status badge */}
      <StatusBadge status={source.status} />

      {/* Chunk count */}
      <span
        data-testid="chunk-count"
        className="w-8 text-right text-sm tabular-nums text-muted-foreground"
        title="Fragmentos indexados"
      >
        {chunkDisplay}
      </span>
    </li>
  );
}

// ---------------------------------------------------------------------------
// SourceList — exported pure molecule
// ---------------------------------------------------------------------------

interface SourceListProps {
  sources: SourceSummary[];
}

/**
 * SourceList — pure molecule.
 * No store reads, no hooks, no HTTP calls.
 * Renders a list of source rows (read-only).
 */
export function SourceList({ sources }: SourceListProps) {
  if (sources.length === 0) {
    return null;
  }

  return (
    <ul className="flex flex-col gap-2" role="list">
      {sources.map((source) => (
        <SourceRow key={`${source.name}-${source.type}`} source={source} />
      ))}
    </ul>
  );
}
