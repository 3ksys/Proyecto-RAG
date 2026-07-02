/**
 * MessageBubble.tsx — Pure molecule component.
 *
 * Renders the full query response:
 *   - answer (string|null — handles null with a placeholder)
 *   - sources as a grouped SourceGroupList (deduped by URL, 1-based index)
 *   - ConfidenceBadge + UsageBadge
 *   - "Sin contexto de fuentes" notice when confidence===0 && sources===[] && answer!=null
 *
 * Tasks: T1-12 (swap flat map → SourceGroupList), T1-23 (sin-contexto state)
 * Spec: render-answer-y-sources-como-citaciones + frontera-arquitectonica-componentes-puros
 *       R-CT-01, R-CT-02, R-ST-02
 * Props: answer, sources, confidence — pure, no store access, no HTTP.
 */

import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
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
    <strong className="font-semibold text-foreground">{children}</strong>
  ),
  h1: ({ children }: { children?: React.ReactNode }) => (
    <h3 className="mb-2 mt-1 text-base font-bold text-foreground">{children}</h3>
  ),
  h2: ({ children }: { children?: React.ReactNode }) => (
    <h3 className="mb-2 mt-1 text-base font-bold text-foreground">{children}</h3>
  ),
  h3: ({ children }: { children?: React.ReactNode }) => (
    <h4 className="mb-1 mt-1 text-sm font-bold text-foreground">{children}</h4>
  ),
  code: ({ children }: { children?: React.ReactNode }) => (
    <code className="rounded bg-muted px-1 py-0.5 font-mono text-xs">{children}</code>
  ),
  a: ({ href, children }: { href?: string; children?: React.ReactNode }) => (
    <a href={href} className="text-primary underline" target="_blank" rel="noreferrer">
      {children}
    </a>
  ),
};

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

  return (
    <div className="flex flex-col gap-2 rounded-lg bg-card p-4 shadow-sm border border-border">
      {/* Answer — rendered as markdown for readability */}
      <div className="text-sm text-foreground">
        {answer ? (
          <ReactMarkdown remarkPlugins={[remarkGfm]} components={MARKDOWN_COMPONENTS}>
            {answer}
          </ReactMarkdown>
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

      {/* Source citations — grouped and deduplicated by document URL */}
      <SourceGroupList sources={sources} />
    </div>
  );
}
