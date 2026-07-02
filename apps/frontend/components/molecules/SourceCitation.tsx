/**
 * SourceCitation.tsx — Pure molecule component.
 *
 * Renders one QuerySource: source_url as a clickable link that opens in a new
 * tab with rel="noopener noreferrer" (security) + chunk_index label.
 *
 * Spec: render-answer-y-sources-como-citaciones
 * Props: sourceUrl (string), chunkIndex (number) — pure, no store access.
 */

interface SourceCitationProps {
  sourceUrl: string;
  chunkIndex: number;
}

/**
 * SourceCitation — pure molecule.
 * No store reads, no HTTP calls, no side effects.
 */
export function SourceCitation({ sourceUrl, chunkIndex }: SourceCitationProps) {
  return (
    <a
      href={sourceUrl}
      target="_blank"
      rel="noopener noreferrer"
      className="inline-flex items-center gap-1 text-xs text-primary hover:text-primary/80 underline break-all"
    >
      {sourceUrl} [#{chunkIndex}]
    </a>
  );
}
