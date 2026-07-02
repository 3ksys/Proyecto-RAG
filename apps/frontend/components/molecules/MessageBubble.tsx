/**
 * MessageBubble.tsx — Pure molecule component.
 *
 * Renders the full query response:
 *   - "Fundamentado en N fuentes" pill ABOVE answer when sources.length > 0
 *   - answer: rendered as MARKDOWN (react-markdown + remark-gfm) with inline
 *     [source: X] / [source_url: X] markers replaced by teal <sup> [n] chips
 *     (raw "[source: X]" never shown, raw "**" / "##" never shown)
 *   - sources as numbered SourceGroupList cards (deduped by URL, 1-based index)
 *   - ConfidenceBadge + UsageBadge
 *   - "Sin contexto de fuentes" notice when confidence===0 && sources===[] && answer!=null
 *
 * Tasks: T1-12, T1-23, T3-04
 * Spec: render-answer-y-sources-como-citaciones + frontera-arquitectonica-componentes-puros
 *       R-CT-01, R-CT-02, R-ST-02
 * Props: answer, sources, confidence — pure, no store access, no HTTP.
 */

import React from "react";
import ReactMarkdown from "react-markdown";
import type { Components, ExtraProps } from "react-markdown";
import remarkGfm from "remark-gfm";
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
 * segmentsToNodes — convert AnswerSegment[] into React nodes.
 * Text segments → plain strings; cite segments → CitationChip.
 * keyPrefix is used to scope React keys when called from different node types.
 */
function segmentsToNodes(segments: AnswerSegment[], keyPrefix: string): React.ReactNode {
  return segments.map((seg, i) => {
    if (seg.type === "text") {
      return seg.value ? <React.Fragment key={`${keyPrefix}-t${i}`}>{seg.value}</React.Fragment> : null;
    }
    return <CitationChip key={`${keyPrefix}-c${i}`} n={seg.n} sourceUrl={seg.sourceUrl} />;
  });
}

/**
 * injectCitations — walk React children produced by react-markdown and replace
 * string children that contain citation markers with CitationChip nodes.
 *
 * XSS-safe: we NEVER use rehype-raw or dangerouslySetInnerHTML.
 * We only create React elements — no raw HTML injection.
 */
function injectCitations(
  children: React.ReactNode,
  sources: QuerySource[],
  keyPrefix: string
): React.ReactNode {
  return React.Children.map(children, (child, idx) => {
    const nodeKey = `${keyPrefix}-${idx}`;

    // String node — run citation replacement
    if (typeof child === "string") {
      const segments = renderAnswerWithCitations(child, sources);
      // If nothing changed (no markers), return original string for efficiency
      if (segments.length === 1 && segments[0].type === "text" && segments[0].value === child) {
        return child;
      }
      return segmentsToNodes(segments, nodeKey);
    }

    // React element — recurse into its children
    if (React.isValidElement(child)) {
      const el = child as React.ReactElement<{ children?: React.ReactNode }>;
      if (el.props.children != null) {
        const newChildren = injectCitations(el.props.children, sources, nodeKey);
        return React.cloneElement(el, { key: nodeKey, children: newChildren } as React.HTMLAttributes<HTMLElement>);
      }
    }

    return child;
  });
}

/**
 * makeCitationWrapper — factory that creates a react-markdown component override
 * for a given HTML tag, injecting CitationChips in place of raw "[source: X]" markers.
 *
 * react-markdown v10 types each component as:
 *   ComponentType<JSX.IntrinsicElements[Key] & ExtraProps>
 * where ExtraProps = { node?: Element | undefined }.
 * We accept the union of all possible element props and strip `node` before forwarding.
 */
type AnyHtmlProps = React.HTMLAttributes<HTMLElement> &
  ExtraProps & { children?: React.ReactNode };

function makeCitationWrapper(
  Tag: keyof React.JSX.IntrinsicElements,
  sources: QuerySource[]
): React.FC<AnyHtmlProps> {
  // eslint-disable-next-line @typescript-eslint/no-unused-vars
  const Wrapped: React.FC<AnyHtmlProps> = ({ children, node, ...rest }) => {
    const injected = injectCitations(children, sources, Tag as string);
    return React.createElement(Tag, rest, injected);
  };
  Wrapped.displayName = `CitationWrapped_${Tag}`;
  return Wrapped;
}

/**
 * makeMarkdownComponents — returns a react-markdown `components` map that
 * injects citation chips into the text nodes of each rendered markdown element.
 *
 * We override the common container elements so that wherever the LLM may have
 * placed a [source: X] marker (inside a paragraph, a list item, a heading, etc.)
 * it is replaced with the correct CitationChip.
 *
 * The cast to Components is required because our AnyHtmlProps union is a supertype
 * of each element's specific prop type, which TypeScript's strict assignability
 * rejects — but at runtime the DOM elements only care about the subset they know.
 */
function makeMarkdownComponents(sources: QuerySource[]): Components {
  return {
    p: makeCitationWrapper("p", sources) as Components["p"],
    li: makeCitationWrapper("li", sources) as Components["li"],
    h1: makeCitationWrapper("h1", sources) as Components["h1"],
    h2: makeCitationWrapper("h2", sources) as Components["h2"],
    h3: makeCitationWrapper("h3", sources) as Components["h3"],
    h4: makeCitationWrapper("h4", sources) as Components["h4"],
    h5: makeCitationWrapper("h5", sources) as Components["h5"],
    h6: makeCitationWrapper("h6", sources) as Components["h6"],
    td: makeCitationWrapper("td", sources) as Components["td"],
    th: makeCitationWrapper("th", sources) as Components["th"],
    blockquote: makeCitationWrapper("blockquote", sources) as Components["blockquote"],
  };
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

  // Pill label: "Fundamentado en N fuentes" / "Fundamentado en 1 fuente"
  const pilLabel =
    sources.length === 1
      ? "Fundamentado en 1 fuente"
      : `Fundamentado en ${sources.length} fuentes`;

  // react-markdown components — inject citation chips into text nodes
  const mdComponents = makeMarkdownComponents(sources);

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

      {/* Answer — rendered as markdown with citation chips inline */}
      <div className="prose prose-sm max-w-none text-foreground leading-relaxed">
        {answer ? (
          <ReactMarkdown remarkPlugins={[remarkGfm]} components={mdComponents}>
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

      {/* Source citations — numbered cards, deduplicated by document URL */}
      <SourceGroupList sources={sources} />
    </div>
  );
}
