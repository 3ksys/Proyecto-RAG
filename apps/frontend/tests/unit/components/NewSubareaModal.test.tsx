/**
 * NewSubareaModal.test.tsx — Strict TDD (RED first). PR6-A-FE, unidad A-FE.4.
 *
 * Figma frame `2413:36013` — OJO: también está mal nombrado "nuevo proyecto -
 * modal" en Figma; el contenido normativo es el nombre de la Sub-área
 * (tasks.md, cluster PR6-A-FE).
 *
 * `POST /areas/{area_id}/subareas` acepta ÚNICAMENTE `{name}` (UC-A3,
 * api-endpoints §subareas-crud-sin-impacto-de-acceso): la Sub-área es
 * informativa, sin ningún impacto de acceso. `areaId` viaja en la URL, así
 * que este modal lo recibe como prop (el Área ya está fijada por el
 * contexto — el detalle del Área — no elegida acá).
 */

import { describe, it, expect, vi } from "vitest";
import { render, screen, within, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { NewSubareaModal } from "@/components/organisms/NewSubareaModal";

function renderModal(overrides: Partial<Parameters<typeof NewSubareaModal>[0]> = {}) {
  const props = {
    open: true,
    onOpenChange: vi.fn(),
    areaId: "a-tech",
    ...overrides,
  };
  return { ...render(<NewSubareaModal {...props} />), props };
}

describe("NewSubareaModal — visibility", () => {
  it("test_new_subarea_modal_renders_nothing_when_closed", () => {
    renderModal({ open: false });
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
  });

  it("test_new_subarea_modal_renders_the_figma_title_when_open", () => {
    renderModal();
    const dialog = screen.getByRole("dialog");
    expect(within(dialog).getByText("Nueva subárea")).toBeInTheDocument();
  });
});

describe("NewSubareaModal — pristine state", () => {
  it("test_new_subarea_modal_pristine_name_field_is_empty_and_submit_disabled", () => {
    renderModal();
    expect(screen.getByLabelText("Nombre")).toHaveValue("");
    expect(screen.getByTestId("new-subarea-modal-submit-btn")).toBeDisabled();
  });
});

describe("NewSubareaModal — submits name and area_id", () => {
  it("test_new_subarea_modal_submits_name_and_area_id", async () => {
    const user = userEvent.setup();
    const onOpenChange = vi.fn();
    const onCreateSubarea = vi.fn().mockResolvedValue(undefined);
    renderModal({ onOpenChange, onCreateSubarea, areaId: "a-tech" });

    await user.type(screen.getByLabelText("Nombre"), "Infraestructura");
    await user.click(screen.getByTestId("new-subarea-modal-submit-btn"));

    await waitFor(() =>
      expect(onCreateSubarea).toHaveBeenCalledWith({
        areaId: "a-tech",
        name: "Infraestructura",
      })
    );
    await waitFor(() => expect(onOpenChange).toHaveBeenCalledWith(false));
  });
});

describe("NewSubareaModal — error state (409 duplicate name)", () => {
  it("test_new_subarea_modal_rejected_submit_shows_an_alert_and_stays_open", async () => {
    const user = userEvent.setup();
    const onOpenChange = vi.fn();
    const onCreateSubarea = vi
      .fn()
      .mockRejectedValue(new Error("Ya existe una sub-área con ese nombre."));
    renderModal({ onOpenChange, onCreateSubarea });

    await user.type(screen.getByLabelText("Nombre"), "Infraestructura");
    await user.click(screen.getByTestId("new-subarea-modal-submit-btn"));

    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent("Ya existe una sub-área con ese nombre.");
    expect(onOpenChange).not.toHaveBeenCalledWith(false);
  });
});

describe("NewSubareaModal — Cancelar", () => {
  it("test_new_subarea_modal_cancelar_calls_on_open_change_false_without_submitting", async () => {
    const user = userEvent.setup();
    const onOpenChange = vi.fn();
    const onCreateSubarea = vi.fn();
    renderModal({ onOpenChange, onCreateSubarea });

    await user.click(screen.getByRole("button", { name: /cancelar/i }));

    expect(onOpenChange).toHaveBeenCalledWith(false);
    expect(onCreateSubarea).not.toHaveBeenCalled();
  });
});
