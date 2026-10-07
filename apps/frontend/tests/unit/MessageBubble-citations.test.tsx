/**
 * MessageBubble-citations.test.tsx — Strict TDD (RED first)
 *
 * Tasks: T3-04 (RED) — [n] chips in answer + "Fundamentado en N fuentes" pill
 * Spec:
 *   - Answer body rendered via renderAnswerWithCitations: [n] markers become
 *     clickable <sup> chips (teal) INSTEAD of raw "[source: X]" text
 *   - "Fundamentado en N fuentes" pill shown ABOVE answer when sources.length > 0;
 *     N counts documents (groupSources), not fragments — see the last describe
 *   - Pill hidden when sources.length === 0
 *   - "Sin contexto de fuentes" notice still shown when confidence===0 && no sources
 *   - Existing source-group cards below answer still work (SourceGroupList)
 */

import { describe, it, expect, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import { MessageBubble } from "@/components/molecules/MessageBubble";
import type { QuerySource } from "@/types/api";

const sources: QuerySource[] = [
  { source_url: "s3://b/report.pdf", chunk_index: 0 },
  { source_url: "s3://b/notes.pdf", chunk_index: 1 },
];

describe("MessageBubble — citations [n] + pill (T3-04)", () => {
  // T3-04-a: [n] superscript chip rendered for matched source markers
  it("test_inline_cite_chip_rendered_not_raw_text", () => {
    render(
      <MessageBubble
        answer="See [source: report.pdf] for details."
        sources={sources}
        confidence={0.8}
      />
    );
    // Raw "[source: report.pdf]" must NOT appear in DOM
    expect(screen.queryByText(/\[source:/i)).not.toBeInTheDocument();
    // A superscript cite chip with "1" must appear
    const citeChip = screen.getByTestId("cite-chip-1");
    expect(citeChip).toBeInTheDocument();
    expect(citeChip).toHaveTextContent("1");
  });

  // T3-04-b: multiple [n] chips, each with correct index
  it("test_multiple_cite_chips_correct_index", () => {
    render(
      <MessageBubble
        answer="From [source: report.pdf] and [source: notes.pdf] we learn."
        sources={sources}
        confidence={0.9}
      />
    );
    expect(screen.getByTestId("cite-chip-1")).toHaveTextContent("1");
    expect(screen.getByTestId("cite-chip-2")).toHaveTextContent("2");
  });

  // citas-con-parentesis: an answer persisted before the generator named the
  // bracket marker carries "(source: X)"; reopening it must show the chip.
  it("test_persisted_answer_with_parenthesized_source_renders_a_chip", () => {
    const { container } = render(
      <MessageBubble
        answer="Primero, instalá la app (source: a.pdf)."
        sources={[{ source_url: "a.pdf", chunk_index: 0 }]}
        confidence={0.8}
        onOpenSources={vi.fn()}
      />
    );
    expect(screen.getByTestId("cite-chip-1")).toBeInTheDocument();
    expect(container.textContent).not.toContain("(source:");
  });

  // T3-04-c: "Fundamentado en N fuentes" pill shown when sources.length > 0
  it("test_pill_shown_when_sources_present", () => {
    render(
      <MessageBubble
        answer="Answer text."
        sources={sources}
        confidence={0.8}
      />
    );
    // Pill must say "Fundamentado en 2 fuentes"
    expect(screen.getByTestId("fuentes-pill")).toBeInTheDocument();
    expect(screen.getByTestId("fuentes-pill")).toHaveTextContent(/Fundamentado en 2 fuentes/);
  });

  // T3-04-d: pill hidden when sources.length === 0
  it("test_pill_hidden_when_no_sources", () => {
    render(
      <MessageBubble
        answer="No sources here."
        sources={[]}
        confidence={0.7}
      />
    );
    expect(screen.queryByTestId("fuentes-pill")).not.toBeInTheDocument();
  });

  // T3-04-e: "Sin contexto de fuentes" still works (confidence=0, no sources)
  it("test_sin_contexto_still_shown_when_no_sources_and_confidence_zero", () => {
    render(
      <MessageBubble
        answer="No info available."
        sources={[]}
        confidence={0}
      />
    );
    expect(screen.getByText(/sin contexto de fuentes/i)).toBeInTheDocument();
    expect(screen.queryByTestId("fuentes-pill")).not.toBeInTheDocument();
  });

  // T3-04-f: source cards (SourceGroupList) still rendered below answer
  it("test_source_cards_still_rendered", () => {
    render(
      <MessageBubble
        answer="Answer."
        sources={sources}
        confidence={0.8}
      />
    );
    const groups = screen.getAllByTestId("source-group");
    expect(groups).toHaveLength(2);
  });

  // T3-04-g: pill appears ABOVE answer (before it in DOM order)
  it("test_pill_appears_before_answer_in_dom", () => {
    const { container } = render(
      <MessageBubble
        answer="Answer text."
        sources={sources}
        confidence={0.8}
      />
    );
    const pill = screen.getByTestId("fuentes-pill");
    // Use compareDocumentPosition: if pill precedes answerPara, result has DOCUMENT_POSITION_FOLLOWING bit (4)
    // We find the <p> that wraps the answer text
    const allNodes = Array.from(container.querySelectorAll("p, span"));
    const answerNode = allNodes.find((el) =>
      el.textContent?.includes("Answer text.")
    );
    if (!answerNode) throw new Error("Answer node not found");
    const position = pill.compareDocumentPosition(answerNode);
    // DOCUMENT_POSITION_FOLLOWING = 4 means answerNode comes AFTER pill
    expect(position & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
  });

  // T3-04-h: pill singular when exactly 1 source
  it("test_pill_singular_one_fuente", () => {
    render(
      <MessageBubble
        answer="Answer."
        sources={[{ source_url: "s3://b/one.pdf", chunk_index: 0 }]}
        confidence={0.8}
      />
    );
    const pill = screen.getByTestId("fuentes-pill");
    // "Fundamentado en 1 fuente" (singular) or "Fundamentado en 1 fuentes" — accept either
    expect(pill).toHaveTextContent(/Fundamentado en 1 fuente/);
  });

  // T3-04-i: RED → markdown + citations coexist (regression guard)
  // The answer contains bold (** **), a list (- ...), and a citation marker.
  // After implementation:
  //   (a) <strong> with "Objetivo General" must be in the DOM (markdown rendered)
  //   (b) <li> elements must be rendered (bullet list rendered)
  //   (c) cite-chip-1 must be in the DOM (citation chip rendered)
  //   (d) raw substring "[source:" must NOT be in DOM text
  //   (e) raw "**" must NOT be in DOM text
  it("test_markdown_and_citations_coexist", () => {
    const answer =
      "**Objetivo General**\n\nEl documento detalla las integraciones [source: BRD-DEV-006.pdf].\n\n- Punto uno\n- Punto dos";
    const sources: QuerySource[] = [
      { source_url: "https://bucket.s3/BRD-DEV-006.pdf", chunk_index: 0 },
    ];
    const { container } = render(
      <MessageBubble answer={answer} sources={sources} confidence={0.9} />
    );

    // (a) markdown: ** bold → <strong>
    const strongs = container.querySelectorAll("strong");
    const hasObjGeneral = Array.from(strongs).some((el) =>
      el.textContent?.includes("Objetivo General")
    );
    expect(hasObjGeneral).toBe(true);

    // (b) markdown: - list → <li> elements
    const listItems = container.querySelectorAll("li");
    expect(listItems.length).toBeGreaterThanOrEqual(2);

    // (c) citation chip rendered
    expect(screen.getByTestId("cite-chip-1")).toBeInTheDocument();

    // (d) raw "[source:" NOT in DOM
    expect(container.textContent).not.toMatch(/\[source:/i);

    // (e) raw "**" NOT in DOM
    expect(container.textContent).not.toContain("**");
  });
});

/**
 * paralelo-retrieval-y-conteo-fuentes — chat-query §el-pill-de-fuentes-cuenta-documentos.
 *
 * The fixtures above carry ONE fragment per document, so counting fragments or
 * documents gives the same N and they cannot tell the two apart. These do: several
 * fragments per `source_url`, which is what a real answer looks like.
 */
function fragmentsPerDocument(counts: Record<string, number>): QuerySource[] {
  return Object.entries(counts).flatMap(([url, n]) =>
    Array.from({ length: n }, (_, i) => ({ source_url: url, chunk_index: i }))
  );
}

describe("MessageBubble — the pill counts documents, not fragments", () => {
  it("test_pill_counts_documents_not_fragments", () => {
    const sources = fragmentsPerDocument({
      "s3://b/a.pdf": 3,
      "s3://b/b.pdf": 3,
      "s3://b/c.pdf": 3,
      "s3://b/d.pdf": 1,
    });
    expect(sources).toHaveLength(10);

    render(<MessageBubble answer="Answer." sources={sources} confidence={0.8} />);

    const pill = screen.getByTestId("fuentes-pill");
    expect(pill).toHaveTextContent("Fundamentado en 4 fuentes");
    expect(pill.textContent).not.toContain("10");
  });

  it("test_pill_singular_when_all_fragments_come_from_one_document", () => {
    const sources = fragmentsPerDocument({ "s3://b/only.pdf": 3 });

    render(<MessageBubble answer="Answer." sources={sources} confidence={0.8} />);

    // Exact text: the regex of test_pill_singular_one_fuente also matches "1 fuentes".
    expect(screen.getByTestId("fuentes-pill").textContent).toBe("Fundamentado en 1 fuente");
  });

  it("test_pill_count_matches_the_rendered_source_groups", () => {
    const sources = fragmentsPerDocument({
      "s3://b/a.pdf": 2,
      "s3://b/b.pdf": 1,
      "s3://b/c.pdf": 2,
      "s3://b/d.pdf": 2,
    });

    render(<MessageBubble answer="Answer." sources={sources} confidence={0.8} />);

    const match = screen
      .getByTestId("fuentes-pill")
      .textContent?.match(/^Fundamentado en (\d+) fuentes?$/);
    expect(match).not.toBeNull();
    expect(screen.getAllByTestId("source-group")).toHaveLength(Number(match![1]));
    expect(Number(match![1])).toBe(4);
  });
});
