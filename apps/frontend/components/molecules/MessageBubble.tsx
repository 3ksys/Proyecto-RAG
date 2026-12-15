/**
 * MessageBubble.tsx — Pure molecule component.
 *
 * Renders the full query response:
 *   - "Fundamentado en N fuentes" pill ABOVE answer when sources.length > 0; N is the
 *     number of DOCUMENTS (groupSources), not of fragments
 *   - answer: rendered as MARKDOWN (react-markdown + remark-gfm) with inline
 *     [source: X] / [source_url: X] markers replaced by round Secondary [n] chips
 *     (raw "[source: X]" never shown, raw "**" / "##" never shown). The chip is NEVER
 *     a link (`source_url` is a file name, not a navigable URL): with `onOpenSources`
 *     wired it is a `<button aria-label="Ver fragmento {n} en Fuentes">` that calls
 *     `onOpenSources(n)` so the drawer opens on group n; without it, an inert badge
 *     (`<span>`, no role, not focusable). fragmentos-en-panel-de-fuentes.
 *     Citations are resolved on the RAW answer BEFORE markdown (citas-antes-del-markdown):
 *     `tokenizeCitations` swaps each resolved marker for an inert token, react-markdown
 *     parses that, and the wrappers swap tokens for chips. Resolving after markdown let
 *     a Drive filename's `_…_` pairs split the marker into emphasis.
 *   - sources as numbered SourceGroupList cards (deduped by URL, 1-based index)
 *     — inline ONLY when no drawer is wired (see Fase 8 note below)
 *   - ConfidenceBadge + UsageBadge (unless `actions` is provided — see below)
 *   - "Sin contexto de fuentes" notice when confidence===0 && sources===[] && answer!=null
 *
 * SINGLE SANCTIONED LINK EXCEPTION (inventario-documentos-por-cliente, chat-query
 * §render-answer-y-sources-como-citaciones): an answer's markdown link whose href is
 * EXACTLY `#kb-source/<uuid>` (`KB_SOURCE_HREF`, anchored at both ends) is the internal
 * download token of a client-document inventory. It is never an `<a>`: with
 * `onDownloadSource` a `<button>` that calls it with the id, without it inert text.
 * Every other href — including a near-miss fragment — renders as before.
 *
 * Fase 7 (WU-7b) additive props (design.md Decisión 3 — "sin props = DOM de hoy",
 * every prior consumer/test keeps working unmodified):
 *   - `onOpenSources?: (group?: number) => void`: turns the pill from a plain
 *     `<span>` into a `<button>` that calls back WITHOUT a group (`ChatPanel` opens the
 *     single `SourcesDrawer` mounted at its root — Decisión 4), and turns every
 *     citation chip into a button that calls back WITH its group `n`. Omitted =>
 *     today's non-interactive pill and inert chips.
 *   - `actions?`: when provided, REPLACES the `ConfidenceBadge`+`UsageBadge` row
 *     entirely instead of rendering alongside it. `ChatPanel` passes
 *     `AnswerFeedbackControls` here, whose own ⓘ tooltip already re-presents the same
 *     confidence/usage data (Decisión 6) — showing both rows would duplicate the same
 *     information. Omitted => today's badge row.
 *
 * Fase 8 closes the gap Fase 7 declared: the inline `SourceGroupList` is now
 * SUPPRESSED whenever `onOpenSources` is wired. Those numbered cards are the
 * drawer's content, so rendering both showed the same sources twice. Figma's
 * "Respondido" state (`1873:18676`) shows ONLY the collapsed
 * "Fundamentado en N fuentes >" affordance in the bubble. Without the prop the
 * cards still render inline — "sin props = DOM de hoy" holds unchanged.
 *
 * Tasks: T1-12, T1-23, T3-04, Fase 7 (WU-7b) 7.3, fragmentos-en-panel-de-fuentes 1.14
 * Spec: render-answer-y-sources-como-citaciones + frontera-arquitectonica-componentes-puros
 *       R-CT-01, R-CT-02, R-ST-02, answer-sources-drawer-opens-without-new-fetch,
 *       la-cita-inline-abre-el-panel-en-su-grupo
 * Props: answer, sources, confidence, usage?, onOpenSources?, onDownloadSource?, actions? — pure, no store
 * access, no HTTP.
 */

import React from "react";
import ReactMarkdown from "react-markdown";
import type { Components, ExtraProps } from "react-markdown";
import remarkGfm from "remark-gfm";
import { ChevronRight, TextSearch } from "lucide-react";
import { groupSources, splitCitationTokens, tokenizeCitations } from "@/lib/citations";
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
  /**
   * Turns the "Fundamentado en N fuentes" pill into a button (Fase 7/WU-7b) that calls
   * it with no group, and each citation chip into a button that calls it with its
   * group `n` (fragmentos-en-panel-de-fuentes).
   */
  onOpenSources?: (group?: number) => void;
  /**
   * Called with the `source_id` of an inventory download token (`#kb-source/<uuid>`).
   * Present => the token is a download `<button>`; absent => inert text.
   */
  onDownloadSource?: (sourceId: string) => void;
  /** Replaces the ConfidenceBadge+UsageBadge row when provided (Fase 7/WU-7b). */
  actions?: React.ReactNode;
}

/** Opens the sources panel on a citation's group; absent when no panel is wired. */
type OpenCitation = ((group: number) => void) | undefined;

/** Starts a download for an inventory token's source id; absent when none is wired. */
type DownloadSource = ((sourceId: string) => void) | undefined;

/**
 * The ONLY link shape MessageBubble intercepts. Anchored at BOTH ends: `^` rejects a
 * prefixed href, `$` rejects `/extra` or any suffix. The capture group is the id.
 */
const KB_SOURCE_HREF = /^#kb-source\/([0-9a-f-]{36})$/;

/** Plain text of a React subtree — for the button's accessible name. */
function textOf(node: React.ReactNode): string {
  if (typeof node === "string" || typeof node === "number") return String(node);
  if (Array.isArray(node)) return node.map(textOf).join("");
  if (React.isValidElement(node)) return textOf((node.props as { children?: React.ReactNode }).children);
  return "";
}

const LINK_CLASS = "text-primary underline";

/**
 * Markdown link renderer: the inventory token becomes a download button (or inert text),
 * any other href keeps today's styled `<a>`.
 */
function makeLink(onDownload: DownloadSource): React.FC<AnyHtmlProps> {
  // eslint-disable-next-line @typescript-eslint/no-unused-vars
  const Link: React.FC<AnyHtmlProps> = ({ children, node, ...rest }) => {
    const href = (rest as React.AnchorHTMLAttributes<HTMLAnchorElement>).href;
    const match = href === undefined ? null : KB_SOURCE_HREF.exec(href);
    if (!match) {
      return React.createElement(
        "a",
        { ...rest, className: mergeClass(LINK_CLASS, rest.className) },
        children
      );
    }
    if (!onDownload) return <span>{children}</span>;
    return (
      <button
        type="button"
        aria-label={`Descargar ${textOf(children)}`}
        onClick={() => onDownload(match[1])}
        className={`${LINK_CLASS} text-left focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring`}
      >
        {children}
      </button>
    );
  };
  Link.displayName = "KbSourceLink";
  return Link;
}

/** What a text node needs to resolve its tokens: the groups, and the unresolved side table. */
interface CitationTokens {
  groupCount: number;
  unresolved: readonly string[];
}

// rebrand-tekiio-ui (chat-query §render-answer-y-sources-como-citaciones): a round
// Secondary badge in the text flow, no superscript.
const CHIP_CLASS =
  "mx-0.5 inline-flex h-4 min-w-4 items-center justify-center rounded-full bg-accent px-1 align-middle text-label-sm text-accent-foreground";

/**
 * CitationChip — round Secondary [n] badge for an inline citation. Never a link:
 * a button that opens the panel on group `n` when a panel is wired, an inert badge
 * otherwise.
 */
function CitationChip({ n, onOpen }: { n: number; onOpen: OpenCitation }) {
  if (!onOpen) {
    return (
      <span data-testid={`cite-chip-${n}`} className={CHIP_CLASS}>
        {n}
      </span>
    );
  }
  return (
    <button
      type="button"
      data-testid={`cite-chip-${n}`}
      aria-label={`Ver fragmento ${n} en Fuentes`}
      onClick={() => onOpen(n)}
      className={`${CHIP_CLASS} transition-colors hover:bg-accent/90 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring`}
    >
      {n}
    </button>
  );
}

/**
 * segmentsToNodes — convert AnswerSegment[] into React nodes.
 * Text segments → plain strings; cite segments → CitationChip.
 * keyPrefix is used to scope React keys when called from different node types.
 */
function segmentsToNodes(
  segments: AnswerSegment[],
  keyPrefix: string,
  onOpen: OpenCitation
): React.ReactNode {
  return segments.map((seg, i) => {
    if (seg.type === "text") {
      return seg.value ? <React.Fragment key={`${keyPrefix}-t${i}`}>{seg.value}</React.Fragment> : null;
    }
    return <CitationChip key={`${keyPrefix}-c${i}`} n={seg.n} onOpen={onOpen} />;
  });
}

/**
 * injectCitations — walk React children produced by react-markdown and replace
 * the citation tokens in string children (see `tokenizeCitations`) with CitationChip
 * nodes. A token whose group is not in 1..groupCount stays text. An unresolved token
 * renders as nothing, except inside code (`inCode`, set on entering a `code`
 * element — inline or a block's), where it is the marker's original text.
 *
 * XSS-safe: we NEVER use rehype-raw or dangerouslySetInnerHTML.
 * We only create React elements — no raw HTML injection.
 */
function injectCitations(
  children: React.ReactNode,
  tokens: CitationTokens,
  keyPrefix: string,
  onOpen: OpenCitation,
  inCode = false
): React.ReactNode {
  return React.Children.map(children, (child, idx) => {
    const nodeKey = `${keyPrefix}-${idx}`;

    // String node — replace citation tokens (tokenizeCitations ran on the raw answer)
    if (typeof child === "string") {
      const segments = splitCitationTokens(child, tokens.groupCount, tokens.unresolved, inCode);
      // If nothing changed (no tokens), return original string for efficiency
      if (segments.length === 1 && segments[0].type === "text" && segments[0].value === child) {
        return child;
      }
      return segmentsToNodes(segments, nodeKey, onOpen);
    }

    // React element — recurse into its children
    if (React.isValidElement(child)) {
      const el = child as React.ReactElement<{ children?: React.ReactNode }>;
      if (el.props.children != null) {
        const newChildren = injectCitations(
          el.props.children,
          tokens,
          nodeKey,
          onOpen,
          inCode || el.type === CodeElement
        );
        return React.cloneElement(el, { key: nodeKey, children: newChildren } as React.HTMLAttributes<HTMLElement>);
      }
    }

    return child;
  });
}

/**
 * makeCitationWrapper — factory that creates a react-markdown component override
 * for a given HTML tag, injecting CitationChips in place of citation tokens.
 *
 * react-markdown v10 types each component as:
 *   ComponentType<JSX.IntrinsicElements[Key] & ExtraProps>
 * where ExtraProps = { node?: Element | undefined }.
 * We accept the union of all possible element props and strip `node` before forwarding.
 */
type AnyHtmlProps = React.HTMLAttributes<HTMLElement> &
  ExtraProps & { children?: React.ReactNode };

/** Keeps react-markdown's own classes (`language-*`, gfm task-list classes) next to ours. */
function mergeClass(ours: string | undefined, theirs: string | undefined): string | undefined {
  return [ours, theirs].filter(Boolean).join(" ") || undefined;
}

function makeCitationWrapper(
  Tag: keyof React.JSX.IntrinsicElements,
  tokens: CitationTokens,
  className: string | undefined,
  onOpen: OpenCitation
): React.FC<AnyHtmlProps> {
  // eslint-disable-next-line @typescript-eslint/no-unused-vars
  const Wrapped: React.FC<AnyHtmlProps> = ({ children, node, ...rest }) => {
    const injected = injectCitations(children, tokens, Tag as string, onOpen);
    return React.createElement(Tag, { ...rest, className: mergeClass(className, rest.className) }, injected);
  };
  Wrapped.displayName = `CitationWrapped_${Tag}`;
  return Wrapped;
}

/**
 * makeMarkdownComponents — returns a react-markdown `components` map that
 * injects citation chips into the text nodes of each rendered markdown element.
 *
 * We override the common container elements so that wherever the LLM may have
 * placed a [source: X] marker (inside a paragraph, a list item, a heading, a code
 * block, etc.) its token is replaced with the correct CitationChip.
 *
 * The cast to Components is required because our AnyHtmlProps union is a supertype
 * of each element's specific prop type, which TypeScript's strict assignability
 * rejects — but at runtime the DOM elements only care about the subset they know.
 */
/**
 * Typographic hierarchy, declared per element (chat-markdown-y-desborde, chat-query
 * §render-answer-y-sources-como-citaciones). The container used to say `prose
 * prose-sm`, but `@tailwindcss/typography` is not installed: `prose` was a no-op and
 * Tailwind's preflight stripped heading sizes and list bullets. Headings are bold at
 * body size (Figma: Inter, not Wix Madefor). Tokens only — no color literals.
 */
const HEADING_CLASS = "mb-1 mt-4 text-body-lg font-bold first:mt-0";
const LIST_CLASS = "mb-2 pl-6 marker:text-muted-foreground last:mb-0";
const CELL_CLASS = "border border-border px-2 py-1 text-left align-top";

/** Plain (citation-free) element with a fixed class; `node` is react-markdown's hast node. */
function makeStyled(Tag: keyof React.JSX.IntrinsicElements, className: string): React.FC<AnyHtmlProps> {
  // eslint-disable-next-line @typescript-eslint/no-unused-vars
  const Styled: React.FC<AnyHtmlProps> = ({ children, node, ...rest }) =>
    React.createElement(Tag, { ...rest, className: mergeClass(className, rest.className) }, children);
  Styled.displayName = `Styled_${Tag}`;
  return Styled;
}

/**
 * Inline code is tinted; inside a `pre` the block already carries the tint. One
 * module-level type, so injectCitations can tell it is entering code by identity.
 */
const CodeElement = makeStyled("code", "rounded bg-muted px-1");

/** A wide table scrolls inside its own wrapper instead of widening the answer. */
// eslint-disable-next-line @typescript-eslint/no-unused-vars
const ScrollableTable: React.FC<AnyHtmlProps> = ({ children, node, ...rest }) => (
  <div className="mb-2 overflow-x-auto last:mb-0">
    <table {...(rest as React.TableHTMLAttributes<HTMLTableElement>)} className="border-collapse">
      {children}
    </table>
  </div>
);

function makeMarkdownComponents(
  tokens: CitationTokens,
  onOpen: OpenCitation,
  onDownload: DownloadSource
): Components {
  const cite = (Tag: keyof React.JSX.IntrinsicElements, className: string) =>
    makeCitationWrapper(Tag, tokens, className, onOpen);
  return {
    p: cite("p", "mb-2 last:mb-0") as Components["p"],
    li: cite("li", "mt-1") as Components["li"],
    h1: cite("h1", HEADING_CLASS) as Components["h1"],
    h2: cite("h2", HEADING_CLASS) as Components["h2"],
    h3: cite("h3", HEADING_CLASS) as Components["h3"],
    h4: cite("h4", HEADING_CLASS) as Components["h4"],
    h5: cite("h5", HEADING_CLASS) as Components["h5"],
    h6: cite("h6", HEADING_CLASS) as Components["h6"],
    td: cite("td", CELL_CLASS) as Components["td"],
    th: cite("th", `${CELL_CLASS} font-bold`) as Components["th"],
    blockquote: cite(
      "blockquote",
      "mb-2 border-l-2 border-border pl-3 text-muted-foreground last:mb-0"
    ) as Components["blockquote"],
    ul: makeStyled("ul", `list-disc ${LIST_CLASS}`) as Components["ul"],
    ol: makeStyled("ol", `list-decimal ${LIST_CLASS}`) as Components["ol"],
    strong: makeStyled("strong", "font-bold") as Components["strong"],
    em: makeStyled("em", "italic") as Components["em"],
    code: CodeElement as Components["code"],
    // A top-level code block is a citation container too (citas-antes-del-markdown):
    // a token there becomes a chip, as it already did in inline code.
    pre: cite(
      "pre",
      "mb-2 overflow-x-auto rounded-lg bg-muted p-3 last:mb-0 [&>code]:bg-transparent [&>code]:px-0"
    ) as Components["pre"],
    table: ScrollableTable as Components["table"],
    // `href` is whatever react-markdown's default `urlTransform` left (a `javascript:`
    // URL is emptied); only the styling is added — the single new kind is the exact
    // `#kb-source/<uuid>` download token (see `makeLink`).
    a: makeLink(onDownload) as Components["a"],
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
export function MessageBubble({
  answer,
  sources,
  confidence,
  usage,
  onOpenSources,
  onDownloadSource,
  actions,
}: MessageBubbleProps) {
  // R-ST-02: "Sin contexto de fuentes" — no KB context was found
  const noContext = confidence === 0 && sources.length === 0 && answer !== null;
  const hasSources = sources.length > 0;

  // Pill label: "Fundamentado en N fuentes" / "Fundamentado en 1 fuente".
  // N counts DOCUMENTS, with the same grouping the sources panel numbers
  // (chat-query §el-pill-de-fuentes-cuenta-documentos): `sources` holds one entry
  // per FRAGMENT, so `sources.length` said "10 fuentes" over a panel showing 4.
  const documentCount = groupSources(sources).length;
  const pilLabel =
    documentCount === 1
      ? "Fundamentado en 1 fuente"
      : `Fundamentado en ${documentCount} fuentes`;

  // react-markdown components — inject citation chips into text nodes.
  //
  // MEMOIZED on purpose: every call builds NEW component types, and a new type makes
  // React remount the whole markdown subtree. Opening the drawer re-renders the
  // caller, so an unmemoized map replaced the very chip that opened it, and closing
  // the drawer returned focus to a detached node (la-cita-inline-abre-el-panel-en-su-
  // grupo). The callback goes through a ref so a caller's inline arrow — a new
  // identity every render — does not defeat the memo; only gaining or losing the
  // panel changes what a chip IS (button vs inert badge).
  const onOpenSourcesRef = React.useRef(onOpenSources);
  React.useEffect(() => {
    onOpenSourcesRef.current = onOpenSources;
  });
  const hasSourcesPanel = onOpenSources !== undefined;
  // Same ref pattern for the download callback: only its presence changes what the
  // token IS (button vs inert text), so only presence is a memo dependency.
  const onDownloadSourceRef = React.useRef(onDownloadSource);
  React.useEffect(() => {
    onDownloadSourceRef.current = onDownloadSource;
  });
  const hasDownload = onDownloadSource !== undefined;
  // Citations are resolved on the RAW answer, BEFORE markdown (citas-antes-del-markdown):
  // a Drive filename's `_…_` pairs would otherwise be parsed as emphasis and split the
  // marker across nodes. react-markdown receives inert tokens; the wrappers swap them
  // for chips (or, for an unresolved marker, for nothing — verbatim text inside code).
  const tokenized = React.useMemo(
    () => tokenizeCitations(answer ?? "", sources),
    [answer, sources]
  );
  // The side table keys the memo by CONTENT: a caller passing a new `sources` array
  // with the same answer must not remount the subtree (see the memo note above).
  const unresolvedKey = JSON.stringify(tokenized.unresolved);
  const mdComponents = React.useMemo(
    () =>
      makeMarkdownComponents(
        { groupCount: documentCount, unresolved: JSON.parse(unresolvedKey) as string[] },
        hasSourcesPanel ? (group: number) => onOpenSourcesRef.current?.(group) : undefined,
        hasDownload ? (sourceId: string) => onDownloadSourceRef.current?.(sourceId) : undefined
      ),
    [documentCount, hasSourcesPanel, hasDownload, unresolvedKey]
  );

  return (
    // rebrand-tekiio-ui: the answer has NO card — text straight on the page background.
    // `min-w-0` here and on the answer + `break-words` (chat-markdown-y-desborde): a long
    // unbroken filename wraps instead of pushing the width.
    <div className="flex min-w-0 flex-col gap-2 px-5 py-2.5">
      {/* "Fundamentado en N fuentes" pill — ABOVE answer, only when sources > 0.
          onOpenSources omitted => plain span (today's DOM); provided => button that
          opens the SourcesDrawer (Fase 7/WU-7b, design.md Decisión 3/4). */}
      {hasSources &&
        (onOpenSources ? (
          <button
            type="button"
            data-testid="fuentes-pill"
            // No group: the pill opens the panel at its top. Passing the handler
            // bare would hand it the click event as a "group".
            onClick={() => onOpenSources()}
            className="inline-flex w-fit items-center gap-1 rounded-lg text-label-lg text-accent transition-colors hover:bg-accent/8 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
          >
            <TextSearch className="h-5 w-5" aria-hidden="true" />
            {pilLabel}
            <ChevronRight className="h-4 w-4" aria-hidden="true" />
          </button>
        ) : (
          <span
            data-testid="fuentes-pill"
            className="inline-flex w-fit items-center gap-1 text-label-lg text-accent"
          >
            {pilLabel}
          </span>
        ))}

      {/* Answer — rendered as markdown with citation chips inline */}
      <div className="min-w-0 break-words text-body-lg text-foreground">
        {answer ? (
          <ReactMarkdown remarkPlugins={[remarkGfm]} components={mdComponents}>
            {tokenized.markdown}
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

      {/* Confidence + usage badges — replaced entirely by `actions` when provided
          (Fase 7/WU-7b, design.md Decisión 3/6) */}
      {actions ?? (
        <div className="flex flex-wrap items-center gap-2">
          <ConfidenceBadge confidence={confidence} />
          <UsageBadge usage={usage ?? null} />
        </div>
      )}

      {/* Source citations — numbered cards, deduplicated by document URL.
          Suppressed when `onOpenSources` is wired: those cards are the drawer's
          content, and rendering both would show the same sources twice. */}
      {!onOpenSources && <SourceGroupList sources={sources} />}
    </div>
  );
}
