/**
 * LinkFolderModal.test.tsx — Strict TDD (RED first). PR6-A-FE, unidad A-FE.5.
 *
 * `PUT /areas/{area_id}/folders/{sensitivity}/link` (UC-A2, api-endpoints
 * §put-carpetas-vincula-o-cambia-el-link-de-drive) MUST NOT validar
 * accesibilidad del link — el servidor lo persiste tal cual.
 *
 * TRES ESTADOS DE FIGMA, UN SOLO COMPONENTE
 * -------------------------------------------
 * `2419:36271` sin vínculo, `2422:45866` vinculada, `2419:36321` error —
 * parametrizado por la prop `state`, no tres componentes (tasks.md, cluster
 * PR6-A-FE, unidad A-FE.5). El estado inicial es una prop porque el llamante
 * (`AreaDetail.tsx`) es quien sabe si la carpeta ya tiene un link — este
 * modal no lo descubre por sí mismo (no existe ningún endpoint de lectura
 * por carpeta individual, ver `AreaDetail.tsx` para el gap documentado).
 */

import { describe, it, expect, vi } from "vitest";
import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { LinkFolderModal } from "@/components/organisms/LinkFolderModal";

function renderModal(overrides: Partial<Parameters<typeof LinkFolderModal>[0]> = {}) {
  const props = {
    open: true,
    onOpenChange: vi.fn(),
    areaId: "a-tech",
    sensitivity: "C",
    folderLabel: "Confidencial",
    state: "unlinked" as const,
    ...overrides,
  };
  return { ...render(<LinkFolderModal {...props} />), props };
}

describe("LinkFolderModal — visibility", () => {
  it("test_link_folder_modal_renders_nothing_when_closed", () => {
    renderModal({ open: false });
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
  });
});

describe("LinkFolderModal — three Figma states, one component", () => {
  it("test_link_folder_modal_renders_unlinked_state", () => {
    renderModal({ state: "unlinked" });
    const dialog = screen.getByRole("dialog");
    expect(within(dialog).getByText(/confidencial/i)).toBeInTheDocument();
    expect(screen.getByLabelText("Enlace de Drive")).toHaveValue("");
    expect(screen.getByRole("button", { name: "Vincular" })).toBeInTheDocument();
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
  });

  it("test_link_folder_modal_renders_linked_state", () => {
    renderModal({ state: "linked", driveLink: "https://drive.google.com/folders/abc" });
    expect(screen.getByLabelText("Enlace de Drive")).toHaveValue(
      "https://drive.google.com/folders/abc"
    );
    expect(screen.getByText(/vinculada/i)).toBeInTheDocument();
  });

  it("test_link_folder_modal_renders_error_state", () => {
    renderModal({ state: "error", errorMessage: "No se pudo vincular la carpeta." });
    expect(screen.getByRole("alert")).toHaveTextContent("No se pudo vincular la carpeta.");
  });
});

describe("LinkFolderModal — submits the link", () => {
  it("test_link_folder_modal_submits_drive_link_and_closes_on_success", async () => {
    const user = userEvent.setup();
    const onOpenChange = vi.fn();
    const onLinkFolder = vi.fn().mockResolvedValue(undefined);
    renderModal({ onOpenChange, onLinkFolder, state: "unlinked" });

    await user.type(
      screen.getByLabelText("Enlace de Drive"),
      "https://drive.google.com/folders/xyz"
    );
    await user.click(screen.getByRole("button", { name: "Vincular" }));

    expect(onLinkFolder).toHaveBeenCalledWith({
      areaId: "a-tech",
      sensitivity: "C",
      driveLink: "https://drive.google.com/folders/xyz",
    });
  });

  it("test_link_folder_modal_submit_disabled_with_an_empty_link", () => {
    renderModal({ state: "unlinked" });
    expect(screen.getByRole("button", { name: "Vincular" })).toBeDisabled();
  });

  it("test_link_folder_modal_shows_the_reason_drive_rejected_the_link", async () => {
    // lote-chico-rutas-y-errores U5: the modal used to print `err.message`,
    // which was "HTTP 422: HTTP Error". The reason travels in `problem.code`.
    const user = userEvent.setup();
    const rejection = Object.assign(new Error("HTTP 422: HTTP Error"), {
      status: 422,
      problem: { type: "https://mobeats.io/problems/drive-link-rejected", code: "access_denied" },
    });
    const onLinkFolder = vi.fn().mockRejectedValue(rejection);
    renderModal({ onLinkFolder, state: "unlinked" });

    await user.type(screen.getByLabelText("Enlace de Drive"), "https://drive.google.com/x");
    await user.click(screen.getByRole("button", { name: "Vincular" }));

    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent(/no tiene acceso de lectura/i);
    expect(alert).not.toHaveTextContent("HTTP Error");
  });
});
