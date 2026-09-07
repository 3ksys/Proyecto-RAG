/**
 * ConversationListItem.test.tsx — Strict TDD (RED first).
 *
 * figma-conversation-chrome, slice a, unit 6: sidebar conversation row molecule.
 * Truncation to one line, selected state (reusing AppNav's already-pinned active
 * pair), and the declared-deviation verbatim fallback title.
 *
 * Spec: sidebar-agente-de-soporte-variant-renders-conversation-list,
 *       conversation-title-fallback-renders-verbatim-english-declared-deviation
 */

import { describe, it, expect } from "vitest";
import { render, screen } from "@testing-library/react";
import { ConversationListItem } from "@/components/molecules/ConversationListItem";

describe("ConversationListItem", () => {
  it("test_conversation_list_item_truncates_title_to_one_line", () => {
    render(
      <ConversationListItem
        id="c-1"
        title="Una consulta con un titulo mucho mas largo de lo que el panel puede mostrar en una sola linea sin recortar"
        isSelected={false}
        scopeKind="general"
        areaName={null}
      />
    );

    const link = screen.getByRole("link", { name: /Una consulta/i });
    expect(link.className).toMatch(/truncate/);
    // A two-line clamp is a DIFFERENT presentation (line-clamp-N); one-line truncation
    // must never regress to that.
    expect(link.className).not.toMatch(/line-clamp/);
  });

  it("test_conversation_list_item_selected_state_matches_active_conversation_id", () => {
    render(
      <ConversationListItem
        id="c-1"
        title="Conversacion activa"
        isSelected
        scopeKind="general"
        areaName={null}
      />
    );

    const selectedLink = screen.getByRole("link", { name: "Conversacion activa" });
    expect(selectedLink.className).toMatch(/bg-accent\/20/);
    expect(selectedLink.className).toMatch(/text-foreground/);
    expect(selectedLink).toHaveAttribute("aria-current", "page");
  });

  it("does not mark a non-selected row as the active one", () => {
    render(
      <ConversationListItem
        id="c-2"
        title="Otra conversacion"
        isSelected={false}
        scopeKind="general"
        areaName={null}
      />
    );

    const link = screen.getByRole("link", { name: "Otra conversacion" });
    expect(link.className).not.toMatch(/bg-accent\/20/);
    expect(link).not.toHaveAttribute("aria-current");
  });

  it("test_conversation_list_item_renders_fallback_title_verbatim_in_english", () => {
    render(
      <ConversationListItem
        id="c-3"
        title="Untitled conversation"
        isSelected={false}
        scopeKind="general"
        areaName={null}
      />
    );

    expect(
      screen.getByRole("link", { name: "Untitled conversation" })
    ).toBeInTheDocument();
  });

  // -------------------------------------------------------------------------
  // B2 — chat-query §sidebar-area-label-se-lee-de-la-fila-y-general-no-se-resuelve
  // -------------------------------------------------------------------------

  it("test_conversation_list_item_renders_the_area_name_from_the_row", () => {
    render(
      <ConversationListItem
        id="c-area"
        title="Consulta de area"
        isSelected={false}
        scopeKind="area"
        areaName="Service Delivery Management"
      />
    );

    expect(screen.getByText("Service Delivery Management")).toBeInTheDocument();
  });

  it("test_conversation_list_item_labels_general_scope_as_general_not_todas", () => {
    render(
      <ConversationListItem
        id="c-general"
        title="Consulta general"
        isSelected={false}
        scopeKind="general"
        areaName={null}
      />
    );

    expect(screen.getByText("General")).toBeInTheDocument();
    expect(screen.queryByText("Todas")).not.toBeInTheDocument();
  });
});
