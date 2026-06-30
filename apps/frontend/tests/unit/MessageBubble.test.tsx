/**
 * MessageBubble.test.tsx — Strict TDD (RED first)
 *
 * Spec: render-answer-y-sources-como-citaciones + frontera-arquitectonica-componentes-puros
 * Tests:
 *   test_message_bubble_renders_answer_text
 *   test_message_bubble_renders_one_citation_per_source
 *   test_message_bubble_renders_without_store_providers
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
    const links = screen.getAllByRole("link");
    expect(links).toHaveLength(2);
    expect(links[0]).toHaveAttribute("href", "s3://b/a.pdf");
    expect(links[0]).toHaveTextContent(/1/);
    expect(links[1]).toHaveAttribute("href", "s3://b/b.pdf");
    expect(links[1]).toHaveTextContent(/3/);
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
});
