/**
 * EditFolderModal.test.tsx — Strict TDD (RED first). PR6-A-FE, unidad A-FE.6.
 *
 * Figma frame `2422:46211` — modal "Editar carpeta". Cambia el link de una
 * carpeta YA vinculada (UC-A2), reutilizando el MISMO `PUT
 * /areas/{area_id}/folders/{sensitivity}/link` que `LinkFolderModal.tsx`: el
 * backend no distingue "vincular por primera vez" de "cambiar un link ya
 * vinculado" (`useLinkFolder.ts`'s docstring). La diferencia entre los dos
 * modales es de SUPERFICIE (Figma dibuja dos frames distintos, uno para el
 * alta y otro para la edición), no de contrato HTTP.
 */

import { describe, it, expect, vi } from "vitest";
import { render, screen, within, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { EditFolderModal } from "@/components/organisms/EditFolderModal";

function renderModal(overrides: Partial<Parameters<typeof EditFolderModal>[0]> = {}) {
  const props = {
    open: true,
    onOpenChange: vi.fn(),
    areaId: "a-tech",
    sensitivity: "C",
    folderLabel: "Confidencial",
    driveLink: "https://drive.google.com/folders/abc",
    ...overrides,
  };
  return { ...render(<EditFolderModal {...props} />), props };
}

describe("EditFolderModal — visibility", () => {
  it("test_edit_folder_modal_renders_nothing_when_closed", () => {
    renderModal({ open: false });
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
  });

  it("test_edit_folder_modal_renders_the_figma_title_when_open", () => {
    renderModal();
    const dialog = screen.getByRole("dialog");
    expect(within(dialog).getByText("Editar carpeta")).toBeInTheDocument();
  });
});

describe("EditFolderModal — pristine state prefills the current link", () => {
  it("test_edit_folder_modal_prefills_the_current_drive_link", () => {
    renderModal({ driveLink: "https://drive.google.com/folders/abc" });
    expect(screen.getByLabelText("Enlace de Drive")).toHaveValue(
      "https://drive.google.com/folders/abc"
    );
  });
});

describe("EditFolderModal — submits new link", () => {
  it("test_edit_folder_modal_submits_new_link", async () => {
    const user = userEvent.setup();
    const onOpenChange = vi.fn();
    const onEditFolder = vi.fn().mockResolvedValue(undefined);
    renderModal({ onOpenChange, onEditFolder });

    const input = screen.getByLabelText("Enlace de Drive");
    await user.clear(input);
    await user.type(input, "https://drive.google.com/folders/new-link");
    await user.click(screen.getByTestId("edit-folder-modal-submit-btn"));

    await waitFor(() =>
      expect(onEditFolder).toHaveBeenCalledWith({
        areaId: "a-tech",
        sensitivity: "C",
        driveLink: "https://drive.google.com/folders/new-link",
      })
    );
    await waitFor(() => expect(onOpenChange).toHaveBeenCalledWith(false));
  });

  it("test_edit_folder_modal_submit_disabled_when_the_link_is_cleared", async () => {
    const user = userEvent.setup();
    renderModal();

    await user.clear(screen.getByLabelText("Enlace de Drive"));

    expect(screen.getByTestId("edit-folder-modal-submit-btn")).toBeDisabled();
  });
});

describe("EditFolderModal — error state", () => {
  it("test_edit_folder_modal_rejected_submit_shows_an_alert_and_stays_open", async () => {
    const user = userEvent.setup();
    const onOpenChange = vi.fn();
    const onEditFolder = vi.fn().mockRejectedValue(new Error("No se pudo actualizar el enlace."));
    renderModal({ onOpenChange, onEditFolder });

    await user.click(screen.getByTestId("edit-folder-modal-submit-btn"));

    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent("No se pudo actualizar el enlace.");
    expect(onOpenChange).not.toHaveBeenCalledWith(false);
  });
});
