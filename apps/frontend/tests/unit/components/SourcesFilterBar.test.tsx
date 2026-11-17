/**
 * SourcesFilterBar.test.tsx — Strict TDD (RED first).
 *
 * Figma migration ledger C.1 ("Gestion de fuentes - page"). Pure molecule:
 * search-by-name box + "Proyecto" dropdown (reuses the existing, pure,
 * already-tested `CollectionSelector` — switches the ACTIVE project, since
 * `GET /collections/{collection_id}/sources` is per-collection by path and there is
 * no cross-project list to filter) + "Estado" dropdown (client-side status
 * filter, backend-verified to return one of 5 real values) + "Nueva fuente"
 * button.
 *
 * CORRECTION to the original briefing (verified against the design context
 * dump directly, not re-guessed): there is NO standalone "Todos" filter
 * chip. The design has exactly 2 dropdown fields ("Proyecto"/"Estado"),
 * each showing "Todos" as ITS OWN current/default value — plus a THIRD
 * control the briefing did not mention at all: a "Buscar por nombre" search
 * box (node 939:22428, leading search icon, placeholder text — not a
 * floating label). All three sit left of "Nueva fuente" in one flex row
 * (node 1882:20425, `justify-between`).
 *
 * CHANGED by `sources-table-column-normalization-and-sorting`, two moves:
 *
 *   1. The "Estado" dropdown MOVED OUT of this toolbar into the table's
 *      "Estado" column. Two controls filtering one field is two sources of
 *      truth for one piece of state. The describe block that covered it here
 *      is retired and replaced by an assertion that it is GONE — deleting a
 *      test without replacing what it protected is how a control comes back.
 *   2. The search box became GLOBAL (name + format/type/status labels)
 *      instead of name-only, which would have made it an exact duplicate of
 *      the new "Documento" column filter. Its label and placeholder say so.
 *
 * Spec requirement: un-solo-control-por-campo-filtrado
 */

import { useState } from "react";
import { describe, it, expect, vi } from "vitest";
import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { SourcesFilterBar } from "@/components/molecules/SourcesFilterBar";
import type { SourcesCollectionSelection } from "@/lib/sourcesSelection";

const GLOBAL_SEARCH_PLACEHOLDER = "Buscar en todas las columnas";

function renderBar(overrides: Partial<Parameters<typeof SourcesFilterBar>[0]> = {}) {
  const props = {
    searchValue: "",
    onSearchChange: vi.fn(),
    collectionIds: ["proj-1", "proj-2"],
    selection: ["proj-1"] as SourcesCollectionSelection,
    collectionNames: { "proj-1": "Tienda Nube", "proj-2": "Otro Proyecto" },
    onSelectionChange: vi.fn(),
    onNewSourceClick: vi.fn(),
    // Explicit default — this is the permission gate under test in its own
    // describe block below; every OTHER describe block is testing something
    // unrelated and wants the button present.
    canCreateSource: true,
    onRefresh: vi.fn(),
    isRefreshing: false,
    ...overrides,
  };
  return { ...render(<SourcesFilterBar {...props} />), props };
}

describe("SourcesFilterBar — global search box", () => {
  it("test_filter_bar_renders_a_global_search_input_whose_copy_says_it_searches_every_column", () => {
    renderBar();
    expect(screen.getByPlaceholderText(GLOBAL_SEARCH_PLACEHOLDER)).toBeInTheDocument();
    expect(screen.getByLabelText(GLOBAL_SEARCH_PLACEHOLDER)).toBeInTheDocument();
    // The old name-only copy is gone: it would now describe behaviour the
    // control no longer has.
    expect(screen.queryByPlaceholderText("Buscar por nombre")).not.toBeInTheDocument();
  });

  it("test_filter_bar_search_input_calls_onSearchChange_with_the_typed_value", async () => {
    // A stateful wrapper is required: with a STATIC `searchValue=""` prop, this
    // controlled input reverts to "" after every keystroke, so onChange would only
    // ever observe one character at a time (the classic controlled-input testing
    // pitfall) — this wrapper feeds each callback back in, exactly like the real
    // page (which holds `searchTerm` in state) would.
    function ControlledWrapper() {
      const [value, setValue] = useState("");
      return (
        <SourcesFilterBar
          searchValue={value}
          onSearchChange={setValue}
          collectionIds={["proj-1"]}
          selection="all"
          onSelectionChange={vi.fn()}
          onNewSourceClick={vi.fn()}
          canCreateSource
          onRefresh={vi.fn()}
          isRefreshing={false}
        />
      );
    }

    const user = userEvent.setup();
    render(<ControlledWrapper />);

    await user.type(screen.getByPlaceholderText(GLOBAL_SEARCH_PLACEHOLDER), "Comercial");

    expect(screen.getByPlaceholderText(GLOBAL_SEARCH_PLACEHOLDER)).toHaveValue("Comercial");
  });

  it("test_filter_bar_search_input_reflects_the_controlled_value", () => {
    renderBar({ searchValue: "Reporte" });
    expect(screen.getByPlaceholderText(GLOBAL_SEARCH_PLACEHOLDER)).toHaveValue("Reporte");
  });
});

describe("SourcesFilterBar — Colecciones (CollectionMultiSelector, the page's own selection)", () => {
  it("test_filter_bar_renders_the_collection_multi_selector_with_the_current_selection", () => {
    renderBar();
    expect(screen.getByRole("button", { name: /seleccionar colecciones/i })).toHaveTextContent(
      "Tienda Nube"
    );
    // The single-collection `<select>` of the chat is NOT here any more.
    expect(screen.queryByLabelText("Seleccionar colección")).not.toBeInTheDocument();
  });

  it("test_filter_bar_changing_the_selection_calls_onSelectionChange", async () => {
    const user = userEvent.setup();
    const onSelectionChange = vi.fn();
    renderBar({ onSelectionChange });

    await user.click(screen.getByRole("button", { name: /seleccionar colecciones/i }));
    await user.click(screen.getByRole("option", { name: "Otro Proyecto" }));

    // Both ticked covers today's set, but only the "Todas" row produces the symbolic
    // "all" (RELIABILITY-003): ticking them one by one reports the list.
    expect(onSelectionChange).toHaveBeenCalledWith(["proj-1", "proj-2"]);
  });

  it("test_filter_bar_renders_the_project_selectors_own_empty_state_when_there_are_no_projects: inherited, not re-implemented", () => {
    renderBar({ collectionIds: [] });
    expect(screen.getByText("No hay colecciones asignadas")).toBeInTheDocument();
  });
});

describe("SourcesFilterBar — the Estado dropdown moved to the Estado column", () => {
  it("test_filter_bar_renders_no_status_dropdown_the_estado_column_owns_it", () => {
    // Replaces the retired "Estado dropdown" block. The four tests that used
    // to live here (options list, selecting a status, selecting "Todos",
    // controlled value) now belong to the column control and are covered in
    // `SourcesTable.test.tsx` / `SourcesTableSection.test.tsx`. What is
    // asserted HERE is the removal itself — a duplicate control silently
    // creeping back is exactly the two-sources-of-truth defect this move
    // fixed.
    renderBar();

    expect(screen.queryByLabelText("Estado")).not.toBeInTheDocument();
    expect(screen.queryByText("Todos")).not.toBeInTheDocument();
  });
});

describe("SourcesFilterBar — Nueva fuente button", () => {
  it("test_filter_bar_renders_the_nueva_fuente_button", () => {
    renderBar();
    expect(screen.getByRole("button", { name: "Nueva fuente" })).toBeInTheDocument();
  });

  it("test_filter_bar_clicking_nueva_fuente_calls_onNewSourceClick", async () => {
    const user = userEvent.setup();
    const onNewSourceClick = vi.fn();
    renderBar({ onNewSourceClick });

    await user.click(screen.getByRole("button", { name: "Nueva fuente" }));

    expect(onNewSourceClick).toHaveBeenCalledOnce();
  });

  // fix/e2e-mock-me-endpoint: closes a real gap — this component used to render
  // the button UNCONDITIONALLY, so a subject without `gestionar_fuentes_propias`
  // saw an affordance the backend would refuse (POST /collections/{id}/sources
  // requires it). Gated on the caller-supplied `canCreateSource` prop.
  it("test_filter_bar_hides_the_nueva_fuente_button_when_canCreateSource_is_false", () => {
    renderBar({ canCreateSource: false });
    expect(
      screen.queryByRole("button", { name: "Nueva fuente" })
    ).not.toBeInTheDocument();
  });
});

// reintentar-fuentes-fallidas (task 2.5). Spec: sources-management
// §boton-actualizar-fuentes-en-la-barra.
describe("SourcesFilterBar — Actualizar fuentes", () => {
  /** Every focusable control of the left group, in document order. */
  function leftGroupControls() {
    const left = screen.getByTestId("sources-filter-bar-left-group");
    return { left, controls: Array.from(left.querySelectorAll("input, button, select")) };
  }

  it("test_refresh_button_sits_right_after_the_collections_select_and_calls_onRefresh", async () => {
    const user = userEvent.setup();
    const onRefresh = vi.fn();
    renderBar({ onRefresh });

    const refresh = screen.getByRole("button", { name: "Actualizar fuentes" });
    const collections = screen.getByRole("button", { name: /seleccionar colecciones/i });
    const { left, controls } = leftGroupControls();
    // The control right after the «Colecciones» selector, in the LEFT group...
    expect(controls.indexOf(refresh)).toBe(controls.indexOf(collections) + 1);
    expect(controls.indexOf(collections)).toBeGreaterThanOrEqual(0);
    // ...while «Nueva fuente» stays in the right group.
    expect(left).not.toContainElement(screen.getByRole("button", { name: "Nueva fuente" }));

    await user.click(refresh);
    expect(onRefresh).toHaveBeenCalledOnce();
  });

  it("test_refresh_button_is_disabled_with_a_spinner_while_refreshing", async () => {
    const user = userEvent.setup();
    const onRefresh = vi.fn();
    renderBar({ onRefresh, isRefreshing: true });

    const refresh = screen.getByRole("button", { name: "Actualizar fuentes" });
    expect(refresh).toBeDisabled();
    expect(refresh).toHaveAttribute("aria-busy", "true");
    expect(within(refresh).getByTestId("refresh-spinner")).toBeInTheDocument();

    await user.click(refresh);
    expect(onRefresh).not.toHaveBeenCalled();
  });

  it("test_refresh_button_is_enabled_without_a_spinner_when_idle", () => {
    renderBar({ isRefreshing: false });

    const refresh = screen.getByRole("button", { name: "Actualizar fuentes" });
    expect(refresh).toBeEnabled();
    expect(within(refresh).queryByTestId("refresh-spinner")).toBeNull();
  });

  it("test_refresh_button_is_offered_even_without_canCreateSource", () => {
    // Refreshing is reading; it is not gated by the upload permission.
    renderBar({ canCreateSource: false });
    expect(screen.getByRole("button", { name: "Actualizar fuentes" })).toBeInTheDocument();
  });
});
