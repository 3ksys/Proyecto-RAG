/**
 * EditUserModal.test.tsx — Strict TDD (RED first).
 *
 * Figma migration ledger D.4 (pristine, frame 943:23559) + D.5 (dirty, frame
 * 943:23575) — "Editar usuario". See components/organisms/EditUserModal.tsx for the
 * documented pristine/dirty contract and the frame-name correction.
 */

import { describe, it, expect, vi } from "vitest";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { EditUserModal } from "@/components/organisms/EditUserModal";
import type { EditableUserFields } from "@/types/users";

const USER: EditableUserFields = {
  id: "user-1",
  name: "Sofía Ramírez",
  email: "sofia.ramirez@tekiio.com",
  role: "org_admin",
  active: true,
};

function deferred<T>() {
  let resolve!: (value: T) => void;
  let reject!: (reason?: unknown) => void;
  const promise = new Promise<T>((res, rej) => {
    resolve = res;
    reject = rej;
  });
  return { promise, resolve, reject };
}

describe("EditUserModal — visibility", () => {
  it("test_edit_user_modal_renders_nothing_when_closed", () => {
    render(<EditUserModal open={false} onOpenChange={vi.fn()} initialValues={USER} />);
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
  });

  it("test_edit_user_modal_renders_the_verified_title_not_the_stale_frame_name", () => {
    render(<EditUserModal open onOpenChange={vi.fn()} initialValues={USER} />);
    const dialog = screen.getByRole("dialog");
    expect(within(dialog).getByText("Editar usuario")).toBeInTheDocument();
  });
});

describe("EditUserModal — pristine state (ledger D.4)", () => {
  it("test_edit_user_modal_pristine_prefills_nombre_rol_and_switch", () => {
    render(<EditUserModal open onOpenChange={vi.fn()} initialValues={USER} />);

    expect(screen.getByLabelText("Nombre")).toHaveValue("Sofía Ramírez");
    expect(screen.getByRole("combobox", { name: "Rol" })).toHaveValue("org_admin");
    expect(screen.getByRole("switch", { name: "Activo" })).toHaveAttribute(
      "aria-checked",
      "true"
    );
  });

  it("test_edit_user_modal_email_is_disabled_and_shows_the_real_value_not_a_placeholder", () => {
    render(<EditUserModal open onOpenChange={vi.fn()} initialValues={USER} />);

    const email = screen.getByLabelText("Email");
    expect(email).toBeDisabled();
    expect(email).toHaveValue("sofia.ramirez@tekiio.com");
  });

  it("test_edit_user_modal_pristine_guardar_cambios_is_disabled_and_grey_not_green", () => {
    render(<EditUserModal open onOpenChange={vi.fn()} initialValues={USER} />);

    const saveBtn = screen.getByTestId("edit-user-modal-submit-btn");
    expect(saveBtn).toBeDisabled();
    expect(saveBtn.className).toContain("bg-muted");
    expect(saveBtn.className).not.toContain("bg-success");
  });
});

describe("EditUserModal — dirty state (ledger D.5)", () => {
  it("test_edit_user_modal_toggling_the_switch_enables_guardar_cambios_and_turns_it_green", async () => {
    const user = userEvent.setup();
    render(<EditUserModal open onOpenChange={vi.fn()} initialValues={USER} />);

    await user.click(screen.getByRole("switch", { name: "Activo" }));

    expect(screen.getByRole("switch", { name: "Activo" })).toHaveAttribute(
      "aria-checked",
      "false"
    );
    const saveBtn = screen.getByTestId("edit-user-modal-submit-btn");
    expect(saveBtn).not.toBeDisabled();
    expect(saveBtn.className).toContain("bg-success");
    expect(saveBtn.className).not.toContain("bg-muted");
  });

  it("test_edit_user_modal_toggling_back_to_the_original_value_re_disables_guardar_cambios", async () => {
    const user = userEvent.setup();
    render(<EditUserModal open onOpenChange={vi.fn()} initialValues={USER} />);

    const switchControl = screen.getByRole("switch", { name: "Activo" });
    await user.click(switchControl); // OFF -> dirty
    await user.click(switchControl); // back ON -> pristine again

    expect(screen.getByTestId("edit-user-modal-submit-btn")).toBeDisabled();
  });

  it("test_edit_user_modal_changing_nombre_enables_guardar_cambios", async () => {
    const user = userEvent.setup();
    render(<EditUserModal open onOpenChange={vi.fn()} initialValues={USER} />);

    await user.clear(screen.getByLabelText("Nombre"));
    await user.type(screen.getByLabelText("Nombre"), "Otro Nombre");

    expect(screen.getByTestId("edit-user-modal-submit-btn")).not.toBeDisabled();
  });

  it("test_edit_user_modal_changing_rol_enables_guardar_cambios", async () => {
    const user = userEvent.setup();
    render(<EditUserModal open onOpenChange={vi.fn()} initialValues={USER} />);

    await user.selectOptions(screen.getByRole("combobox", { name: "Rol" }), "qa");

    expect(screen.getByTestId("edit-user-modal-submit-btn")).not.toBeDisabled();
  });
});

describe("EditUserModal — submitting state", () => {
  it("test_edit_user_modal_submit_shows_pending_ui_and_disables_cancelar", async () => {
    const user = userEvent.setup();
    const { promise, resolve } = deferred<void>();
    const onSaveUser = vi.fn().mockReturnValue(promise);
    render(
      <EditUserModal open onOpenChange={vi.fn()} initialValues={USER} onSaveUser={onSaveUser} />
    );

    await user.click(screen.getByRole("switch", { name: "Activo" }));
    await user.click(screen.getByTestId("edit-user-modal-submit-btn"));

    const saveBtn = screen.getByTestId("edit-user-modal-submit-btn");
    expect(saveBtn).toBeDisabled();
    expect(saveBtn).toHaveAttribute("aria-busy", "true");
    expect(saveBtn).toHaveTextContent("Guardando...");
    expect(screen.getByRole("button", { name: /cancelar/i })).toBeDisabled();

    resolve();
    await waitFor(() => expect(saveBtn).not.toBeDisabled());
  });

  it("test_edit_user_modal_submit_calls_on_save_user_with_the_user_id_and_changed_fields", async () => {
    const user = userEvent.setup();
    const onSaveUser = vi.fn().mockResolvedValue(undefined);
    render(
      <EditUserModal open onOpenChange={vi.fn()} initialValues={USER} onSaveUser={onSaveUser} />
    );

    await user.click(screen.getByRole("switch", { name: "Activo" }));
    await user.click(screen.getByTestId("edit-user-modal-submit-btn"));

    await waitFor(() =>
      expect(onSaveUser).toHaveBeenCalledWith("user-1", {
        name: "Sofía Ramírez",
        role: "org_admin",
        active: false,
      })
    );
  });
});

describe("EditUserModal — success closes the modal", () => {
  it("test_edit_user_modal_resolved_submit_calls_on_open_change_false", async () => {
    const user = userEvent.setup();
    const onOpenChange = vi.fn();
    const onSaveUser = vi.fn().mockResolvedValue(undefined);
    render(
      <EditUserModal
        open
        onOpenChange={onOpenChange}
        initialValues={USER}
        onSaveUser={onSaveUser}
      />
    );

    await user.click(screen.getByRole("switch", { name: "Activo" }));
    await user.click(screen.getByTestId("edit-user-modal-submit-btn"));

    await waitFor(() => expect(onOpenChange).toHaveBeenCalledWith(false));
  });
});

describe("EditUserModal — error state", () => {
  it("test_edit_user_modal_rejected_submit_shows_an_alert_and_stays_open", async () => {
    const user = userEvent.setup();
    const onOpenChange = vi.fn();
    const { promise, reject } = deferred<void>();
    const onSaveUser = vi.fn().mockReturnValue(promise);
    render(
      <EditUserModal
        open
        onOpenChange={onOpenChange}
        initialValues={USER}
        onSaveUser={onSaveUser}
      />
    );

    await user.click(screen.getByRole("switch", { name: "Activo" }));
    await user.click(screen.getByTestId("edit-user-modal-submit-btn"));
    reject(new Error("No se pudieron guardar los cambios custom"));

    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent("No se pudieron guardar los cambios custom");
    expect(onOpenChange).not.toHaveBeenCalledWith(false);
    expect(screen.getByTestId("edit-user-modal-submit-btn")).not.toBeDisabled();
  });

  it("test_edit_user_modal_rejection_without_an_error_instance_falls_back_to_a_generic_message", async () => {
    const user = userEvent.setup();
    const onSaveUser = vi.fn().mockRejectedValue("network down");
    render(
      <EditUserModal open onOpenChange={vi.fn()} initialValues={USER} onSaveUser={onSaveUser} />
    );

    await user.click(screen.getByRole("switch", { name: "Activo" }));
    await user.click(screen.getByTestId("edit-user-modal-submit-btn"));

    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent("No se pudieron guardar los cambios. Intentá de nuevo.");
  });
});

describe("EditUserModal — Cancelar", () => {
  it("test_edit_user_modal_cancelar_calls_on_open_change_false_without_saving", async () => {
    const user = userEvent.setup();
    const onOpenChange = vi.fn();
    const onSaveUser = vi.fn();
    render(
      <EditUserModal
        open
        onOpenChange={onOpenChange}
        initialValues={USER}
        onSaveUser={onSaveUser}
      />
    );

    await user.click(screen.getByRole("button", { name: /cancelar/i }));

    expect(onOpenChange).toHaveBeenCalledWith(false);
    expect(onSaveUser).not.toHaveBeenCalled();
  });

  it("test_edit_user_modal_submit_handler_itself_guards_pristine_even_if_the_disabled_button_is_forced_clickable", async () => {
    const onSaveUser = vi.fn();
    render(
      <EditUserModal open onOpenChange={vi.fn()} initialValues={USER} onSaveUser={onSaveUser} />
    );

    // The button is disabled while pristine, so a normal click cannot reach it. This
    // forces the DOM attribute off to prove handleSubmit's OWN `if (!dirty) return`
    // guard is load-bearing — not just the button's `disabled` attribute.
    const saveBtn = screen.getByTestId("edit-user-modal-submit-btn");
    saveBtn.removeAttribute("disabled");
    const user = userEvent.setup();
    await user.click(saveBtn);

    expect(onSaveUser).not.toHaveBeenCalled();
  });
});

describe("EditUserModal — default onSaveUser (runtime harness, no injected mock)", () => {
  it("test_edit_user_modal_default_on_save_user_resolves_and_closes_the_modal", async () => {
    const user = userEvent.setup();
    const onOpenChange = vi.fn();
    render(<EditUserModal open onOpenChange={onOpenChange} initialValues={USER} />);

    await user.click(screen.getByRole("switch", { name: "Activo" }));
    await user.click(screen.getByTestId("edit-user-modal-submit-btn"));

    await waitFor(() => expect(onOpenChange).toHaveBeenCalledWith(false));
  });
});
