/**
 * AreaFolderScopeSelector.test.tsx — Strict TDD (RED first). consulta-multi-area-coleccion,
 * unit 4.4 (design.md D12).
 *
 * The chat's "Área de consulta" control, now MULTI-select and two-level: `Todas`
 * (General), then each granted area — the whole area — with its enabled folders under
 * it. Controlled and pure: the page owns the selection; the rules live in
 * `lib/chat/querySelection.ts`.
 *
 * The org catalogue is mocked to NINE areas on purpose: a fixture with only the granted
 * areas could not tell "lists area_access" from "lists the catalogue", which is the
 * property under test. The same goes for the collection names: they differ from every
 * folder label so a selector that rendered them would be visible.
 *
 * Spec: chat-query §selector-area-de-consulta-multiseleccion,
 *       §selector-area-de-consulta-en-una-conversacion-existente (readOnly),
 *       §el-chat-no-ofrece-ningun-control-de-coleccion
 */

import { useState } from "react";
import { describe, it, expect, vi, beforeEach } from "vitest";
import { render as rtlRender, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import type { ReactElement } from "react";

vi.mock("@/lib/api/useAreas", () => ({ useAreas: vi.fn() }));
vi.mock("@/lib/api/useCollections", () => ({ useCollections: vi.fn() }));

import {
  AreaFolderScopeSelector,
  type AreaFolderOption,
} from "@/components/molecules/AreaFolderScopeSelector";
import { useAreas } from "@/lib/api/useAreas";
import { useCollections } from "@/lib/api/useCollections";
import { GENERAL_SELECTION, toWire, type QuerySelection } from "@/lib/chat/querySelection";
import { IntlProvider } from "@/tests/unit/helpers/intl";

function render(ui: ReactElement) {
  return rtlRender(ui, { wrapper: IntlProvider });
}

const GRANTED: AreaFolderOption[] = [
  { areaId: "a-1", areaName: "Tecnología", sensitivities: ["confidencial", "publico_interno"] },
  { areaId: "a-2", areaName: "Marketing", sensitivities: ["restringido"] },
];

const ORG_CATALOGUE = [
  "Tecnología",
  "Marketing",
  "Finanzas",
  "Legales",
  "Ventas",
  "Operaciones",
  "Recursos Humanos",
  "Soporte",
  "Producto",
].map((name, i) => ({ id: `a-${i + 1}`, name }));

const COLLECTIONS = [
  { id: "col-1", name: "Drive Tecnología 2025", has_linked_drive_folder: true },
  { id: "col-2", name: "Carpeta Marketing Q3", has_linked_drive_folder: true },
];

beforeEach(() => {
  vi.clearAllMocks();
  vi.mocked(useAreas).mockReturnValue({
    data: ORG_CATALOGUE,
    isLoading: false,
  } as unknown as ReturnType<typeof useAreas>);
  vi.mocked(useCollections).mockReturnValue({
    data: COLLECTIONS,
    isLoading: false,
  } as unknown as ReturnType<typeof useCollections>);
});

let lastSelection: QuerySelection = GENERAL_SELECTION;

function Harness({
  initial = GENERAL_SELECTION,
  areas = GRANTED,
}: {
  initial?: QuerySelection;
  areas?: AreaFolderOption[];
}) {
  const [value, setValue] = useState<QuerySelection>(initial);
  return (
    <AreaFolderScopeSelector
      areas={areas}
      value={value}
      onChange={(next) => {
        lastSelection = next;
        setValue(next);
      }}
    />
  );
}

function trigger() {
  return screen.getByRole("button", { name: /Área de consulta/ });
}

function optionNames(): string[] {
  return within(screen.getByRole("listbox"))
    .getAllByRole("option")
    .map((o) => o.getAttribute("aria-label") ?? o.textContent ?? "");
}

function selectedNames(): string[] {
  return within(screen.getByRole("listbox"))
    .getAllByRole("option")
    .filter((o) => o.getAttribute("aria-selected") === "true")
    .map((o) => o.getAttribute("aria-label") ?? o.textContent ?? "");
}

describe("AreaFolderScopeSelector", () => {
  // Scenario: el panel lista Todas, las áreas concedidas y sólo sus carpetas habilitadas
  it("test_area_selector_lists_todas_plus_granted_areas_and_enabled_folders_only", async () => {
    const user = userEvent.setup();
    render(<Harness />);
    await user.click(trigger());

    expect(optionNames()).toEqual([
      "Todas",
      "Tecnología",
      "Tecnología · Público interno",
      "Tecnología · Confidencial",
      "Marketing",
      "Marketing · Restringido",
    ]);
    expect(screen.queryByRole("option", { name: "General" })).not.toBeInTheDocument();
    // The catalogue areas without a grant are absent, and the catalogue is never asked for.
    expect(screen.queryByRole("option", { name: "Finanzas" })).not.toBeInTheDocument();
    expect(useAreas).not.toHaveBeenCalled();
  });

  it("test_area_selector_offers_only_the_enabled_folders_of_each_area", async () => {
    const user = userEvent.setup();
    render(<Harness />);
    await user.click(trigger());
    // Positive half first, or the absences below would pass with no panel at all.
    expect(screen.getByRole("option", { name: "Marketing · Restringido" })).toBeInTheDocument();
    expect(screen.getByRole("option", { name: "Tecnología · Confidencial" })).toBeInTheDocument();
    // Marketing holds only `restringido`: the other two folders are never offered there.
    expect(screen.queryByRole("option", { name: "Marketing · Público interno" })).not.toBeInTheDocument();
    expect(screen.queryByRole("option", { name: "Marketing · Confidencial" })).not.toBeInTheDocument();
    // And Tecnología, which lacks `restringido`, does not offer it.
    expect(screen.queryByRole("option", { name: "Tecnología · Restringido" })).not.toBeInTheDocument();
  });

  // Scenario: Todas es excluyente en las dos direcciones
  it("test_area_selector_todas_is_exclusive_both_ways", async () => {
    const user = userEvent.setup();
    render(
      <Harness
        initial={{
          kind: "selection",
          entries: [
            { areaId: "a-1", sensitivities: "all" },
            { areaId: "a-2", sensitivities: ["restringido"] },
          ],
        }}
      />
    );
    await user.click(trigger());
    expect(selectedNames()).toEqual(["Tecnología", "Marketing · Restringido"]);

    await user.click(screen.getByRole("option", { name: "Todas" }));
    expect(selectedNames()).toEqual(["Todas"]);
    expect(lastSelection).toEqual(GENERAL_SELECTION);

    await user.click(screen.getByRole("option", { name: "Tecnología" }));
    expect(screen.getByRole("option", { name: "Todas" })).toHaveAttribute("aria-selected", "false");
    expect(selectedNames()).toEqual(["Tecnología"]);
  });

  // Scenario: se combinan un área completa y una carpeta suelta de otra área
  it("test_area_selector_combines_a_whole_area_and_a_loose_folder", async () => {
    const user = userEvent.setup();
    render(<Harness />);
    await user.click(trigger());
    await user.click(screen.getByRole("option", { name: "Tecnología" }));
    await user.click(screen.getByRole("option", { name: "Marketing · Restringido" }));

    expect(screen.getByRole("listbox")).toHaveAttribute("aria-multiselectable", "true");
    expect(selectedNames()).toEqual(["Tecnología", "Marketing · Restringido"]);
    // The panel stays open while combining: it is a multi-select.
    expect(screen.getByRole("listbox")).toBeInTheDocument();
    expect(toWire(lastSelection)).toEqual({
      scope_kind: "selection",
      entries: [
        { area_id: "a-1", sensitivities: null },
        { area_id: "a-2", sensitivities: ["restringido"] },
      ],
    });
    // P7 on the trigger: the first entry plus the count.
    expect(trigger()).toHaveTextContent("Tecnología + 1");
  });

  // Scenario: área completa y carpetas de la misma área son excluyentes (UI half)
  it("test_area_selector_whole_area_and_its_folder_are_exclusive", async () => {
    const user = userEvent.setup();
    render(<Harness initial={{ kind: "selection", entries: [{ areaId: "a-1", sensitivities: "all" }] }} />);
    await user.click(trigger());
    await user.click(screen.getByRole("option", { name: "Tecnología · Confidencial" }));
    expect(selectedNames()).toEqual(["Tecnología · Confidencial"]);
    expect(screen.getByRole("option", { name: "Tecnología" })).toHaveAttribute("aria-selected", "false");
    expect(trigger()).toHaveTextContent("Tecnología · Confidencial");
  });

  // Scenario: desmarcar lo último deja una selección vacía (selector half)
  it("test_area_selector_unchecking_the_last_entry_shows_the_empty_hint_not_todas", async () => {
    const user = userEvent.setup();
    render(<Harness initial={{ kind: "selection", entries: [{ areaId: "a-1", sensitivities: "all" }] }} />);
    expect(screen.queryByText("Elegí al menos un área")).not.toBeInTheDocument();
    await user.click(trigger());
    await user.click(screen.getByRole("option", { name: "Tecnología" }));

    expect(selectedNames()).toEqual([]);
    expect(lastSelection).toEqual({ kind: "selection", entries: [] });
    expect(screen.getByText("Elegí al menos un área")).toBeInTheDocument();
    expect(trigger()).not.toHaveTextContent("Todas");
  });

  // Scenario: sin accesos, solo Todas
  it("test_area_selector_with_empty_access_offers_only_todas", async () => {
    const user = userEvent.setup();
    render(<Harness areas={[]} />);
    expect(trigger()).toHaveTextContent("Todas");
    await user.click(trigger());
    expect(optionNames()).toEqual(["Todas"]);
  });

  // Scenario: teclado y cierre
  it("test_area_selector_escape_closes_and_returns_focus", async () => {
    const user = userEvent.setup();
    render(<Harness />);
    const button = trigger();
    expect(button).toHaveAttribute("aria-haspopup", "listbox");
    expect(button).toHaveAttribute("aria-expanded", "false");

    await user.click(button);
    expect(button).toHaveAttribute("aria-expanded", "true");
    expect(button).toHaveAttribute("aria-controls", screen.getByRole("listbox").id);
    expect(screen.getByRole("option", { name: "Todas" })).toHaveFocus();
    await user.keyboard("{ArrowDown}");
    expect(screen.getByRole("option", { name: "Tecnología" })).toHaveFocus();
    // Space toggles the focused option and keeps the panel open.
    await user.keyboard(" ");
    expect(selectedNames()).toEqual(["Tecnología"]);
    await user.keyboard("{End}");
    expect(screen.getByRole("option", { name: "Marketing · Restringido" })).toHaveFocus();
    await user.keyboard("{Enter}");
    expect(selectedNames()).toEqual(["Tecnología", "Marketing · Restringido"]);
    await user.keyboard("{Home}");
    expect(screen.getByRole("option", { name: "Todas" })).toHaveFocus();

    await user.keyboard("{Escape}");
    expect(screen.queryByRole("listbox")).not.toBeInTheDocument();
    expect(button).toHaveFocus();
    expect(button).toHaveAttribute("aria-expanded", "false");
  });

  it("test_area_selector_click_outside_closes", async () => {
    const user = userEvent.setup();
    const onChange = vi.fn();
    render(
      <>
        <button type="button">afuera</button>
        <AreaFolderScopeSelector areas={GRANTED} value={GENERAL_SELECTION} onChange={onChange} />
      </>
    );
    await user.click(trigger());
    expect(screen.getByRole("listbox")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "afuera" }));
    expect(screen.queryByRole("listbox")).not.toBeInTheDocument();
    expect(onChange).not.toHaveBeenCalled();
  });

  it("test_area_selector_disabled_does_not_open", async () => {
    const user = userEvent.setup();
    render(<AreaFolderScopeSelector areas={GRANTED} value={GENERAL_SELECTION} onChange={vi.fn()} disabled />);
    expect(trigger()).toBeDisabled();
    await user.click(trigger());
    expect(screen.queryByRole("listbox")).not.toBeInTheDocument();
  });

  it("test_area_selector_names_an_area_outside_access_neutrally_never_todas", () => {
    render(
      <AreaFolderScopeSelector
        areas={GRANTED}
        value={{ kind: "selection", entries: [{ areaId: "a-9", sensitivities: "all" }] }}
        onChange={vi.fn()}
      />
    );
    expect(trigger()).toHaveTextContent("Área no disponible");
    expect(trigger()).not.toHaveTextContent("Todas");
  });

  // Scenario: las carpetas del selector no son nombres ni ids de colección
  it("test_selector_folders_are_sensitivities_not_collection_names_or_ids", async () => {
    const user = userEvent.setup();
    const { container } = render(<Harness />);
    await user.click(trigger());
    await user.click(screen.getByRole("option", { name: "Marketing · Restringido" }));

    for (const collection of COLLECTIONS) {
      expect(screen.queryByText(collection.name)).not.toBeInTheDocument();
      expect(container.innerHTML).not.toContain(collection.id);
    }
    expect(useCollections).not.toHaveBeenCalled();
    expect(JSON.stringify(toWire(lastSelection))).not.toMatch(/col-|collection/);
    expect(toWire(lastSelection)).toEqual({
      scope_kind: "selection",
      entries: [{ area_id: "a-2", sensitivities: ["restringido"] }],
    });
  });

  it("test_area_selector_highlight_is_a_token_state_layer_and_marks_are_not_native_checkboxes", async () => {
    const user = userEvent.setup();
    const { container } = render(
      <Harness initial={{ kind: "selection", entries: [{ areaId: "a-1", sensitivities: "all" }] }} />
    );
    await user.click(trigger());
    expect(screen.getByRole("option", { name: "Tecnología" })).toHaveClass("bg-accent/16");
    expect(container.querySelector("input")).toBeNull();
  });

  describe("readOnly (an existing conversation, P5)", () => {
    const PERSISTED: QuerySelection = {
      kind: "selection",
      entries: [
        { areaId: "a-1", sensitivities: "all" },
        { areaId: "a-2", sensitivities: ["confidencial"] },
      ],
    };
    const DETAIL_AREAS: AreaFolderOption[] = [
      { areaId: "a-1", areaName: "Tecnología", sensitivities: [] },
      { areaId: "a-2", areaName: "Marketing", sensitivities: [] },
    ];

    it("test_area_selector_read_only_lists_the_persisted_entries_and_changes_nothing", async () => {
      const user = userEvent.setup();
      const onChange = vi.fn();
      render(
        <AreaFolderScopeSelector areas={DETAIL_AREAS} value={PERSISTED} onChange={onChange} readOnly tone="muted" />
      );
      expect(trigger()).toHaveTextContent("Tecnología + 1");
      await user.click(trigger());

      expect(optionNames()).toEqual(["Tecnología", "Marketing · Confidencial"]);
      for (const option of within(screen.getByRole("listbox")).getAllByRole("option")) {
        expect(option).toHaveAttribute("aria-disabled", "true");
      }
      await user.click(screen.getByRole("option", { name: "Marketing · Confidencial" }));
      await user.keyboard(" ");
      expect(onChange).not.toHaveBeenCalled();
      // Read-only never shows the empty-selection hint, and never offers Todas.
      expect(screen.queryByText("Elegí al menos un área")).not.toBeInTheDocument();
      expect(screen.queryByRole("option", { name: "Todas" })).not.toBeInTheDocument();
    });

    it("test_area_selector_read_only_marks_unavailable_entries", async () => {
      const user = userEvent.setup();
      render(
        <AreaFolderScopeSelector
          areas={DETAIL_AREAS}
          value={PERSISTED}
          readOnly
          unavailableAreaIds={["a-2"]}
        />
      );
      await user.click(trigger());
      const marketing = screen.getByRole("option", { name: /^Marketing · Confidencial/ });
      expect(marketing).toHaveTextContent("(no disponible)");
      expect(screen.getByRole("option", { name: "Tecnología" })).not.toHaveTextContent("(no disponible)");
      expect(trigger()).not.toHaveTextContent("Todas");
    });

    it("test_area_selector_read_only_general_shows_todas", async () => {
      const user = userEvent.setup();
      render(<AreaFolderScopeSelector areas={[]} value={GENERAL_SELECTION} readOnly />);
      expect(trigger()).toHaveTextContent("Todas");
      await user.click(trigger());
      expect(optionNames()).toEqual(["Todas"]);
      expect(screen.getByRole("option", { name: "Todas" })).toHaveAttribute("aria-disabled", "true");
    });
  });
});
