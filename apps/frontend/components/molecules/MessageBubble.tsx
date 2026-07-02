/**
 * MessageBubble.tsx — Pure molecule component.
 *
 * Renders the full query response:
 *   - "Fundamentado en N fuentes" pill ABOVE answer when sources.length > 0
 *   - answer: rendered via renderAnswerWithCitations → plain text with teal
 *     <sup> [n] chips for matched citations (raw "[source: X]" never shown)
 *   - sources as numbered SourceGroupList cards (deduped by URL, 1-based index)
 *   - ConfidenceBadge + UsageBadge
 *   - "Sin contexto de fuentes" notice when confidence===0 && sources===[] && answer!=null
 *
 * Tasks: T1-12, T1-23, T3-04
 * Spec: render-answer-y-sources-como-citaciones + frontera-arquitectonica-componentes-puros
 *       R-CT-01, R-CT-02, R-ST-02
 * Props: answer, sources, confidence — pure, no store access, no HTTP.
 */

import { renderAnswerWithCitations } from "@/lib/citations";
import type { AnswerSegment } from "@/lib/citations";
import { ConfidenceBadge } from "@/components/atoms/ConfidenceBadge";
import { UsageBadge } from "@/components/atoms/UsageBadge";
import { SourceGroupList } from "@/components/molecules/SourceGroupList";
import type { QuerySource, QueryUsage } from "@/types/api";

interface MessageBubbleProps {
  answer: string | null;
  sources: QuerySource[];
  confidence: number | null;
  /** Generation token usage + estimated USD cost. null/undefined → badge not shown. */
  usage?: QueryUsage | null;
}

/**
 * CitationChip — teal superscript [n] chip for an inline citation.
 */
function CitationChip({ n, sourceUrl }: { n: number; sourceUrl: string }) {
  return (
    <a
      href={sourceUrl}
      target="_blank"
      rel="noopener noreferrer"
      data-testid={`cite-chip-${n}`}
      className="inline-flex items-center"
    >
      <sup className="ml-0.5 inline-flex h-4 min-w-[1rem] cursor-pointer items-center justify-center rounded bg-primary/20 px-1 text-[10px] font-bold text-primary hover:bg-primary/30 transition-colors">
        {n}
      </sup>
    </a>
  );
}

/**
 * renderSegments — convert an AnswerSegment array to React nodes.
 * Text segments → plain strings; cite segments → CitationChip.
 */
function renderSegments(segments: AnswerSegment[]): React.ReactNode {
  return segments.map((seg, i) => {
    if (seg.type === "text") {
      return seg.value ? <span key={i}>{seg.value}</span> : null;
    }
    return <CitationChip key={i} n={seg.n} sourceUrl={seg.sourceUrl} />;
  });
}

/**
 * MessageBubble — pure molecule.
 * No store reads, no HTTP calls, no side effects.
 *
 * R-ST-02: When confidence===0 AND sources===[] AND answer!=null,
 * render a "Sin contexto de fuentes" notice (muted style).
 * A sourced answer (sources.length > 0) must NOT show this notice.
 */
export function MessageBubble({ answer, sources, confidence, usage }: MessageBubbleProps) {
  // R-ST-02: "Sin contexto de fuentes" — no KB context was found
  const noContext = confidence === 0 && sources.length === 0 && answer !== null;
  const hasSources = sources.length > 0;

  // Parse answer into segments (cite chips + text)
  const segments = answer ? renderAnswerWithCitations(answer, sources) : null;

  // Pill label: "Fundamentado en N fuentes" / "Fundamentado en 1 fuente"
  const pilLabel =
    sources.length === 1
      ? "Fundamentado en 1 fuente"
      : `Fundamentado en ${sources.length} fuentes`;

  return (
    <div className="flex flex-col gap-2 rounded-lg bg-card p-4 shadow-sm border border-border">
      {/* "Fundamentado en N fuentes" pill — ABOVE answer, only when sources > 0 */}
      {hasSources && (
        <span
          data-testid="fuentes-pill"
          className="inline-flex w-fit items-center rounded-full bg-success/15 px-3 py-0.5 text-xs font-medium text-success"
        >
          {pilLabel}
        </span>
      )}

      {/* Answer — rendered with citation chips inline */}
      <div className="text-sm text-foreground leading-relaxed">
        {segments ? (
          <p className="mb-0">{renderSegments(segments)}</p>
        ) : (
          <span className="italic text-muted-foreground">Sin respuesta</span>
        )}
      </div>

      {/* R-ST-02: No-context notice */}
      {noContext && (
        <p className="text-xs text-muted-foreground italic">
          Sin contexto de fuentes
        </p>
      )}

      {/* Confidence + usage badges */}
      <div className="flex flex-wrap items-center gap-2">
        <ConfidenceBadge confidence={confidence} />
        <UsageBadge usage={usage ?? null} />
      </div>

      {/* Source citations — numbered cards, deduplicated by document URL */}
      <SourceGroupList sources={sources} />
    </div>
  );
}
