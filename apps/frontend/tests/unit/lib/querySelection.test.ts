/**
 * querySelection.test.ts — Strict TDD (RED first). consulta-multi-area-coleccion, unit 4.2.
 *
 * `lib/chat/querySelection.ts` is the pure client model of a query's scope (design.md
 * D12): General, or an ordered selection of area entries — a whole area or explicit
 * folders of it. The selector, the request body and the history label all go through
 * it, so the rules live once.
 *
 * Spec: chat-query §selector-area-de-consulta-multiseleccion,
 *       §sidebar-area-label-se-lee-de-la-fila-y-general-no-se-resuelve (P7),
 *       query-scope-selection §el-alcance-es-general-o-una-seleccion-de-entradas-por-area
 */

import { describe, it, expect } from "vitest";
import {
  GENERAL_SELECTION,
  fromEntryScope,
  fromPersistedScope,
  isSelectionSendable,
  labelScopeFromRow,
  labelScopeFromSelection,
  scopeEntryLabels,
  scopeLabel,
  selectAll,
  toWire,
  toggleFolder,
  toggleWholeArea,
  type QuerySelection,
  type ScopeLabelCatalog,
  type SelectionEntry,
} from "@/lib/chat/querySelection";

const LABELS: ScopeLabelCatalog = {
  all: "Todas",
  none: "Ninguna área",
  unavailable: "Área no disponible",
  folders: {
    publico_interno: "Público interno",
    restringido: "Restringido",
    confidencial: "Confidencial",
  },
};

const NAMES: Record<string, string> = { "a-1": "Tecnología", "a-2": "Marketing", "a-3": "Ventas" };
const nameOf = (id: string) => NAMES[id] ?? null;

function selection(...entries: SelectionEntry[]): QuerySelection {
  return { kind: "selection", entries };
}

describe("lib/chat/querySelection — selection rules (D12)", () => {
  it("test_todas_clears_every_area_and_folder", () => {
    // Todas is exclusive: whatever was marked, choosing it yields General with no entries.
    expect(selectAll()).toEqual({ kind: "general" });
    expect(GENERAL_SELECTION).toEqual({ kind: "general" });
  });

  it("test_marking_an_area_or_a_folder_leaves_general", () => {
    expect(toggleWholeArea(GENERAL_SELECTION, "a-1")).toEqual(
      selection({ areaId: "a-1", sensitivities: "all" })
    );
    expect(toggleFolder(GENERAL_SELECTION, "a-2", "restringido")).toEqual(
      selection({ areaId: "a-2", sensitivities: ["restringido"] })
    );
  });

  it("test_a_whole_area_and_a_loose_folder_of_another_area_combine_in_order", () => {
    const next = toggleFolder(toggleWholeArea(GENERAL_SELECTION, "a-1"), "a-2", "restringido");
    expect(next).toEqual(
      selection({ areaId: "a-1", sensitivities: "all" }, { areaId: "a-2", sensitivities: ["restringido"] })
    );
  });

  it("test_whole_area_and_its_folders_are_mutually_exclusive", () => {
    const whole = selection({ areaId: "a-1", sensitivities: "all" });
    // Marking a folder of a whole-area entry turns the entry into explicit folders {C}.
    expect(toggleFolder(whole, "a-1", "confidencial")).toEqual(
      selection({ areaId: "a-1", sensitivities: ["confidencial"] })
    );
    // And marking the whole area over explicit folders replaces them, in place.
    const mixed = selection(
      { areaId: "a-2", sensitivities: ["restringido"] },
      { areaId: "a-1", sensitivities: ["confidencial", "publico_interno"] }
    );
    expect(toggleWholeArea(mixed, "a-1")).toEqual(
      selection({ areaId: "a-2", sensitivities: ["restringido"] }, { areaId: "a-1", sensitivities: "all" })
    );
  });

  it("test_folders_of_an_entry_keep_the_enum_order_and_do_not_repeat", () => {
    let s = toggleFolder(GENERAL_SELECTION, "a-1", "confidencial");
    s = toggleFolder(s, "a-1", "publico_interno");
    expect(s).toEqual(selection({ areaId: "a-1", sensitivities: ["publico_interno", "confidencial"] }));
    // Toggling a marked folder unmarks it; the entry survives while a folder remains.
    expect(toggleFolder(s, "a-1", "confidencial")).toEqual(
      selection({ areaId: "a-1", sensitivities: ["publico_interno"] })
    );
  });

  it("test_unchecking_the_last_entry_leaves_an_empty_selection_that_disables_send", () => {
    const only = selection({ areaId: "a-1", sensitivities: "all" });
    const emptied = toggleWholeArea(only, "a-1");
    // Empty, NOT General: a General nobody chose would be wider than intended.
    expect(emptied).toEqual({ kind: "selection", entries: [] });
    expect(isSelectionSendable(emptied)).toBe(false);
    expect(toWire(emptied)).toBeNull();

    const lastFolder = toggleFolder(selection({ areaId: "a-2", sensitivities: ["restringido"] }), "a-2", "restringido");
    expect(lastFolder).toEqual({ kind: "selection", entries: [] });
    expect(isSelectionSendable(lastFolder)).toBe(false);

    expect(isSelectionSendable(GENERAL_SELECTION)).toBe(true);
    expect(isSelectionSendable(only)).toBe(true);
  });

  it("test_marking_every_area_by_hand_stays_a_selection_not_general", () => {
    let s = toggleWholeArea(GENERAL_SELECTION, "a-1");
    s = toggleWholeArea(s, "a-2");
    s = toggleWholeArea(s, "a-3");
    expect(s.kind).toBe("selection");
    expect(toWire(s)).toEqual({
      scope_kind: "selection",
      entries: [
        { area_id: "a-1", sensitivities: null },
        { area_id: "a-2", sensitivities: null },
        { area_id: "a-3", sensitivities: null },
      ],
    });
  });
});

describe("lib/chat/querySelection — wire and URL entry (D2, P9)", () => {
  it("test_to_wire_general_declares_the_kind_and_carries_no_entries", () => {
    const wire = toWire(GENERAL_SELECTION);
    expect(wire).toEqual({ scope_kind: "general" });
    expect(wire).not.toHaveProperty("entries");
  });

  it("test_to_wire_maps_a_whole_area_to_null_and_folders_to_ddl_literals", () => {
    const wire = toWire(
      selection({ areaId: "a-1", sensitivities: "all" }, { areaId: "a-2", sensitivities: ["restringido", "confidencial"] })
    );
    expect(wire).toEqual({
      scope_kind: "selection",
      entries: [
        { area_id: "a-1", sensitivities: null },
        { area_id: "a-2", sensitivities: ["restringido", "confidencial"] },
      ],
    });
    expect(JSON.stringify(wire)).not.toContain("collection");
  });

  it("test_from_entry_scope_maps_the_url_entry_to_one_whole_area_or_general", () => {
    expect(fromEntryScope({ scopeKind: "general", areaId: null })).toEqual(GENERAL_SELECTION);
    expect(fromEntryScope({ scopeKind: "area", areaId: "a-1" })).toEqual(
      selection({ areaId: "a-1", sensitivities: "all" })
    );
  });

  it("test_from_persisted_scope_reads_a_row_or_a_detail_in_order", () => {
    expect(fromPersistedScope("general", [])).toEqual(GENERAL_SELECTION);
    expect(
      fromPersistedScope("selection", [
        { area_id: "a-2", sensitivities: ["confidencial"] },
        { area_id: "a-1", sensitivities: null },
      ])
    ).toEqual(selection({ areaId: "a-2", sensitivities: ["confidencial"] }, { areaId: "a-1", sensitivities: "all" }));
  });
});

describe("lib/chat/querySelection — scopeLabel (P7)", () => {
  it("test_scope_label_of_general_is_todas_never_general", () => {
    const label = scopeLabel({ kind: "general" }, LABELS);
    expect(label).toBe("Todas");
    expect(label).not.toContain("General");
  });

  it("test_scope_label_of_one_whole_area_is_its_name", () => {
    expect(scopeLabel(labelScopeFromRow("selection", [{ area_id: "a-1", area_name: "Service Delivery Management", sensitivities: null }]), LABELS)).toBe(
      "Service Delivery Management"
    );
  });

  it("test_scope_label_of_explicit_folders_is_area_dot_folders_in_enum_order", () => {
    expect(
      scopeLabel(
        labelScopeFromRow("selection", [{ area_id: "a-9", area_name: "Customer Success", sensitivities: ["confidencial", "restringido"] }]),
        LABELS
      )
    ).toBe("Customer Success · Restringido, Confidencial");
  });

  it("test_scope_label_of_several_entries_is_the_first_plus_the_count", () => {
    const scope = labelScopeFromRow("selection", [
      { area_id: "a-1", area_name: "Tecnología", sensitivities: null },
      { area_id: "a-2", area_name: "Marketing", sensitivities: ["confidencial"] },
      { area_id: "a-3", area_name: "Ventas", sensitivities: null },
    ]);
    expect(scopeLabel(scope, LABELS)).toBe("Tecnología + 2");
    expect(scopeEntryLabels(scope, LABELS)).toEqual(["Tecnología", "Marketing · Confidencial", "Ventas"]);
  });

  it("test_scope_label_of_an_empty_selection_is_not_todas", () => {
    expect(scopeLabel(labelScopeFromSelection({ kind: "selection", entries: [] }, nameOf), LABELS)).toBe("Ninguna área");
  });

  it("test_scope_label_of_an_unknown_area_is_neutral_not_todas", () => {
    const scope = labelScopeFromSelection(selection({ areaId: "a-404", sensitivities: "all" }), nameOf);
    expect(scopeLabel(scope, LABELS)).toBe("Área no disponible");
  });

  it("test_the_selector_and_the_row_label_the_same_scope_identically", () => {
    const fromSelector = labelScopeFromSelection(
      selection({ areaId: "a-1", sensitivities: "all" }, { areaId: "a-2", sensitivities: ["confidencial"] }),
      nameOf
    );
    const fromRow = labelScopeFromRow("selection", [
      { area_id: "a-1", area_name: "Tecnología", sensitivities: null },
      { area_id: "a-2", area_name: "Marketing", sensitivities: ["confidencial"] },
    ]);
    expect(scopeLabel(fromSelector, LABELS)).toBe("Tecnología + 1");
    expect(scopeLabel(fromRow, LABELS)).toBe(scopeLabel(fromSelector, LABELS));
  });
});
