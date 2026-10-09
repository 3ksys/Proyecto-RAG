/**
 * citations.ts — Pure citation helper functions.
 *
 * Tasks: T1-07 (implementation for T1-06 + T1-08 RED tests)
 * Spec: R-CT-01, R-CT-02, R-CT-03, R-CT-04, R-CT-05
 *
 * Contract: groupSources keeps each QuerySource object whole, so the optional
 * `text` (fragmentos-en-panel-de-fuentes) reaches the sources panel; re-projecting
 * a chunk to { source_url, chunk_index } would silently drop it. Nothing links to
 * `source_url`: it only keys the grouping and feeds the derived title.
 * Title derived client-side from URL basename — NEVER reads title/excerpt/page.
 * NO side effects, NO imports of hooks/stores/HTTP.
 */

import type { QuerySource } from "@/types/api";

/**
 * SourceGroup — result of grouping QuerySources by document.
 * index: 1-based, assigned by first appearance of source_url.
 * title: derived from source_url basename via deriveSourceTitle.
 * chunks: all QuerySource objects with this source_url, in original order.
 */
export interface SourceGroup {
  index: number;
  source_url: string;
  title: string;
  chunks: QuerySource[];
}

/**
 * deriveSourceTitle(url) — Extract a human-readable title from a source URL.
 *
 * Algorithm:
 * 1. Try to parse as URL. On success:
 *    a. Strip query/hash (use pathname only)
 *    b. Get basename (last path segment after decodeURIComponent)
 *    c. If basename is empty → fall back to hostname
 * 2. On parse failure → return url as-is (already a plain string)
 */
export function deriveSourceTitle(url: string): string {
  try {
    const parsed = new URL(url);
    // pathname includes leading slash; strip query (URL already does this)
    const pathname = parsed.pathname;
    const parts = pathname.split("/").filter(Boolean);
    if (parts.length === 0) {
      // Root path "/" or empty → use hostname
      return parsed.hostname || url;
    }
    const raw = parts[parts.length - 1];
    try {
      return decodeURIComponent(raw);
    } catch {
      return raw;
    }
  } catch {
    // Not a valid URL → return as-is
    return url;
  }
}

// ---------------------------------------------------------------------------
// renderAnswerWithCitations
// ---------------------------------------------------------------------------

/**
 * A segment produced by renderAnswerWithCitations.
 * type 'text' → plain answer text.
 * type 'cite' → an inline citation resolved to a 1-based index.
 */
export type AnswerSegment =
  | { type: "text"; value: string }
  | { type: "cite"; n: number };

/**
 * Regex that matches both "[source: X]" and "[source_url: X]".
 * Case-insensitive, spaces-tolerant around keyword, colon, and value.
 * Capture group 1 = the X value (trimmed by the outer code).
 */
const CITATION_REGEX =
  /\[\s*source(?:_url)?\s*:\s*(.*?)\s*\]/gi;

/**
 * Safety net for "(source: X)" / "(source_url: X)" / "(fuente: X)" — the form the
 * generator emitted before its prompt named the bracket marker, still present in
 * persisted answers. X MAY hold one level of balanced parentheses
 * ("informe (1).pdf"): the marker ends at the parenthesis closing the opening one.
 * Unlike the bracket form, an unresolved match is LEFT AS TEXT, untouched.
 */
const PARENTHESIZED_CITATION_REGEX =
  /\(\s*(?:source(?:_url)?|fuente)\s*:\s*((?:[^()]|\([^()]*\))*?)\s*\)/gi;

/**
 * Both forms in one left-to-right pass. Group 1 = bracket X, group 2 = paren X.
 */
const ANY_CITATION_REGEX = new RegExp(
  `${CITATION_REGEX.source}|${PARENTHESIZED_CITATION_REGEX.source}`,
  "gi"
);

/**
 * resolveSourceIndex(x, groups) — find the SourceGroup whose source_url matches X.
 *
 * Matching priority (case-insensitive), one full pass over ALL groups per rule;
 * the first rule with a hit wins, so an exact title in a later group beats a
 * loose match in an earlier one ("manual.pdf" vs "Copia_de_manual.pdf"):
 *   1. deriveSourceTitle(source_url) === x
 *   2. source_url includes x
 *   3. x includes deriveSourceTitle(source_url)
 *
 * Returns the group if found, undefined otherwise. An empty or whitespace-only
 * X NEVER resolves, in either marker form.
 */
function resolveSourceIndex(
  x: string,
  groups: ReturnType<typeof groupSources>
): ReturnType<typeof groupSources>[number] | undefined {
  const xLower = x.trim().toLowerCase();
  // An empty X would match every group ("".includes("") is true): never resolve.
  if (xLower === "") return undefined;
  const rules: ReadonlyArray<(title: string, urlLower: string) => boolean> = [
    (title) => title === xLower,
    (_title, urlLower) => urlLower.includes(xLower),
    (title) => xLower.includes(title),
  ];
  for (const rule of rules) {
    const hit = groups.find((group) =>
      rule(group.title.toLowerCase(), group.source_url.toLowerCase())
    );
    if (hit) return hit;
  }
  return undefined;
}

/**
 * renderAnswerWithCitations(answer, sources) — Parse the LLM answer and replace
 * "[source: X]" / "[source_url: X]" markers with typed segments, plus the
 * parenthesized net "(source: X)" / "(source_url: X)" / "(fuente: X)"
 * (chat-query §las-citas-inline-aceptan-corchetes-y-parentesis-resueltos).
 *
 * - Matched marker → { type: 'cite', n } — `n` is all the chip needs: it opens
 *   the sources panel on group `n`; nothing links to `source_url`.
 * - Unmatched bracket marker → DROPPED (removed from output as noise)
 * - Unmatched parenthesized marker → kept as plain text, verbatim
 * - Text between markers → { type: 'text', value }
 * - Empty string text segments are filtered out.
 * - Numbering agrees with groupSources() (first-appearance order).
 *
 * PURE: no side effects, no hooks, no HTTP.
 */
export function renderAnswerWithCitations(
  answer: string,
  sources: QuerySource[]
): AnswerSegment[] {
  return scanAnswer(answer, sources).filter(
    (segment): segment is AnswerSegment => segment.type !== "unresolved"
  );
}

/** An unresolved BRACKET marker, with its original text (see tokenizeCitations). */
type ScannedSegment = AnswerSegment | { type: "unresolved"; raw: string };

/**
 * scanAnswer — the single left-to-right pass behind renderAnswerWithCitations and
 * tokenizeCitations. Same rules; an unresolved bracket is reported as `unresolved`
 * (with its raw text) instead of vanishing, so each caller decides what it becomes.
 */
function scanAnswer(answer: string, sources: QuerySource[]): ScannedSegment[] {
  const groups = groupSources(sources);
  const segments: ScannedSegment[] = [];

  let lastIndex = 0;
  // Reset regex state (global flag keeps lastIndex between calls otherwise)
  ANY_CITATION_REGEX.lastIndex = 0;

  let match: RegExpExecArray | null;
  while ((match = ANY_CITATION_REGEX.exec(answer)) !== null) {
    const matchStart = match.index;
    const matchEnd = matchStart + match[0].length;
    const isBracket = match[1] !== undefined;
    const rawX = (isBracket ? match[1] : match[2]).trim();

    // Try to resolve the citation
    const group = resolveSourceIndex(rawX, groups);

    // Unresolved parenthesis → leave it in the running text, untouched.
    if (!group && !isBracket) continue;

    // Push text before this marker
    if (matchStart > lastIndex) {
      segments.push({ type: "text", value: answer.slice(lastIndex, matchStart) });
    }

    segments.push(
      group ? { type: "cite", n: group.index } : { type: "unresolved", raw: match[0] }
    );

    lastIndex = matchEnd;
  }

  // Remaining text after last marker
  if (lastIndex < answer.length) {
    segments.push({ type: "text", value: answer.slice(lastIndex) });
  }

  return segments;
}

// ---------------------------------------------------------------------------
// Citation tokens — citations are resolved BEFORE markdown (citas-antes-del-markdown,
// chat-query §render-answer-y-sources-como-citaciones)
// ---------------------------------------------------------------------------

/**
 * Delimiters of a citation token. Both are Unicode punctuation (category Po) with no
 * markdown meaning. CommonMark decides whether `_x_` next to a token is emphasis by
 * whether that neighbour is punctuation, and the original marker opens and closes
 * with punctuation (`[` / `]`) too. A Private Use character is NOT punctuation: it
 * turned `_importante_` glued to a citation into plain text.
 */
export const CITATION_TOKEN_OPEN = "\u2E00";
export const CITATION_TOKEN_CLOSE = "\u2E01";

/** Marks an UNRESOLVED token: `OPEN u{k} CLOSE`, `k` indexing `TokenizedAnswer.unresolved`. */
const UNRESOLVED_TOKEN_MARK = "u";

/** Group 1 = the unresolved mark (or ""), group 2 = `n` (a group) or `k` (side table). */
const CITATION_TOKEN_REGEX = /\u2E00(u?)(\d+)\u2E01/g;

/** The answer react-markdown receives, plus the side table of unresolved markers. */
export interface TokenizedAnswer {
  markdown: string;
  /** Original text of each unresolved bracket marker, indexed by its token's `k`. */
  unresolved: readonly string[];
}

/**
 * tokenizeCitations(answer, sources) — the RAW answer, ready for react-markdown.
 *
 * Scans the whole answer with renderAnswerWithCitations' rules, so a Drive filename
 * with `_…_` pairs is matched before markdown can split it into emphasis. Every `cite`
 * segment becomes a markdown-inert token carrying its group index; every `text`
 * segment is kept byte for byte (an unresolved parenthesis stays there as text).
 *
 * An unresolved BRACKET marker is NOT deleted: deleting it took the punctuation `[`/`]`
 * away from an emphasis delimiter next to it (`**firmado [source: ghost.pdf]**` stopped
 * being bold). It becomes an unresolved token with the same punctuation delimiters,
 * and its original text goes to the side table; splitCitationTokens decides what it shows.
 */
export function tokenizeCitations(answer: string, sources: QuerySource[]): TokenizedAnswer {
  const unresolved: string[] = [];
  const markdown = scanAnswer(answer, sources)
    .map((segment) => {
      if (segment.type === "text") return segment.value;
      if (segment.type === "cite") {
        return `${CITATION_TOKEN_OPEN}${segment.n}${CITATION_TOKEN_CLOSE}`;
      }
      unresolved.push(segment.raw);
      const k = unresolved.length - 1;
      return `${CITATION_TOKEN_OPEN}${UNRESOLVED_TOKEN_MARK}${k}${CITATION_TOKEN_CLOSE}`;
    })
    .join("");
  return { markdown, unresolved };
}

/**
 * splitCitationTokens(text, groupCount, unresolved, verbatim) — the inverse step,
 * applied to each text node that react-markdown renders: tokens become `cite`
 * segments, everything else `text`. An unresolved token renders as NOTHING in prose
 * (the bracket marker is dropped, its rule since before this change) and as its
 * ORIGINAL text when `verbatim` — inside code, which shows what the answer said. A
 * resolved token is a chip in both. A stray delimiter without its
 * pair, or a token that does not index this answer — `n` outside 1..groupCount, `k`
 * outside the side table, e.g. one the answer already carried — stays text.
 */
export function splitCitationTokens(
  text: string,
  groupCount: number,
  unresolved: readonly string[] = [],
  verbatim = false
): AnswerSegment[] {
  const segments: AnswerSegment[] = [];
  let lastIndex = 0;
  CITATION_TOKEN_REGEX.lastIndex = 0;
  let match: RegExpExecArray | null;
  while ((match = CITATION_TOKEN_REGEX.exec(text)) !== null) {
    const isUnresolved = match[1] === UNRESOLVED_TOKEN_MARK;
    const n = Number(match[2]);
    // Not one of ours: leave it in the running text, untouched.
    if (isUnresolved ? n >= unresolved.length : n < 1 || n > groupCount) continue;
    if (match.index > lastIndex) {
      segments.push({ type: "text", value: text.slice(lastIndex, match.index) });
    }
    if (!isUnresolved) segments.push({ type: "cite", n });
    else if (verbatim) segments.push({ type: "text", value: unresolved[n] });
    lastIndex = match.index + match[0].length;
  }
  if (lastIndex < text.length) {
    segments.push({ type: "text", value: text.slice(lastIndex) });
  }
  return segments;
}

// ---------------------------------------------------------------------------

/**
 * groupSources(sources) — Deduplicate QuerySources by source_url.
 *
 * - Dedup: multiple chunks from the same document collapse into one SourceGroup.
 * - Ordering: groups sorted by first appearance of source_url in the input array.
 * - Index: 1-based, assigned by first appearance.
 * - Empty input → empty output.
 * - Each chunk is kept as it arrived: `text` survives when present and stays
 *   ABSENT (never "") for legacy turns, whose card shows a fallback copy.
 */
export function groupSources(sources: QuerySource[]): SourceGroup[] {
  if (sources.length === 0) return [];

  const seen = new Map<string, SourceGroup>();
  const order: string[] = [];

  for (const source of sources) {
    const url = source.source_url;
    if (!seen.has(url)) {
      const index = order.length + 1; // 1-based
      order.push(url);
      seen.set(url, {
        index,
        source_url: url,
        title: deriveSourceTitle(url),
        chunks: [],
      });
    }
    seen.get(url)!.chunks.push({ ...source });
  }

  return order.map((url) => seen.get(url)!);
}

// ---------------------------------------------------------------------------
// Partial-citation hold-back — streaming-e-hilo-de-conversacion (design.md D9,
// chat-query §el-texto-streameado-se-muestra-y-el-final-lo-reemplaza)
// ---------------------------------------------------------------------------

/** A held tail LONGER than this is released as text: a stray `[` never swallows the answer. */
export const PARTIAL_CITATION_HOLD_LIMIT = 300;

/** The keywords a parenthesized marker can open with (`PARENTHESIZED_CITATION_REGEX`). */
const PARENTHESIZED_MARKER_KEYWORDS = ["source_url:", "source:", "fuente:"];

/**
 * Could `tail` (starting at an unclosed `(`) still become a parenthesized marker?
 * True while what follows the `(` is a prefix of a keyword, or already a keyword:
 * `(`, `(sour`, `(fuente: manual`. False for ordinary prose such as `(por ejemplo`,
 * which must keep rendering as it arrives.
 */
function isParenthesizedMarkerInProgress(tail: string): boolean {
  const rest = tail.slice(1).trimStart().toLowerCase();
  return PARENTHESIZED_MARKER_KEYWORDS.some(
    (keyword) => keyword.startsWith(rest) || rest.startsWith(keyword)
  );
}

/**
 * The part of a STREAMED answer that is safe to render now: everything except a
 * citation marker still being written at the tail. Cut from the last `[` with no `]`
 * after it, or from the last `(` with no `)` after it that is becoming a
 * `(source:` / `(fuente:` marker; the cut tail is shown once it closes. A tail longer
 * than `limit` is released whole, so a bracket that never closes cannot hide the text.
 *
 * Runs BEFORE `tokenizeCitations` (citas-antes-del-markdown is unchanged): the visible
 * prefix is then rendered by the same renderer as a final answer. Only the in-flight
 * text goes through here — the `final` answer replaces it and is never held back.
 */
export function holdBackPartialCitation(text: string, limit = PARTIAL_CITATION_HOLD_LIMIT): string {
  const bracket = text.lastIndexOf("[");
  const bracketOpen = bracket !== -1 && text.indexOf("]", bracket) === -1;
  const paren = text.lastIndexOf("(");
  const parenOpen =
    paren !== -1 &&
    text.indexOf(")", paren) === -1 &&
    isParenthesizedMarkerInProgress(text.slice(paren));
  // Earliest open marker first; one whose tail is already past the limit is released,
  // and a later one (inside it) may still be held.
  const cuts = [bracketOpen ? bracket : -1, parenOpen ? paren : -1]
    .filter((i) => i !== -1)
    .sort((a, b) => a - b);
  const cut = cuts.find((i) => text.length - i <= limit);
  return cut === undefined ? text : text.slice(0, cut);
}
