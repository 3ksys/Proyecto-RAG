/**
 * MessageBubble-markdown.test.tsx — Strict TDD (RED first).
 *
 * Change: `chat-markdown-y-desborde`. Spec: chat-query
 * §render-answer-y-sources-como-citaciones (scenarios "la respuesta conserva la
 * jerarquía tipográfica del markdown" and "un token largo no ensancha la respuesta").
 *
 * THE DEFECT. The answer container declared `prose prose-sm`, but
 * `@tailwindcss/typography` is not installed, so `prose` was a no-op and Tailwind's
 * preflight stripped heading sizes and list bullets: "## Técnicas…" rendered as plain
 * text and "- **Consultar**: …" lost its bullet. The hierarchy is now declared
 * explicitly on each element of the react-markdown `components` map, so these tests
 * read the classes that produce it (jsdom computes no styles).
 */

import { describe, it, expect } from "vitest";
import { render, screen } from "@testing-library/react";
import { MessageBubble } from "@/components/molecules/MessageBubble";
import type { QuerySource } from "@/types/api";

const sources: QuerySource[] = [{ source_url: "s3://b/report.pdf", chunk_index: 0 }];

function renderAnswer(answer: string) {
  return render(<MessageBubble answer={answer} sources={sources} confidence={0.8} />);
}

describe("MessageBubble — markdown hierarchy (chat-markdown-y-desborde)", () => {
  it("test_headings_render_bold_at_body_size", () => {
    const { container } = renderAnswer("# Uno\n\n## Técnicas\n\n### Tres\n\n#### Cuatro");
    for (const tag of ["h1", "h2", "h3", "h4"]) {
      const heading = container.querySelector(tag) as HTMLElement;
      expect(heading, tag).not.toBeNull();
      expect(heading, tag).toHaveClass("text-body-lg", "font-bold");
    }
    expect(screen.getByRole("heading", { level: 2, name: "Técnicas" })).toHaveClass("mt-4");
    expect(screen.getByRole("heading", { level: 2 })).toHaveClass("first:mt-0");
  });

  it("test_unordered_list_has_disc_bullets", () => {
    const { container } = renderAnswer("- **Consultar**: revisar\n- Configurar");
    const ul = container.querySelector("ul") as HTMLElement;
    expect(ul).toHaveClass("list-disc", "pl-6");
    expect(container.querySelectorAll("li")).toHaveLength(2);
    expect(container.querySelector("li")).toHaveClass("mt-1");
  });

  it("test_ordered_list_has_decimal_numbers", () => {
    const { container } = renderAnswer("1. Primero\n2. Segundo");
    expect(container.querySelector("ol")).toHaveClass("list-decimal", "pl-6");
  });

  it("test_nested_list_keeps_its_own_indent", () => {
    const { container } = renderAnswer("- Padre\n  - Hijo");
    const nested = container.querySelector("li ul") as HTMLElement;
    expect(nested).not.toBeNull();
    expect(nested).toHaveClass("list-disc", "pl-6");
  });

  it("test_paragraph_spacing_and_inline_emphasis", () => {
    const { container } = renderAnswer("Texto **fuerte** y *suave*.\n\nSegundo párrafo.");
    const p = container.querySelector("p") as HTMLElement;
    expect(p).toHaveClass("mb-2", "last:mb-0");
    expect(container.querySelector("strong")).toHaveClass("font-bold");
    expect(container.querySelector("em")).toHaveClass("italic");
  });

  it("test_code_block_scrolls_in_place_and_inline_code_is_tinted", () => {
    const { container } = renderAnswer("Usa `npm ci`.\n\n```\nconst x = 1;\n```");
    const pre = container.querySelector("pre") as HTMLElement;
    expect(pre).toHaveClass("overflow-x-auto", "rounded-lg", "bg-muted", "p-3");
    const inline = container.querySelector("p code") as HTMLElement;
    expect(inline).toHaveClass("rounded", "bg-muted", "px-1");
  });

  it("test_table_is_wrapped_in_a_horizontal_scroller", () => {
    const { container } = renderAnswer("| A | B |\n| --- | --- |\n| 1 | 2 |");
    const table = container.querySelector("table") as HTMLElement;
    expect(table.parentElement).toHaveClass("overflow-x-auto");
    expect(container.querySelector("th")).toHaveClass("border", "border-border", "px-2");
    expect(container.querySelector("td")).toHaveClass("border", "border-border", "px-2");
  });

  it("test_blockquote_has_a_left_rule_and_muted_text", () => {
    const { container } = renderAnswer("> cita");
    expect(container.querySelector("blockquote")).toHaveClass(
      "border-l-2",
      "border-border",
      "pl-3",
      "text-muted-foreground"
    );
  });

  it("test_links_keep_href_get_link_styling_and_unsafe_protocols_stay_stripped", () => {
    const { container } = renderAnswer("[guía](https://example.com/g) y [mal](javascript:alert(1))");
    const links = Array.from(container.querySelectorAll("p a")) as HTMLAnchorElement[];
    expect(links[0]).toHaveAttribute("href", "https://example.com/g");
    expect(links[0]).toHaveClass("text-primary", "underline");
    // react-markdown's default urlTransform empties a javascript: URL; this change
    // must not widen what is allowed.
    expect(links[1].getAttribute("href") ?? "").not.toMatch(/javascript:/i);
  });

  it("test_citations_stay_inline_inside_a_list_item_and_a_heading", () => {
    const { container } = renderAnswer(
      "## Resumen [source: report.pdf]\n\n- Paso uno [source: report.pdf]"
    );
    const h2 = container.querySelector("h2") as HTMLElement;
    const li = container.querySelector("li") as HTMLElement;
    expect(h2.querySelector('[data-testid="cite-chip-1"]')).not.toBeNull();
    expect(li.querySelector('[data-testid="cite-chip-1"]')).not.toBeNull();
    expect(container.textContent).not.toMatch(/\[source:/);
  });

  it("test_answer_column_shrinks_and_wraps_long_tokens_without_dead_prose", () => {
    const { container } = renderAnswer("Tekiio_-_NetSuite_AI_Connector_Service_Companion.pdf");
    const p = container.querySelector("p") as HTMLElement;
    const answer = p.parentElement as HTMLElement;
    expect(answer).toHaveClass("min-w-0", "break-words", "text-body-lg", "text-foreground");
    expect(Array.from(answer.classList).filter((c) => c.startsWith("prose"))).toEqual([]);
    // The bubble root is a flex column child of the transcript: it must shrink too.
    expect(answer.parentElement).toHaveClass("min-w-0");
  });
});
