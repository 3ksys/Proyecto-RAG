/**
 * ContentAccessMatrix.test.tsx — Strict TDD (RED first). PR6-B-FE, unidad
 * B-FE.3, Figma frame `943:23176` ("ACCESO A OTRAS ÁREAS").
 *
 * Tabla Área × P/R/C para OTRAS áreas, paginada/buscable contra `GET
 * /areas/{area_id}/levels/{level_number}` (B-BE.5). El diseño de los
 * controles de búsqueda/paginación NO existe en el Figma V2
 * (`areas-folders-levels` §la-pantalla-de-acceso-a-otras-areas-escala-a-cien-areas)
 * — sólo la TABLA está diseñada; los controles siguen el comportamiento
 * exigido con la disposición más sobria que encaja. PURE — sin hooks.
 */

import { describe, it, expect, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { ContentAccessMatrix } from "@/components/molecules/ContentAccessMatrix";
import type { OtherAreaAccessOut } from "@/types/api";

function buildOtherAreas(): OtherAreaAccessOut[] {
  return [
    {
      area_id: "a-legal",
      area_name: "Legal",
      access: { publico_interno: true, restringido: false, confidencial: false },
    },
    {
      area_id: "a-hr",
      area_name: "Recursos Humanos",
      access: { publico_interno: false, restringido: false, confidencial: false },
    },
  ];
}

describe("ContentAccessMatrix", () => {
  it("test_content_access_matrix_renders_other_areas_paginated", () => {
    render(
      <ContentAccessMatrix
        otherAreas={buildOtherAreas()}
        page={1}
        pageSize={20}
        total={45}
        searchTerm=""
        onSearchTermChange={vi.fn()}
        onPageChange={vi.fn()}
        onToggle={vi.fn()}
      />
    );

    expect(screen.getByText("Legal")).toBeInTheDocument();
    expect(screen.getByText("Recursos Humanos")).toBeInTheDocument();
    // 45 total, 20 por página -> 3 páginas
    expect(screen.getByText(/página 1 de 3/i)).toBeInTheDocument();
  });

  it("test_content_access_matrix_search_input_calls_the_handler", async () => {
    const user = userEvent.setup();
    const onSearchTermChange = vi.fn();
    render(
      <ContentAccessMatrix
        otherAreas={buildOtherAreas()}
        page={1}
        pageSize={20}
        total={2}
        searchTerm=""
        onSearchTermChange={onSearchTermChange}
        onPageChange={vi.fn()}
        onToggle={vi.fn()}
      />
    );

    await user.type(screen.getByRole("searchbox"), "Le");
    expect(onSearchTermChange).toHaveBeenCalled();
  });

  it("test_content_access_matrix_next_page_button_calls_the_handler", async () => {
    const user = userEvent.setup();
    const onPageChange = vi.fn();
    render(
      <ContentAccessMatrix
        otherAreas={buildOtherAreas()}
        page={1}
        pageSize={20}
        total={45}
        searchTerm=""
        onSearchTermChange={vi.fn()}
        onPageChange={onPageChange}
        onToggle={vi.fn()}
      />
    );

    await user.click(screen.getByRole("button", { name: /siguiente/i }));
    expect(onPageChange).toHaveBeenCalledWith(2);
  });

  it("test_content_access_matrix_toggling_a_cell_calls_the_handler_with_area_and_sensitivity", async () => {
    const user = userEvent.setup();
    const onToggle = vi.fn();
    render(
      <ContentAccessMatrix
        otherAreas={buildOtherAreas()}
        page={1}
        pageSize={20}
        total={2}
        searchTerm=""
        onSearchTermChange={vi.fn()}
        onPageChange={vi.fn()}
        onToggle={onToggle}
      />
    );

    const legalRow = screen.getByText("Legal").closest("tr")!;
    const restringidoSwitch = screen.getAllByRole("switch", { name: /restringido/i })[0];
    await user.click(restringidoSwitch);
    expect(legalRow).toBeInTheDocument();
    expect(onToggle).toHaveBeenCalledWith("a-legal", "restringido", true);
  });

  it("test_content_access_matrix_a_fresh_level_has_zero_grants_rendered_unchecked", () => {
    render(
      <ContentAccessMatrix
        otherAreas={[
          {
            area_id: "a-legal",
            area_name: "Legal",
            access: { publico_interno: false, restringido: false, confidencial: false },
          },
        ]}
        page={1}
        pageSize={20}
        total={1}
        searchTerm=""
        onSearchTermChange={vi.fn()}
        onPageChange={vi.fn()}
        onToggle={vi.fn()}
      />
    );

    for (const sw of screen.getAllByRole("switch")) {
      expect(sw).toHaveAttribute("aria-checked", "false");
    }
  });
});
