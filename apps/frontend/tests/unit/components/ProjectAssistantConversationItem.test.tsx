/**
 * ProjectAssistantConversationItem.test.tsx — Strict TDD (RED first).
 *
 * B.6 (figma-migration-ledger.json, batch B "Asistente de Proyecto"): the
 * `tipo=Asistente de Proyecto` sidebar variant (`1868:17219`) shows a per-row
 * project subtitle the `tipo=Agente de Soporte` sidebar does not have (confirmed by
 * screenshot: rows read "Localizaciones habilitadas… / Ripio",
 * "Consultor asignado al… / Tienda Nube"). This pure molecule is the row —
 * mirrors `ConversationListItem.tsx`'s exact shape (link, truncation, selected-state
 * pair reusing `AppNav`'s existing `bg-accent/20 text-foreground` token pair) plus
 * one added subtitle line.
 */

import { describe, it, expect } from "vitest";
import { render, screen } from "@testing-library/react";
import { ProjectAssistantConversationItem } from "@/components/molecules/ProjectAssistantConversationItem";

describe("ProjectAssistantConversationItem", () => {
  it("test_renders_title_and_project_subtitle", () => {
    render(
      <ProjectAssistantConversationItem
        id="c-1"
        title="Localizaciones habilitadas en un depósito"
        subtitle="Ripio"
        isSelected={false}
      />
    );

    expect(
      screen.getByText("Localizaciones habilitadas en un depósito")
    ).toBeInTheDocument();
    expect(screen.getByText("Ripio")).toBeInTheDocument();
  });

  it("test_renders_a_different_title_and_subtitle_for_a_different_project (triangulation)", () => {
    render(
      <ProjectAssistantConversationItem
        id="c-2"
        title="Consultor asignado al proyecto"
        subtitle="Tienda Nube"
        isSelected={false}
      />
    );

    expect(screen.getByText("Consultor asignado al proyecto")).toBeInTheDocument();
    expect(screen.getByText("Tienda Nube")).toBeInTheDocument();
    // Proves the subtitle is NOT a hardcoded "Ripio" — real prop-driven rendering.
    expect(screen.queryByText("Ripio")).not.toBeInTheDocument();
  });

  it("test_selected_row_carries_aria_current_page_and_unselected_does_not", () => {
    const { rerender } = render(
      <ProjectAssistantConversationItem
        id="c-1"
        title="Título"
        subtitle="Ripio"
        isSelected={true}
      />
    );
    expect(screen.getByRole("link")).toHaveAttribute("aria-current", "page");

    rerender(
      <ProjectAssistantConversationItem
        id="c-1"
        title="Título"
        subtitle="Ripio"
        isSelected={false}
      />
    );
    expect(screen.getByRole("link")).not.toHaveAttribute("aria-current");
  });

  it("test_links_to_the_project_assistant_conversation_route", () => {
    render(
      <ProjectAssistantConversationItem
        id="c-42"
        title="Título"
        subtitle="Ripio"
        isSelected={false}
      />
    );
    expect(screen.getByRole("link")).toHaveAttribute(
      "href",
      "/project-assistant/c-42"
    );
  });
});
