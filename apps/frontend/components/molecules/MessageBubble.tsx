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

import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import { ConfidenceBadge } from "@/components/atoms/ConfidenceBadge";
import { UsageBadge } from "@/components/atoms/UsageBadge";
import { SourceCitation } from "@/components/molecules/SourceCitation";
import type { QuerySource, QueryUsage } from "@/types/api";

interface MessageBubbleProps {
  answer: string | null;
  sources: QuerySource[];
  confidence: number | null;
  /** Generation token usage + estimated USD cost. null/undefined → badge not shown. */
  usage?: QueryUsage | null;
}

/**
 * Markdown renderer for LLM answers. The model (Gemini/Claude) returns markdown
 * (headings, **bold**, bullet/numbered lists); without rendering it shows as raw
 * `*` / `**`. We map each element to Tailwind classes (no @tailwindcss/typography
 * dependency) so paragraphs break, bullets group, and bold reads as bold.
 */
const MARKDOWN_COMPONENTS = {
  p: ({ children }: { children?: React.ReactNode }) => (
    <p className="mb-2 leading-relaxed last:mb-0">{children}</p>
  ),
  ul: ({ children }: { children?: React.ReactNode }) => (
    <ul className="mb-2 list-disc space-y-1 pl-5 last:mb-0">{children}</ul>
  ),
  ol: ({ children }: { children?: React.ReactNode }) => (
    <ol className="mb-2 list-decimal space-y-1 pl-5 last:mb-0">{children}</ol>
  ),
  li: ({ children }: { children?: React.ReactNode }) => (
    <li className="leading-relaxed">{children}</li>
  ),
  strong: ({ children }: { children?: React.ReactNode }) => (
    <strong className="font-semibold text-gray-900">{children}</strong>
  ),
  h1: ({ children }: { children?: React.ReactNode }) => (
    <h3 className="mb-2 mt-1 text-base font-bold text-gray-900">{children}</h3>
  ),
  h2: ({ children }: { children?: React.ReactNode }) => (
    <h3 className="mb-2 mt-1 text-base font-bold text-gray-900">{children}</h3>
  ),
  h3: ({ children }: { children?: React.ReactNode }) => (
    <h4 className="mb-1 mt-1 text-sm font-bold text-gray-900">{children}</h4>
  ),
  code: ({ children }: { children?: React.ReactNode }) => (
    <code className="rounded bg-gray-100 px-1 py-0.5 font-mono text-xs">{children}</code>
  ),
  a: ({ href, children }: { href?: string; children?: React.ReactNode }) => (
    <a href={href} className="text-blue-600 underline" target="_blank" rel="noreferrer">
      {children}
    </a>
  ),
};

/**
 * MessageBubble — pure molecule.
 * No store reads, no HTTP calls, no side effects.
 */
export function MessageBubble({ answer, sources, confidence, usage }: MessageBubbleProps) {
  return (
    <div className="flex flex-col gap-2 rounded-lg bg-white p-4 shadow-sm border border-gray-100">
      {/* Answer — rendered as markdown for readability */}
      <div className="text-sm text-gray-800">
        {answer ? (
          <ReactMarkdown remarkPlugins={[remarkGfm]} components={MARKDOWN_COMPONENTS}>
            {answer}
          </ReactMarkdown>
        ) : (
          <span className="italic text-gray-400">Sin respuesta</span>
        )}
      </div>

      {/* Confidence + usage badges */}
      <div className="flex flex-wrap items-center gap-2">
        <ConfidenceBadge confidence={confidence} />
        <UsageBadge usage={usage ?? null} />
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
