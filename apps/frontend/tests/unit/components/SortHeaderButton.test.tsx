/**
 * SortHeaderButton.test.tsx — areas-eliminar-y-ordenar, unidad G2.
 *
 * El control se extrae de `SourcesTable.tsx` para compartirlo con `AreasList`.
 * La red de la extracción son los tests EXISTENTES de `SourcesTable`, sin
 * tocar; este archivo fija el contrato del componente suelto.
 *
 * Spec: areas-folders-levels §la-lista-de-areas-se-ordena-por-cualquier-columna
 * ("la tabla de fuentes conserva su conducta con el encabezado compartido").
 */

import { describe, it, expect, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { SortHeaderButton, ariaSortFor } from "@/components/molecules/SortHeaderButton";

describe("SortHeaderButton", () => {
  it("test_sort_header_button_name_is_the_label_in_every_direction", () => {
    const { rerender } = render(<SortHeaderButton label="Nombre" direction={null} onToggle={vi.fn()} />);
    expect(screen.getByRole("button", { name: "Nombre" })).toBeInTheDocument();

    rerender(<SortHeaderButton label="Nombre" direction="asc" onToggle={vi.fn()} />);
    expect(screen.getByRole("button", { name: "Nombre" })).toBeInTheDocument();

    rerender(<SortHeaderButton label="Nombre" direction="desc" onToggle={vi.fn()} />);
    expect(screen.getByRole("button", { name: "Nombre" })).toBeInTheDocument();
  });

  it("test_sort_header_button_icon_is_aria_hidden_and_reflects_the_direction", () => {
    const { container, rerender } = render(
      <SortHeaderButton label="Nombre" direction={null} onToggle={vi.fn()} />
    );
    const iconClass = () => container.querySelector("svg")?.getAttribute("class") ?? "";
    expect(container.querySelector("svg")).toHaveAttribute("aria-hidden", "true");
    expect(iconClass()).toMatch(/lucide-chevrons-up-down/);
    expect(iconClass()).toMatch(/text-muted-foreground/);

    rerender(<SortHeaderButton label="Nombre" direction="asc" onToggle={vi.fn()} />);
    expect(iconClass()).toMatch(/lucide-chevron-up\b/);
    expect(iconClass()).toMatch(/text-foreground/);

    rerender(<SortHeaderButton label="Nombre" direction="desc" onToggle={vi.fn()} />);
    expect(iconClass()).toMatch(/lucide-chevron-down\b/);
  });

  it("test_sort_header_button_click_calls_on_toggle", async () => {
    const user = userEvent.setup();
    const onToggle = vi.fn();
    render(<SortHeaderButton label="Subáreas" direction={null} onToggle={onToggle} />);

    await user.click(screen.getByRole("button", { name: "Subáreas" }));

    expect(onToggle).toHaveBeenCalledTimes(1);
  });
});

describe("ariaSortFor", () => {
  it("test_aria_sort_for_is_absent_on_unsortable_columns", () => {
    expect(ariaSortFor(false, null)).toBeUndefined();
    expect(ariaSortFor(false, "asc")).toBeUndefined();
    expect(ariaSortFor(true, null)).toBe("none");
    expect(ariaSortFor(true, "asc")).toBe("ascending");
    expect(ariaSortFor(true, "desc")).toBe("descending");
  });
});
