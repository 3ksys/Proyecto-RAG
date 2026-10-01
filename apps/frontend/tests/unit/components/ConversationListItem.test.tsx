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
import { render as rtlRender, screen } from "@testing-library/react";
import type { ReactElement } from "react";
import { ConversationListItem } from "@/components/molecules/ConversationListItem";
import { AreaScopeSelector } from "@/components/molecules/AreaScopeSelector";
import { GENERAL_SCOPE } from "@/lib/chat/scopeSelection";
import { IntlProvider } from "@/tests/unit/helpers/intl";

// rebrand-tekiio-ui B8: the General label comes from messages/{es,en}.json.
function render(ui: ReactElement, locale: "es" | "en" = "es") {
  return rtlRender(ui, {
    wrapper: ({ children }) => <IntlProvider locale={locale}>{children}</IntlProvider>,
  });
}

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

  // Scenario: una fila General muestra `Todas`, nunca `General` — replaces
  // test_conversation_list_item_labels_general_scope_as_general_not_todas (assertion
  // inverted by the user's decision of 2026-10-01: the chat UI follows Figma's `Todas`).
  it("test_conversation_list_item_labels_general_scope_as_todas", () => {
    const { container } = render(
      <ConversationListItem
        id="c-general"
        title="Consulta general"
        isSelected={false}
        scopeKind="general"
        areaName={null}
      />
    );

    expect(screen.getByText("Todas")).toBeInTheDocument();
    expect(screen.queryByText("General")).not.toBeInTheDocument();
    // No area name and no empty label: the meta line is exactly the mode's label.
    expect(container.querySelector("p")?.textContent).toBe("Todas");
  });

  // Scenario: el historial y el selector rotulan igual el scope General. Rendered in
  // BOTH locales: if the row and the selector each carried their own literal, the es
  // half would pass and the en half would not — sharing one catalogue key is the
  // property, not merely spelling "Todas" twice.
  it.each(["es", "en"] as const)(
    "test_history_row_and_area_selector_share_the_todas_label (%s)",
    (locale) => {
      render(
        <>
          <ConversationListItem
            id="c-1"
            title="Consulta general"
            isSelected
            scopeKind="general"
            areaName={null}
          />
          <AreaScopeSelector areas={[]} value={GENERAL_SCOPE} onSelect={() => {}} />
        </>,
        locale
      );
      const expected = locale === "es" ? "Todas" : "All";
      const rowLabel = screen.getByRole("link", { name: "Consulta general" }).parentElement
        ?.querySelector("p")?.textContent;
      expect(rowLabel).toBe(expected);
      expect(screen.getByRole("button", { name: /Área de consulta|Query area/ })).toHaveTextContent(
        expected
      );
    }
  );

  // rebrand-tekiio-ui B1, frontend-app-shell §shell-contrato-visual-del-rebrand:
  // title 14 Medium On Surface Variant, meta 12 Regular Outline. Whole class
  // tokens, so `hover:text-foreground` cannot satisfy the assertion.
  it("test_conversation_list_item_title_and_meta_use_rebrand_typography", () => {
    render(
      <ConversationListItem
        id="c-area"
        title="Consulta de area"
        isSelected={false}
        scopeKind="area"
        areaName="Tecnología"
      />
    );

    const link = screen.getByRole("link", { name: "Consulta de area" });
    const title = (link.getAttribute("class") ?? "").split(/\s+/);
    expect(title).toContain("text-label-lg");
    expect(title).toContain("text-muted-foreground");
    const meta = (screen.getByText("Tecnología").getAttribute("class") ?? "").split(/\s+/);
    expect(meta).toContain("text-body-sm");
    expect(meta).toContain("text-input");
  });
});
