/**
 * MessageBubble.tsx — Pure molecule component.
 *
 * Renders the full query response:
 *   - answer (string|null — handles null with a placeholder)
 *   - sources as a list of SourceCitation
 *   - ConfidenceBadge
 *
 * Spec: render-answer-y-sources-como-citaciones + frontera-arquitectonica-componentes-puros
 * Props: answer, sources, confidence — pure, no store access, no HTTP.
 */

import { ConfidenceBadge } from "@/components/atoms/ConfidenceBadge";
import { SourceCitation } from "@/components/molecules/SourceCitation";
import type { QuerySource } from "@/types/api";

interface MessageBubbleProps {
  answer: string | null;
  sources: QuerySource[];
  confidence: number | null;
}

/**
 * MessageBubble — pure molecule.
 * No store reads, no HTTP calls, no side effects.
 */
export function MessageBubble({ answer, sources, confidence }: MessageBubbleProps) {
  return (
    <div className="flex flex-col gap-2 rounded-lg bg-white p-4 shadow-sm border border-gray-100">
      {/* Answer text */}
      <p className="text-sm text-gray-800">
        {answer ?? <span className="italic text-gray-400">Sin respuesta</span>}
      </p>

      {/* Confidence badge */}
      <div className="flex items-center gap-2">
        <ConfidenceBadge confidence={confidence} />
      </div>

      {/* Source citations */}
      {sources.length > 0 && (
        <div className="flex flex-wrap gap-2 mt-1">
          {sources.map((source) => (
            <SourceCitation
              key={`${source.source_url}-${source.chunk_index}`}
              sourceUrl={source.source_url}
              chunkIndex={source.chunk_index}
            />
          ))}
        </div>
      )}
    </div>
  );
}
