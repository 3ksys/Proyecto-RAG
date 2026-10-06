/**
 * MessageBubble.test.tsx — Strict TDD (RED first)
 *
 * Spec: render-answer-y-sources-como-citaciones + frontera-arquitectonica-componentes-puros
 * Tasks: T1-11 (RED: grouping test), T1-22 (RED: sin-contexto label), Fase 7 (WU-7b) 7.1/7.3
 * Tests:
 *   test_message_bubble_renders_answer_text
 *   test_message_bubble_renders_one_citation_per_source
 *   test_message_bubble_renders_without_store_providers
 *   test_message_bubble_deduplicates_sources_into_groups (T1-11)
 *   test_message_bubble_shows_sin_contexto_when_confidence_zero_no_sources (T1-22)
 *   test_message_bubble_no_sin_contexto_when_has_sources (T1-22)
 *   test_pill_is_a_plain_span_when_onOpenSources_omitted (Fase 7 — "sin props = DOM de hoy")
 *   test_pill_becomes_a_button_and_calls_onOpenSources_when_provided (Fase 7)
 *   test_actions_prop_replaces_the_confidence_and_usage_badge_row (Fase 7)
 *   test_without_actions_the_confidence_and_usage_badge_row_still_renders (Fase 7)
 */

import { describe, it, expect, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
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
    // With SourceGroupList: 2 unique URLs → 2 source-group cards
    const groups = screen.getAllByTestId("source-group");
    expect(groups).toHaveLength(2);
    // fragmentos-en-panel-de-fuentes: source_url is a file name, not a navigable URL —
    // no card is a link, and nothing inside it carries href/target (was `href=source_url`).
    for (const group of groups) {
      expect(group.tagName).not.toBe("A");
      expect(group).not.toHaveAttribute("href");
      expect(group).not.toHaveAttribute("target");
      expect(group.querySelector("a, [href], [target]")).toBeNull();
    }
    // numbered badge: "1" for first-appearance, "2" for second
    const badges = screen.getAllByTestId("source-number");
    expect(badges[0]).toHaveTextContent("1");
    expect(badges[1]).toHaveTextContent("2");
    // Req: render-answer-y-sources-como-citaciones — a card's visible text is the
    // numbered index + fragment count, never the literal "Fuente #N".
    expect(screen.queryByText(/Fuente #1/)).not.toBeInTheDocument();
    expect(screen.queryByText(/Fuente #2/)).not.toBeInTheDocument();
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

  // ---------------------------------------------------------------------------
  // Fase 7 (WU-7b) — additive props onOpenSources?/actions? (design.md Decisión 3)
  // "Sin props = DOM de hoy": every test above (none pass these props) must keep
  // passing unmodified — that is the additive contract itself, not a new test.
  // ---------------------------------------------------------------------------

  it("test_pill_is_a_plain_span_when_onOpenSources_omitted", () => {
    render(
      <MessageBubble
        answer="resp"
        sources={[{ source_url: "s3://b/a.pdf", chunk_index: 0 }]}
        confidence={0.5}
      />
    );
    const pill = screen.getByTestId("fuentes-pill");
    expect(pill.tagName).toBe("SPAN");
    expect(screen.queryByRole("button", { name: /fundamentado/i })).not.toBeInTheDocument();
  });

  it("test_pill_becomes_a_button_and_calls_onOpenSources_when_provided", async () => {
    const user = userEvent.setup();
    const onOpenSources = vi.fn();
    render(
      <MessageBubble
        answer="resp"
        sources={[
          { source_url: "s3://b/a.pdf", chunk_index: 0 },
          { source_url: "s3://b/b.pdf", chunk_index: 1 },
        ]}
        confidence={0.5}
        onOpenSources={onOpenSources}
      />
    );
    const pill = screen.getByTestId("fuentes-pill");
    expect(pill.tagName).toBe("BUTTON");
    expect(pill).toHaveTextContent(/Fundamentado en 2 fuentes/);

    await user.click(pill);
    expect(onOpenSources).toHaveBeenCalledTimes(1);
    // The pill opens the panel with NO group: passing the click event as one would be a latent bug.
    expect(onOpenSources).toHaveBeenCalledWith();
  });

  // The inline numbered-card list is the DRAWER's content. Figma's "Respondido"
  // state (`1873:18676`) shows ONLY the collapsed "Fundamentado en N fuentes >"
  // affordance in the bubble — the cards live behind the drawer. Wiring
  // `onOpenSources` is precisely the signal that a drawer exists to hold them, so
  // it is what suppresses the inline list; without the prop the cards still render
  // (asserted above), preserving "sin props = DOM de hoy" (design.md Decisión 3).
  it("test_inline_source_cards_are_suppressed_when_onOpenSources_is_wired", () => {
    render(
      <MessageBubble
        answer="resp"
        sources={[
          { source_url: "s3://b/a.pdf", chunk_index: 0 },
          { source_url: "s3://b/b.pdf", chunk_index: 1 },
        ]}
        confidence={0.5}
        onOpenSources={vi.fn()}
      />
    );
    expect(screen.getByTestId("fuentes-pill")).toBeInTheDocument();
    expect(screen.queryAllByTestId("source-group")).toHaveLength(0);
    expect(screen.queryByText(/^Fuentes \(\d+\)$/)).not.toBeInTheDocument();
  });

  it("test_actions_prop_replaces_the_confidence_and_usage_badge_row", () => {
    render(
      <MessageBubble
        answer="resp"
        sources={[]}
        confidence={0.8}
        usage={null}
        actions={<div data-testid="custom-actions">acciones de feedback</div>}
      />
    );
    expect(screen.getByTestId("custom-actions")).toBeInTheDocument();
    expect(screen.queryByTestId("confidence-badge")).not.toBeInTheDocument();
    expect(screen.queryByTestId("usage-badge")).not.toBeInTheDocument();
  });

  it("test_without_actions_the_confidence_and_usage_badge_row_still_renders", () => {
    render(<MessageBubble answer="resp" sources={[]} confidence={0.8} />);
    expect(screen.getByTestId("confidence-badge")).toBeInTheDocument();
  });

  // ---------------------------------------------------------------------------
  // rebrand-tekiio-ui — chat-query §render-answer-y-sources-como-citaciones and
  // §chat-contrato-visual-del-rebrand.
  // ---------------------------------------------------------------------------

  // Scenario: la cita inline es un badge Secondary que no es enlace, sin superíndice
  // (fragmentos-en-panel-de-fuentes: was an `<a href={source_url} target="_blank">`).
  it("test_citation_chip_is_a_secondary_badge_and_answer_has_no_card", async () => {
    const user = userEvent.setup();
    const onOpenSources = vi.fn();
    const { container } = render(
      <MessageBubble
        answer="Un acorde [source: a.pdf] es un conjunto de notas."
        sources={[{ source_url: "s3://b/a.pdf", chunk_index: 0 }]}
        confidence={0.8}
        onOpenSources={onOpenSources}
      />
    );
    const chip = screen.getByTestId("cite-chip-1");
    expect(chip.tagName).toBe("BUTTON");
    expect(chip).toHaveAttribute("type", "button");
    expect(chip).not.toHaveAttribute("href");
    expect(chip).not.toHaveAttribute("target");
    expect(chip).toHaveAccessibleName("Ver fragmento 1 en Fuentes");
    // Activating it opens the panel ON ITS GROUP (n), not the bare pill call.
    await user.click(chip);
    expect(onOpenSources).toHaveBeenCalledTimes(1);
    expect(onOpenSources).toHaveBeenCalledWith(1);
    expect(chip).toHaveClass(
      "bg-accent",
      "text-accent-foreground",
      "text-label-sm",
      "min-w-4",
      "rounded-full"
    );
    // No superscript anywhere: neither wrapping the chip nor inside it.
    expect(chip.closest("sup")).toBeNull();
    expect(chip.querySelector("sup")).toBeNull();

    // The answer surface has no card: no fill, no border, no shadow on the root.
    const root = container.firstElementChild as HTMLElement;
    expect(root.className).not.toMatch(/\bbg-card\b|\bbg-secondary\b|\bshadow-|\bborder\b/);
    // ...and the markdown body reads in body-lg directly on the page.
    expect(chip.closest(".text-body-lg")).not.toBeNull();
  });

  // Scenario: la affordance de fuentes usa el color Secondary
  it("test_fundamentado_affordance_uses_secondary_color", async () => {
    const user = userEvent.setup();
    const onOpenSources = vi.fn();
    render(
      <MessageBubble
        answer="resp"
        sources={[
          { source_url: "s3://b/a.pdf", chunk_index: 0 },
          { source_url: "s3://b/b.pdf", chunk_index: 1 },
          { source_url: "s3://b/c.pdf", chunk_index: 2 },
        ]}
        confidence={0.5}
        onOpenSources={onOpenSources}
      />
    );
    const pill = screen.getByRole("button", { name: /Fundamentado en 3 fuentes/ });
    expect(pill).toHaveClass("text-accent", "text-label-lg");
    // The retired look was a Success-tinted pill.
    expect(pill.className).not.toMatch(/\bbg-success|\btext-success\b/);
    // Leading manage_search icon (20) and a trailing chevron (16), both decorative.
    const icons = pill.querySelectorAll("svg");
    expect(icons).toHaveLength(2);
    expect(icons[0]).toHaveClass("h-5", "w-5");
    expect(icons[1]).toHaveClass("h-4", "w-4");
    // Behaviour unchanged: it still opens the drawer.
    await user.click(pill);
    expect(onOpenSources).toHaveBeenCalledTimes(1);
    // The pill opens the panel with NO group: passing the click event as one would be a latent bug.
    expect(onOpenSources).toHaveBeenCalledWith();
  });
});

// fragmentos-en-panel-de-fuentes — chat-query §render-answer-y-sources-como-citaciones
describe("MessageBubble — inert citation chip without a sources panel", () => {
  it("test_citation_chip_is_inert_without_a_sources_panel", () => {
    render(
      <MessageBubble
        answer="Un acorde [source: a.pdf] es un conjunto de notas."
        sources={[{ source_url: "s3://b/a.pdf", chunk_index: 0 }]}
        confidence={0.8}
      />
    );
    const chip = screen.getByTestId("cite-chip-1");

    expect(chip).toHaveTextContent("1");
    expect(chip.tagName).not.toBe("A");
    expect(chip.tagName).not.toBe("BUTTON");
    expect(chip).not.toHaveAttribute("href");
    expect(chip).not.toHaveAttribute("role");
    expect(chip).not.toHaveAttribute("tabindex");
    expect(chip.tabIndex).toBeLessThan(0);
    expect(screen.queryByRole("button", { name: /Ver fragmento/ })).not.toBeInTheDocument();
  });
});
