/**
 * ConversationListItem.test.tsx — Strict TDD (RED first).
 *
 * figma-conversation-chrome, slice a, unit 6: sidebar conversation row molecule.
 * Truncation to one line, selected state (reusing AppNav's already-pinned active
 * pair), and the declared-deviation verbatim fallback title.
 *
 * Spec: sidebar-consultas-shell,
 *       conversation-title-fallback-renders-verbatim-english-declared-deviation
 */

import { describe, it, expect } from "vitest";
import { render as rtlRender, screen, within } from "@testing-library/react";
import type { ReactElement } from "react";
import { ConversationListItem } from "@/components/molecules/ConversationListItem";
import { AreaFolderScopeSelector } from "@/components/molecules/AreaFolderScopeSelector";
import { GENERAL_SELECTION } from "@/lib/chat/querySelection";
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
        scopeEntries={[]}
        accessState="ok"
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
        scopeEntries={[]}
        accessState="ok"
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
        scopeEntries={[]}
        accessState="ok"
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
        scopeEntries={[]}
        accessState="ok"
      />
    );

    expect(
      screen.getByRole("link", { name: "Untitled conversation" })
    ).toBeInTheDocument();
  });

  // -------------------------------------------------------------------------
  // B2 — chat-query §sidebar-area-label-se-lee-de-la-fila-y-general-no-se-resuelve
  // -------------------------------------------------------------------------

  // consulta-multi-area-coleccion: fixture modified — the row carries ONE whole-area entry.
  it("test_conversation_list_item_renders_the_area_name_from_the_row", () => {
    render(
      <ConversationListItem
        id="c-area"
        title="Consulta de area"
        isSelected={false}
        scopeKind="selection"
        scopeEntries={[{ area_id: "a-1", area_name: "Service Delivery Management", sensitivities: null }]}
        accessState="ok"
      />
    );

    expect(screen.getByText("Service Delivery Management")).toBeInTheDocument();
  });

  // Scenario: una fila de carpetas explícitas muestra área y carpetas
  it("test_conversation_list_item_labels_explicit_folders_with_area_and_folder_names", () => {
    const { container } = render(
      <ConversationListItem
        id="c-folders"
        title="Consulta con carpetas"
        isSelected={false}
        scopeKind="selection"
        scopeEntries={[
          { area_id: "a-9", area_name: "Customer Success", sensitivities: ["confidencial", "restringido"] },
        ]}
        accessState="ok"
      />
    );

    expect(container.querySelector("p")?.textContent).toBe("Customer Success · Restringido, Confidencial");
  });

  // Scenario: una fila de varias entradas muestra la primera más el contador
  it("test_conversation_list_item_labels_several_entries_as_first_plus_count", () => {
    const { container } = render(
      <ConversationListItem
        id="c-many"
        title="Consulta cruzada"
        isSelected={false}
        scopeKind="selection"
        scopeEntries={[
          { area_id: "a-1", area_name: "Tecnología", sensitivities: null },
          { area_id: "a-2", area_name: "Marketing", sensitivities: ["confidencial"] },
          { area_id: "a-3", area_name: "Ventas", sensitivities: null },
        ]}
        accessState="ok"
      />
    );

    const meta = container.querySelector("p");
    expect(meta?.textContent).toBe("Tecnología + 2");
    // The full detail — one entry label per line — is the row's tooltip.
    expect(meta?.getAttribute("title")).toBe("Tecnología\nMarketing · Confidencial\nVentas");
  });

  // ---------------------------------------------------------------------------
  // Q3 — chat-query §una-conversacion-bloqueada-se-lista-con-su-titulo-y-la-marca-de-no-disponible
  // ---------------------------------------------------------------------------

  it("test_conversation_list_item_marks_a_blocked_conversation_after_its_original_title", () => {
    render(
      <ConversationListItem
        id="c-blocked"
        title="Contrato Arcor 2025"
        isSelected={false}
        scopeKind="selection"
        scopeEntries={[{ area_id: "a-1", area_name: "Legales", sensitivities: ["confidencial"] }]}
        accessState="blocked"
      />
    );

    expect(screen.getByRole("link")).toHaveTextContent(/^Contrato Arcor 2025 \(Conversación no disponible\)$/);
    // The scope label does not change for a blocked row.
    expect(screen.getByText("Legales · Confidencial")).toBeInTheDocument();
  });

  it("test_conversation_list_item_does_not_mark_partial_or_ok_conversations", () => {
    render(
      <>
        <ConversationListItem
          id="c-partial"
          title="Contrato Arcor 2025"
          isSelected={false}
          scopeKind="general"
          scopeEntries={[]}
          accessState="partial"
        />
        <ConversationListItem
          id="c-ok"
          title="Contrato Arcor 2025"
          isSelected={false}
          scopeKind="general"
          scopeEntries={[]}
          accessState="ok"
        />
      </>
    );

    // Positive half: both rows render their title, so the absence below is not vacuous.
    expect(screen.getAllByRole("link", { name: "Contrato Arcor 2025" })).toHaveLength(2);
    expect(screen.queryByText(/Conversación no disponible/)).not.toBeInTheDocument();
  });

  it("test_conversation_list_item_marks_a_blocked_shared_conversation", () => {
    // A copy received by sharing is a row OWNED by the recipient: the same row shape,
    // the same marker — nothing distinguishes it here, which is the point.
    render(
      <ConversationListItem
        id="c-shared-copy"
        title="Compartida: forecast Q3"
        isSelected
        scopeKind="general"
        scopeEntries={[]}
        accessState="blocked"
      />
    );

    expect(screen.getByRole("link")).toHaveTextContent(
      "Compartida: forecast Q3 (Conversación no disponible)"
    );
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
        scopeEntries={[]}
        accessState="ok"
      />
    );

    expect(screen.getByText("Todas")).toBeInTheDocument();
    expect(screen.queryByText("General")).not.toBeInTheDocument();
    // No area name and no empty label: the meta line is exactly the mode's label.
    expect(container.querySelector("p")?.textContent).toBe("Todas");
  });

  // Scenario: el historial y el selector rotulan igual el mismo alcance. Rendered in
  // BOTH locales: if the row and the selector each carried their own literal, the es
  // half would pass and the en half would not — sharing ONE label function and one
  // catalogue is the property, not merely spelling "Todas" twice. Replaces
  // test_history_row_and_area_selector_share_the_todas_label.
  it.each(["es", "en"] as const)(
    "test_history_row_and_area_selector_share_the_same_label (%s)",
    (locale) => {
      render(
        <>
          <ConversationListItem
            id="c-1"
            title="Consulta general"
            isSelected
            scopeKind="general"
            scopeEntries={[]}
            accessState="ok"
          />
          <ConversationListItem
            id="c-2"
            title="Consulta cruzada"
            isSelected={false}
            scopeKind="selection"
            scopeEntries={[
              { area_id: "a-1", area_name: "Tecnología", sensitivities: null },
              { area_id: "a-2", area_name: "Marketing", sensitivities: ["confidencial"] },
            ]}
            accessState="ok"
          />
          <div data-testid="general-selector">
            <AreaFolderScopeSelector areas={[]} value={GENERAL_SELECTION} readOnly />
          </div>
          <div data-testid="selection-selector">
            <AreaFolderScopeSelector
              areas={[
                { areaId: "a-1", areaName: "Tecnología", sensitivities: [] },
                { areaId: "a-2", areaName: "Marketing", sensitivities: [] },
              ]}
              value={{
                kind: "selection",
                entries: [
                  { areaId: "a-1", sensitivities: "all" },
                  { areaId: "a-2", sensitivities: ["confidencial"] },
                ],
              }}
              readOnly
            />
          </div>
        </>,
        locale
      );
      const rowLabel = (title: string) =>
        screen.getByRole("link", { name: title }).parentElement?.querySelector("p")?.textContent;
      const selectorValue = (testId: string) =>
        within(screen.getByTestId(testId)).getByRole("button").textContent;

      const general = locale === "es" ? "Todas" : "All";
      expect(rowLabel("Consulta general")).toBe(general);
      expect(selectorValue("general-selector")).toContain(general);
      expect(rowLabel("Consulta cruzada")).toBe("Tecnología + 1");
      expect(selectorValue("selection-selector")).toContain("Tecnología + 1");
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
        scopeKind="selection"
        scopeEntries={[{ area_id: "a-1", area_name: "Tecnología", sensitivities: null }]}
        accessState="ok"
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
