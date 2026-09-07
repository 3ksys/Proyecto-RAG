/**
 * NewAreaModal.test.tsx — Strict TDD (RED first). PR6-A-FE, unidad A-FE.3.
 *
 * Figma frame `2413:35220` — OJO: está mal nombrado "nuevo proyecto - modal"
 * en Figma; el contenido (un único campo, el nombre del Área) es lo
 * normativo, no el nombre del frame (tasks.md, cluster PR6-A-FE).
 *
 * `POST /areas` acepta ÚNICAMENTE `{name}` (UC-A1, api-endpoints
 * §post-areas-crea-area-con-tres-carpetas-y-tres-niveles): el Área nace con
 * sus 3 carpetas sin vincular y sus 3 Niveles, en el servidor — este modal no
 * arma ni pide ninguna otra cosa.
 *
 * Shell reutilizado: `FormModalShell` (mismo patrón que `NewUserModal.tsx`).
 */

import { describe, it, expect, vi } from "vitest";
import { render, screen, within, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { NewAreaModal } from "@/components/organisms/NewAreaModal";

function deferred<T>() {
  let resolve!: (value: T) => void;
  let reject!: (reason?: unknown) => void;
  const promise = new Promise<T>((res, rej) => {
    resolve = res;
    reject = rej;
  });
  return { promise, resolve, reject };
}

function renderModal(overrides: Partial<Parameters<typeof NewAreaModal>[0]> = {}) {
  const props = {
    open: true,
    onOpenChange: vi.fn(),
    ...overrides,
  };
  return { ...render(<NewAreaModal {...props} />), props };
}

describe("NewAreaModal — visibility", () => {
  it("test_new_area_modal_renders_nothing_when_closed", () => {
    renderModal({ open: false });
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
  });

  it("test_new_area_modal_renders_the_figma_title_when_open", () => {
    renderModal();
    const dialog = screen.getByRole("dialog");
    expect(within(dialog).getByText("Nueva área")).toBeInTheDocument();
  });
});

describe("NewAreaModal — pristine state", () => {
  it("test_new_area_modal_pristine_name_field_is_empty_and_submit_disabled", () => {
    renderModal();
    expect(screen.getByLabelText("Nombre")).toHaveValue("");
    expect(screen.getByTestId("new-area-modal-submit-btn")).toBeDisabled();
  });

  it("test_new_area_modal_submit_enables_once_a_name_is_typed", async () => {
    const user = userEvent.setup();
    renderModal();

    await user.type(screen.getByLabelText("Nombre"), "Tecnología");

    expect(screen.getByTestId("new-area-modal-submit-btn")).toBeEnabled();
  });

  it("test_new_area_modal_submit_stays_disabled_with_only_whitespace", async () => {
    const user = userEvent.setup();
    renderModal();

    await user.type(screen.getByLabelText("Nombre"), "   ");

    expect(screen.getByTestId("new-area-modal-submit-btn")).toBeDisabled();
  });
});

describe("NewAreaModal — submits name and closes on success", () => {
  it("test_new_area_modal_submits_name_and_closes_on_success", async () => {
    const user = userEvent.setup();
    const onOpenChange = vi.fn();
    const onCreateArea = vi.fn().mockResolvedValue(undefined);
    renderModal({ onOpenChange, onCreateArea });

    await user.type(screen.getByLabelText("Nombre"), "Tecnología");
    await user.click(screen.getByTestId("new-area-modal-submit-btn"));

    await waitFor(() => expect(onCreateArea).toHaveBeenCalledWith({ name: "Tecnología" }));
    await waitFor(() => expect(onOpenChange).toHaveBeenCalledWith(false));
  });
});

describe("NewAreaModal — submitting state", () => {
  it("test_new_area_modal_submit_shows_pending_ui_and_disables_cancelar", async () => {
    const user = userEvent.setup();
    const { promise, resolve } = deferred<void>();
    const onCreateArea = vi.fn().mockReturnValue(promise);
    renderModal({ onCreateArea });

    await user.type(screen.getByLabelText("Nombre"), "Tecnología");
    await user.click(screen.getByTestId("new-area-modal-submit-btn"));

    const submitBtn = screen.getByTestId("new-area-modal-submit-btn");
    expect(submitBtn).toBeDisabled();
    expect(submitBtn).toHaveAttribute("aria-busy", "true");
    expect(screen.getByRole("button", { name: /cancelar/i })).toBeDisabled();

    resolve();
    await waitFor(() => expect(submitBtn).not.toBeDisabled());
  });
});

describe("NewAreaModal — error state (409 duplicate name)", () => {
  it("test_new_area_modal_rejected_submit_shows_an_alert_and_stays_open", async () => {
    const user = userEvent.setup();
    const onOpenChange = vi.fn();
    const onCreateArea = vi.fn().mockRejectedValue(new Error("Ya existe un área con ese nombre."));
    renderModal({ onOpenChange, onCreateArea });

    await user.type(screen.getByLabelText("Nombre"), "Tecnología");
    await user.click(screen.getByTestId("new-area-modal-submit-btn"));

    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent("Ya existe un área con ese nombre.");
    expect(onOpenChange).not.toHaveBeenCalledWith(false);
    expect(screen.getByTestId("new-area-modal-submit-btn")).not.toBeDisabled();
  });
});

describe("NewAreaModal — Cancelar", () => {
  it("test_new_area_modal_cancelar_calls_on_open_change_false_without_submitting", async () => {
    const user = userEvent.setup();
    const onOpenChange = vi.fn();
    const onCreateArea = vi.fn();
    renderModal({ onOpenChange, onCreateArea });

    await user.click(screen.getByRole("button", { name: /cancelar/i }));

    expect(onOpenChange).toHaveBeenCalledWith(false);
    expect(onCreateArea).not.toHaveBeenCalled();
  });
});

describe("NewAreaModal — reopening resets to pristine", () => {
  it("test_new_area_modal_reopen_clears_a_previous_error_and_the_typed_name", async () => {
    const user = userEvent.setup();
    const onCreateArea = vi.fn().mockRejectedValue(new Error("boom"));
    const { rerender } = render(
      <NewAreaModal open onOpenChange={vi.fn()} onCreateArea={onCreateArea} />
    );

    await user.type(screen.getByLabelText("Nombre"), "Tecnología");
    await user.click(screen.getByTestId("new-area-modal-submit-btn"));
    await screen.findByRole("alert");

    rerender(<NewAreaModal open={false} onOpenChange={vi.fn()} onCreateArea={onCreateArea} />);
    rerender(<NewAreaModal open onOpenChange={vi.fn()} onCreateArea={onCreateArea} />);

    expect(screen.getByLabelText("Nombre")).toHaveValue("");
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
  });
});
