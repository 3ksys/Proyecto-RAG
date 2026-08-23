/**
 * SourcesFilterBar.test.tsx — Strict TDD (RED first).
 *
 * Figma migration ledger C.1 ("Gestion de fuentes - page"). Pure molecule:
 * search-by-name box + "Proyecto" dropdown (reuses the existing, pure,
 * already-tested `ProjectSelector` — switches the ACTIVE project, since
 * `GET /projects/{project_id}/sources` is per-project by path and there is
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
 */

import { useState } from "react";
import { describe, it, expect, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { SourcesFilterBar } from "@/components/molecules/SourcesFilterBar";

function renderBar(overrides: Partial<Parameters<typeof SourcesFilterBar>[0]> = {}) {
  const props = {
    searchValue: "",
    onSearchChange: vi.fn(),
    statusFilter: "all" as const,
    onStatusFilterChange: vi.fn(),
    projectIds: ["proj-1", "proj-2"],
    activeProjectId: "proj-1",
    projectNames: { "proj-1": "Tienda Nube", "proj-2": "Otro Proyecto" },
    onProjectSelect: vi.fn(),
    onNewSourceClick: vi.fn(),
    ...overrides,
  };
  return { ...render(<SourcesFilterBar {...props} />), props };
}

describe("SourcesFilterBar — search box", () => {
  it("test_filter_bar_renders_a_search_input_with_the_figma_placeholder", () => {
    renderBar();
    expect(screen.getByPlaceholderText("Buscar por nombre")).toBeInTheDocument();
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
          statusFilter="all"
          onStatusFilterChange={vi.fn()}
          projectIds={["proj-1"]}
          activeProjectId="proj-1"
          onProjectSelect={vi.fn()}
          onNewSourceClick={vi.fn()}
        />
      );
    }

    const user = userEvent.setup();
    render(<ControlledWrapper />);

    await user.type(screen.getByPlaceholderText("Buscar por nombre"), "Comercial");

    expect(screen.getByPlaceholderText("Buscar por nombre")).toHaveValue("Comercial");
  });

  it("test_filter_bar_search_input_reflects_the_controlled_value", () => {
    renderBar({ searchValue: "Reporte" });
    expect(screen.getByPlaceholderText("Buscar por nombre")).toHaveValue("Reporte");
  });
});

describe("SourcesFilterBar — Proyecto dropdown (reuses ProjectSelector, switches active project)", () => {
  it("test_filter_bar_renders_the_project_selector_with_the_active_project_selected", () => {
    renderBar();
    expect(screen.getByLabelText("Seleccionar proyecto")).toHaveValue("proj-1");
  });

  it("test_filter_bar_selecting_a_project_calls_onProjectSelect", async () => {
    const user = userEvent.setup();
    const onProjectSelect = vi.fn();
    renderBar({ onProjectSelect });

    await user.selectOptions(screen.getByLabelText("Seleccionar proyecto"), "proj-2");

    expect(onProjectSelect).toHaveBeenCalledWith("proj-2");
  });

  it("test_filter_bar_renders_the_project_selectors_own_empty_state_when_there_are_no_projects: inherited, not re-implemented", () => {
    renderBar({ projectIds: [] });
    expect(screen.getByText("No hay proyectos asignados")).toBeInTheDocument();
  });
});

describe("SourcesFilterBar — Estado dropdown (client-side status filter)", () => {
  it("test_filter_bar_renders_todos_plus_the_five_real_status_options", () => {
    renderBar();
    const select = screen.getByLabelText("Estado");
    const options = Array.from(select.querySelectorAll("option")).map((o) => o.textContent);
    expect(options).toEqual([
      "Todos",
      "Completado",
      "Fallido",
      "Procesando",
      "En cola",
      "Transcripción pendiente",
    ]);
  });

  it("test_filter_bar_selecting_a_status_calls_onStatusFilterChange", async () => {
    const user = userEvent.setup();
    const onStatusFilterChange = vi.fn();
    renderBar({ onStatusFilterChange });

    await user.selectOptions(screen.getByLabelText("Estado"), "failed");

    expect(onStatusFilterChange).toHaveBeenCalledWith("failed");
  });

  it("test_filter_bar_selecting_todos_calls_onStatusFilterChange_with_all", async () => {
    const user = userEvent.setup();
    const onStatusFilterChange = vi.fn();
    renderBar({ statusFilter: "failed", onStatusFilterChange });

    await user.selectOptions(screen.getByLabelText("Estado"), "Todos");

    expect(onStatusFilterChange).toHaveBeenCalledWith("all");
  });

  it("test_filter_bar_reflects_the_controlled_status_value", () => {
    renderBar({ statusFilter: "processing" });
    expect(screen.getByLabelText("Estado")).toHaveValue("processing");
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
});
