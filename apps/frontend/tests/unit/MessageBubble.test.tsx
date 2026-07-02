/**
 * MessageBubble.test.tsx — Strict TDD (RED first)
 *
 * Spec: render-answer-y-sources-como-citaciones + frontera-arquitectonica-componentes-puros
 * Tasks: T1-11 (RED: grouping test), T1-22 (RED: sin-contexto label)
 * Tests:
 *   test_message_bubble_renders_answer_text
 *   test_message_bubble_renders_one_citation_per_source
 *   test_message_bubble_renders_without_store_providers
 *   test_message_bubble_deduplicates_sources_into_groups (T1-11)
 *   test_message_bubble_shows_sin_contexto_when_confidence_zero_no_sources (T1-22)
 *   test_message_bubble_no_sin_contexto_when_has_sources (T1-22)
 */

import { describe, it, expect } from "vitest";
import { render, screen } from "@testing-library/react";
import { MessageBubble } from "@/components/molecules/MessageBubble";

describe("MessageBubble", () => {
  it("test_message_bubble_renders_answer_text", () => {
    render(
      <MessageBubble answer="Un acorde es..." sources={[]} confidence={0.82} />
    );
    expect(screen.getByText("Un acorde es...")).toBeInTheDocument();
  });

  it("test_message_bubble_renders_one_citation_per_source", () => {
    render(
      <MessageBubble
        answer="resp"
        sources={[
          { source_url: "s3://b/a.pdf", chunk_index: 1 },
          { source_url: "s3://b/b.pdf", chunk_index: 3 },
        ]}
        confidence={0.7}
      />
    );
    // With SourceGroupList: 2 unique URLs → 2 source-group links
    const groups = screen.getAllByTestId("source-group");
    expect(groups).toHaveLength(2);
    expect(groups[0]).toHaveAttribute("href", "s3://b/a.pdf");
    expect(groups[0]).toHaveTextContent(/\[1\]/); // first-appearance index
    expect(groups[1]).toHaveAttribute("href", "s3://b/b.pdf");
    expect(groups[1]).toHaveTextContent(/\[2\]/); // second-appearance index
  });

  it("test_message_bubble_renders_without_store_providers", () => {
    // Must render without any store/QueryClient provider
    expect(() =>
      render(
        <MessageBubble answer="resp" sources={[]} confidence={0.5} />
      )
    ).not.toThrow();
    expect(screen.getByText("resp")).toBeInTheDocument();
  });

  it("test_message_bubble_renders_usage_badge_when_usage_present", () => {
    render(
      <MessageBubble
        answer="r"
        sources={[]}
        confidence={0.5}
        usage={{
          input_tokens: 2000,
          output_tokens: 500,
          total_tokens: 2500,
          cost_usd: 0.0135,
          model: "us.anthropic.claude-sonnet-4-6",
        }}
      />
    );
    const badge = screen.getByTestId("usage-badge");
    expect(badge).toBeInTheDocument();
    expect(badge).toHaveTextContent(/2500/);
    expect(badge).toHaveTextContent(/0\.0135/);
  });

  // T1-11: MessageBubble must group sources (dedup by URL) via SourceGroupList
  it("test_message_bubble_deduplicates_sources_into_groups", () => {
    render(
      <MessageBubble
        answer="resp"
        sources={[
          { source_url: "s3://b/a.pdf", chunk_index: 1 },
          { source_url: "s3://b/b.pdf", chunk_index: 3 },
          { source_url: "s3://b/a.pdf", chunk_index: 5 }, // duplicate URL
        ]}
        confidence={0.7}
      />
    );
    // 3 sources but only 2 unique URLs → exactly 2 group elements
    const groups = screen.getAllByTestId("source-group");
    expect(groups).toHaveLength(2);
    // Label shows 2 groups
    expect(screen.getByText(/Fuentes \(2\)/)).toBeInTheDocument();
  });

  // T1-22: "Sin contexto de fuentes" label when confidence===0 && sources===[]
  it("test_message_bubble_shows_sin_contexto_when_confidence_zero_no_sources", () => {
    render(
      <MessageBubble
        answer="No hay información suficiente."
        sources={[]}
        confidence={0}
      />
    );
    expect(
      screen.getByText(/sin contexto de fuentes/i)
    ).toBeInTheDocument();
  });

  // T1-22: "Sin contexto de fuentes" must NOT appear when sources are present
  it("test_message_bubble_no_sin_contexto_when_has_sources", () => {
    render(
      <MessageBubble
        answer="Tengo contexto."
        sources={[{ source_url: "s3://b/doc.pdf", chunk_index: 1 }]}
        confidence={0.8}
      />
    );
    expect(
      screen.queryByText(/sin contexto de fuentes/i)
    ).not.toBeInTheDocument();
  });

  // T1-22: "Sin contexto de fuentes" must NOT appear when confidence > 0 (even with no sources)
  it("test_message_bubble_no_sin_contexto_when_confidence_nonzero", () => {
    render(
      <MessageBubble
        answer="respuesta"
        sources={[]}
        confidence={0.5}
      />
    );
    expect(
      screen.queryByText(/sin contexto de fuentes/i)
    ).not.toBeInTheDocument();
  });
});
