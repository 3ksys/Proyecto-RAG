/**
 * AreaScopeSelector.test.tsx — Strict TDD (RED first). rebrand-tekiio-ui, unit B7.
 *
 * The chat's "Área de consulta" control: a single-select listbox offering `Todas`
 * (scope General) plus one option per `claims.area_access` entry. Controlled and pure —
 * the page owns the value and the navigation (`lib/chat/scopeSelection.ts`).
 *
 * The org catalogue is mocked to NINE areas on purpose
 * (general-query-scope §la-autorizacion-de-scope-es-explicita-y-fail-closed): a fixture
 * with only the granted areas could not tell "lists area_access" from "lists the
 * catalogue", which is the property under test.
 *
 * Spec: chat-query §selector-area-de-consulta-single-select
 */

import { useState } from "react";
import { describe, it, expect, vi, beforeEach } from "vitest";
import { render as rtlRender, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import type { ReactElement } from "react";

vi.mock("@/lib/api/useAreas", () => ({ useAreas: vi.fn() }));

import { AreaScopeSelector } from "@/components/molecules/AreaScopeSelector";
import { useAreas } from "@/lib/api/useAreas";
import { GENERAL_SCOPE, type ChatScope } from "@/lib/chat/scopeSelection";
import { IntlProvider } from "@/tests/unit/helpers/intl";

function render(ui: ReactElement) {
  return rtlRender(ui, { wrapper: IntlProvider });
}

const GRANTED = [
  { areaId: "a-1", areaName: "Tecnología" },
  { areaId: "a-2", areaName: "Marketing" },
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

beforeEach(() => {
  vi.clearAllMocks();
  vi.mocked(useAreas).mockReturnValue({
    data: ORG_CATALOGUE,
    isLoading: false,
  } as unknown as ReturnType<typeof useAreas>);
});

function Harness({ initial, areas = GRANTED }: { initial: ChatScope; areas?: typeof GRANTED }) {
  const [value, setValue] = useState<ChatScope>(initial);
  return <AreaScopeSelector areas={areas} value={value} onSelect={setValue} />;
}

function trigger() {
  return screen.getByRole("button", { name: /Área de consulta/ });
}

describe("AreaScopeSelector", () => {
  // Scenario: el menú lista Todas más las áreas concedidas, y nada más
  it("test_area_selector_lists_todas_plus_granted_areas_only", async () => {
    const user = userEvent.setup();
    render(<Harness initial={GENERAL_SCOPE} />);
    await user.click(trigger());

    const options = within(screen.getByRole("listbox")).getAllByRole("option");
    expect(options.map((o) => o.textContent)).toEqual(["Todas", "Tecnología", "Marketing"]);
    expect(screen.queryByRole("option", { name: "General" })).not.toBeInTheDocument();
    // The 7 areas of the catalogue the user holds no grant on are absent...
    expect(screen.queryByRole("option", { name: "Finanzas" })).not.toBeInTheDocument();
    // ...and the catalogue is never even asked for (GET /areas is Admin-gated: a 403
    // for every Member).
    expect(useAreas).not.toHaveBeenCalled();
  });

  // Scenario: la selección es única
  it("test_area_selector_is_single_select", async () => {
    const user = userEvent.setup();
    render(<Harness initial={{ scopeKind: "area", areaId: "a-1" }} />);
    expect(trigger()).toHaveTextContent("Tecnología");

    await user.click(trigger());
    await user.click(screen.getByRole("option", { name: "Marketing" }));
    expect(trigger()).toHaveTextContent("Marketing");

    await user.click(trigger());
    const listbox = screen.getByRole("listbox");
    expect(listbox).not.toHaveAttribute("aria-multiselectable");
    const selected = within(listbox)
      .getAllByRole("option")
      .filter((o) => o.getAttribute("aria-selected") === "true");
    expect(selected.map((o) => o.textContent)).toEqual(["Marketing"]);
    // The highlight is a token state layer, not a fixed colour.
    expect(selected[0]).toHaveClass("bg-accent/16");
  });

  // Scenario: sin accesos, solo Todas
  it("test_area_selector_with_empty_access_offers_only_todas", async () => {
    const user = userEvent.setup();
    render(<Harness initial={GENERAL_SCOPE} areas={[]} />);
    expect(trigger()).toHaveTextContent("Todas");
    await user.click(trigger());
    const options = within(screen.getByRole("listbox")).getAllByRole("option");
    expect(options.map((o) => o.textContent)).toEqual(["Todas"]);
  });

  // Scenario: teclado y cierre
  it("test_area_selector_escape_closes_and_returns_focus", async () => {
    const user = userEvent.setup();
    render(<Harness initial={GENERAL_SCOPE} />);
    const button = trigger();
    expect(button).toHaveAttribute("aria-haspopup", "listbox");
    expect(button).toHaveAttribute("aria-expanded", "false");

    await user.click(button);
    expect(button).toHaveAttribute("aria-expanded", "true");
    const listbox = screen.getByRole("listbox");
    expect(button).toHaveAttribute("aria-controls", listbox.id);
    // Focus lands on the selected option; arrows move it.
    expect(screen.getByRole("option", { name: "Todas" })).toHaveFocus();
    await user.keyboard("{ArrowDown}");
    expect(screen.getByRole("option", { name: "Tecnología" })).toHaveFocus();
    await user.keyboard("{End}");
    expect(screen.getByRole("option", { name: "Marketing" })).toHaveFocus();
    await user.keyboard("{Home}");
    expect(screen.getByRole("option", { name: "Todas" })).toHaveFocus();

    await user.keyboard("{Escape}");
    expect(screen.queryByRole("listbox")).not.toBeInTheDocument();
    expect(button).toHaveFocus();
    expect(button).toHaveAttribute("aria-expanded", "false");
  });

  it("test_area_selector_enter_chooses_and_click_outside_closes", async () => {
    const user = userEvent.setup();
    const onSelect = vi.fn();
    render(
      <>
        <button type="button">afuera</button>
        <AreaScopeSelector areas={GRANTED} value={GENERAL_SCOPE} onSelect={onSelect} />
      </>
    );
    await user.click(trigger());
    await user.keyboard("{ArrowDown}{Enter}");
    expect(onSelect).toHaveBeenCalledExactlyOnceWith({ scopeKind: "area", areaId: "a-1" });
    expect(screen.queryByRole("listbox")).not.toBeInTheDocument();

    await user.click(trigger());
    await user.click(screen.getByRole("button", { name: "afuera" }));
    expect(screen.queryByRole("listbox")).not.toBeInTheDocument();
    expect(onSelect).toHaveBeenCalledTimes(1);
  });

  it("test_area_selector_names_an_area_outside_access_neutrally_never_todas", () => {
    render(<AreaScopeSelector areas={GRANTED} value={{ scopeKind: "area", areaId: "a-9" }} onSelect={vi.fn()} />);
    expect(trigger()).toHaveTextContent("Área no disponible");
    expect(trigger()).not.toHaveTextContent("Todas");
  });

  it("test_area_selector_disabled_does_not_open", async () => {
    const user = userEvent.setup();
    render(<AreaScopeSelector areas={GRANTED} value={GENERAL_SCOPE} onSelect={vi.fn()} disabled />);
    expect(trigger()).toBeDisabled();
    await user.click(trigger());
    expect(screen.queryByRole("listbox")).not.toBeInTheDocument();
  });

  it("test_area_selector_value_tone_follows_new_or_existing_conversation", () => {
    const { rerender } = render(
      <AreaScopeSelector areas={GRANTED} value={GENERAL_SCOPE} onSelect={vi.fn()} />
    );
    // New chat: the value is On Surface Semibold; an existing conversation shows it in
    // Outline (exploration.md "Chat": "in a conversation the area value turns outline grey").
    expect(screen.getByText("Todas")).toHaveClass("text-title-md", "font-semibold", "text-foreground");
    rerender(<AreaScopeSelector areas={GRANTED} value={GENERAL_SCOPE} onSelect={vi.fn()} tone="muted" />);
    expect(screen.getByText("Todas")).toHaveClass("text-input");
    expect(screen.getByText("Área de consulta:")).toHaveClass("text-title-md", "text-input");
  });
});
