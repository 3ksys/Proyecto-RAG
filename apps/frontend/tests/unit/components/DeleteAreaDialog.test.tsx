/**
 * DeleteAreaDialog.test.tsx — Strict TDD (RED first). areas-eliminar-y-ordenar, unidad F3.
 *
 * El diálogo es puro y controlado (hermano de `DeletePersonalProjectDialog`):
 * no pide nada al servidor, sólo avisa `onConfirm`/`onOpenChange`. El motivo del
 * rechazo le llega ya resuelto como `errorMessage`.
 *
 * Spec: areas-folders-levels §el-detalle-de-area-permite-eliminarla-y-explica-el-rechazo.
 */

import { describe, it, expect, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { DeleteAreaDialog } from "@/components/molecules/DeleteAreaDialog";
import type { DeleteAreaDialogProps } from "@/components/molecules/DeleteAreaDialog";

function renderDialog(overrides?: Partial<DeleteAreaDialogProps>) {
  const props: DeleteAreaDialogProps = {
    open: true,
    areaName: "Ventas",
    hasSubareas: false,
    onConfirm: vi.fn(),
    onOpenChange: vi.fn(),
    isPending: false,
    errorMessage: null,
    ...overrides,
  };
  render(<DeleteAreaDialog {...props} />);
  return props;
}

describe("DeleteAreaDialog", () => {
  it("test_delete_area_dialog_names_the_area_and_says_it_is_irreversible", () => {
    renderDialog();
    expect(screen.getByRole("dialog")).toHaveTextContent('¿Eliminar el área "Ventas"?');
    expect(screen.getByRole("dialog")).toHaveTextContent(/no se puede deshacer/i);
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
  });

  it("test_delete_area_dialog_warns_that_access_configuration_is_deleted_too", () => {
    // areas-accesos-no-bloquean-borrado: los accesos ya no bloquean, se borran
    // con el área — los de sus Niveles Y los que Niveles de OTRAS áreas tenían
    // sobre ésta. Lo segundo es configuración ajena: el texto MUST decirlo.
    renderDialog();
    const dialog = screen.getByRole("dialog");
    expect(dialog).toHaveTextContent(/accesos configurados de sus niveles/i);
    expect(dialog).toHaveTextContent(/niveles de otras áreas tenían sobre esta área/i);
  });

  it("test_delete_area_dialog_mentions_subareas_only_when_there_are_some", () => {
    const { unmount } = render(
      <DeleteAreaDialog
        open
        areaName="Ventas"
        hasSubareas
        onConfirm={vi.fn()}
        onOpenChange={vi.fn()}
        isPending={false}
        errorMessage={null}
      />
    );
    expect(screen.getByRole("dialog")).toHaveTextContent(/subáreas sin usuarios también se eliminan/i);
    unmount();

    renderDialog({ hasSubareas: false });
    expect(screen.getByRole("dialog")).not.toHaveTextContent(/subáreas/i);
  });

  it("test_delete_area_dialog_does_not_confirm_without_the_click", async () => {
    const user = userEvent.setup();
    const props = renderDialog();

    await user.click(screen.getByRole("button", { name: /^cancelar$/i }));

    expect(props.onConfirm).not.toHaveBeenCalled();
    expect(props.onOpenChange).toHaveBeenCalledWith(false);
  });

  it("test_delete_area_dialog_confirm_calls_on_confirm", async () => {
    const user = userEvent.setup();
    const props = renderDialog();

    const confirm = screen.getByRole("button", { name: /^eliminar área$/i });
    expect(confirm.className).toMatch(/bg-destructive/);
    await user.click(confirm);

    expect(props.onConfirm).toHaveBeenCalledTimes(1);
  });

  it("test_delete_area_dialog_shows_the_reason_and_stays_open", () => {
    const reason = "No se puede eliminar: el área tiene una carpeta vinculada con Google Drive.";
    const props = renderDialog({ errorMessage: reason });

    expect(screen.getByRole("alert")).toHaveTextContent(reason);
    expect(screen.getByRole("dialog")).toBeInTheDocument();
    expect(props.onOpenChange).not.toHaveBeenCalled();
    // Se puede reintentar: el error no deshabilita el botón.
    expect(screen.getByRole("button", { name: /^eliminar área$/i })).toBeEnabled();
  });

  it("test_delete_area_dialog_pending_blocks_closing_and_confirming", async () => {
    const user = userEvent.setup();
    const props = renderDialog({ isPending: true });

    expect(screen.getByRole("button", { name: /eliminando/i })).toBeDisabled();
    expect(screen.getByRole("button", { name: /^cancelar$/i })).toBeDisabled();
    expect(screen.getByRole("button", { name: /close/i })).toBeDisabled();

    await user.keyboard("{Escape}");

    expect(props.onOpenChange).not.toHaveBeenCalled();
    expect(props.onConfirm).not.toHaveBeenCalled();
  });
});
