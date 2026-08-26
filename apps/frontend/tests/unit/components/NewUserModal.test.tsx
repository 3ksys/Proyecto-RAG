/**
 * NewUserModal.test.tsx — Strict TDD (RED first).
 *
 * Figma migration ledger D.3 ("Nuevo usuario - modal", frame 943:23543). See
 * components/organisms/NewUserModal.tsx for the documented state contract
 * (pristine/dirty/submitting/error) and the real `POST /users` wiring.
 *
 * CORRECTION (identity-authz-and-areas, task 5.9): the "Nombre" field and the
 * "Activo" switch are REMOVED — `POST /users`'s `CreateUserRequest` accepts
 * ONLY `{email, role}` (`types/api.ts`'s own docstring: `display_name` is
 * derived server-side, a created user is always `status: "pending"`). Submit
 * is now gated on both fields being filled — an empty/no-role submission to
 * the real endpoint would just be a wasted round trip to a guaranteed 422.
 */

import { describe, it, expect, vi } from "vitest";
import { render, screen, within, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { NewUserModal } from "@/components/organisms/NewUserModal";

/** A promise the test controls the resolution/rejection of, so the "submitting" state
 * can be observed deterministically without fake timers. */
function deferred<T>() {
  let resolve!: (value: T) => void;
  let reject!: (reason?: unknown) => void;
  const promise = new Promise<T>((res, rej) => {
    resolve = res;
    reject = rej;
  });
  return { promise, resolve, reject };
}

describe("NewUserModal — visibility", () => {
  it("test_new_user_modal_renders_nothing_when_closed", () => {
    render(<NewUserModal open={false} onOpenChange={vi.fn()} />);
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
  });

  it("test_new_user_modal_renders_the_figma_title_when_open", () => {
    render(<NewUserModal open onOpenChange={vi.fn()} />);
    const dialog = screen.getByRole("dialog");
    expect(within(dialog).getByText("Nuevo usuario")).toBeInTheDocument();
  });
});

describe("NewUserModal — pristine state", () => {
  it("test_new_user_modal_pristine_email_is_empty_and_role_unselected", () => {
    render(<NewUserModal open onOpenChange={vi.fn()} />);

    expect(screen.getByLabelText("Email")).toHaveValue("");
    expect(screen.getByRole("combobox", { name: "Rol" })).toHaveValue("");
  });

  it("test_new_user_modal_renders_the_pending_until_first_login_note: the UI must not imply the account is ready to use", () => {
    render(<NewUserModal open onOpenChange={vi.fn()} />);

    expect(
      screen.getByText(/se crea como pendiente/i)
    ).toBeInTheDocument();
  });

  it("test_new_user_modal_no_longer_renders_a_nombre_field_or_an_activo_switch", () => {
    render(<NewUserModal open onOpenChange={vi.fn()} />);

    expect(screen.queryByLabelText("Nombre")).not.toBeInTheDocument();
    expect(screen.queryByRole("switch", { name: "Activo" })).not.toBeInTheDocument();
  });

  it("test_new_user_modal_submit_is_disabled_with_no_fields_filled", () => {
    render(<NewUserModal open onOpenChange={vi.fn()} />);

    expect(screen.getByTestId("new-user-modal-submit-btn")).toBeDisabled();
  });
});

describe("NewUserModal — dirty state (fields edited)", () => {
  it("test_new_user_modal_typing_updates_email", async () => {
    const user = userEvent.setup();
    render(<NewUserModal open onOpenChange={vi.fn()} />);

    await user.type(screen.getByLabelText("Email"), "ana.perez@tekiio.com");

    expect(screen.getByLabelText("Email")).toHaveValue("ana.perez@tekiio.com");
  });

  it("test_new_user_modal_selecting_a_role_updates_the_select", async () => {
    const user = userEvent.setup();
    render(<NewUserModal open onOpenChange={vi.fn()} />);

    await user.selectOptions(screen.getByRole("combobox", { name: "Rol" }), "qa");

    expect(screen.getByRole("combobox", { name: "Rol" })).toHaveValue("qa");
  });

  it("test_new_user_modal_submit_stays_disabled_with_only_email_filled", async () => {
    const user = userEvent.setup();
    render(<NewUserModal open onOpenChange={vi.fn()} />);

    await user.type(screen.getByLabelText("Email"), "ana.perez@tekiio.com");

    expect(screen.getByTestId("new-user-modal-submit-btn")).toBeDisabled();
  });

  it("test_new_user_modal_submit_enables_once_email_and_role_are_both_filled", async () => {
    const user = userEvent.setup();
    render(<NewUserModal open onOpenChange={vi.fn()} />);

    await user.type(screen.getByLabelText("Email"), "ana.perez@tekiio.com");
    await user.selectOptions(screen.getByRole("combobox", { name: "Rol" }), "qa");

    expect(screen.getByTestId("new-user-modal-submit-btn")).not.toBeDisabled();
  });
});

describe("NewUserModal — submitting state", () => {
  it("test_new_user_modal_submit_shows_pending_ui_and_disables_cancelar", async () => {
    const user = userEvent.setup();
    const { promise, resolve } = deferred<void>();
    const onCreateUser = vi.fn().mockReturnValue(promise);
    render(<NewUserModal open onOpenChange={vi.fn()} onCreateUser={onCreateUser} />);

    await user.type(screen.getByLabelText("Email"), "ana.perez@tekiio.com");
    await user.selectOptions(screen.getByRole("combobox", { name: "Rol" }), "qa");
    await user.click(screen.getByTestId("new-user-modal-submit-btn"));

    const submitBtn = screen.getByTestId("new-user-modal-submit-btn");
    expect(submitBtn).toBeDisabled();
    expect(submitBtn).toHaveAttribute("aria-busy", "true");
    expect(submitBtn).toHaveTextContent("Enviando...");
    expect(screen.getByRole("button", { name: /cancelar/i })).toBeDisabled();

    resolve();
    await waitFor(() => expect(submitBtn).not.toBeDisabled());
  });

  it("test_new_user_modal_submit_calls_on_create_user_with_exactly_email_and_role", async () => {
    const user = userEvent.setup();
    const onCreateUser = vi.fn().mockResolvedValue(undefined);
    render(<NewUserModal open onOpenChange={vi.fn()} onCreateUser={onCreateUser} />);

    await user.type(screen.getByLabelText("Email"), "ana.perez@tekiio.com");
    await user.selectOptions(screen.getByRole("combobox", { name: "Rol" }), "qa");
    await user.click(screen.getByTestId("new-user-modal-submit-btn"));

    await waitFor(() =>
      expect(onCreateUser).toHaveBeenCalledWith({
        email: "ana.perez@tekiio.com",
        role: "qa",
      })
    );
  });
});

describe("NewUserModal — success closes the modal", () => {
  it("test_new_user_modal_resolved_submit_calls_on_open_change_false", async () => {
    const user = userEvent.setup();
    const onOpenChange = vi.fn();
    const onCreateUser = vi.fn().mockResolvedValue(undefined);
    render(<NewUserModal open onOpenChange={onOpenChange} onCreateUser={onCreateUser} />);

    await user.type(screen.getByLabelText("Email"), "ana.perez@tekiio.com");
    await user.selectOptions(screen.getByRole("combobox", { name: "Rol" }), "qa");
    await user.click(screen.getByTestId("new-user-modal-submit-btn"));

    await waitFor(() => expect(onOpenChange).toHaveBeenCalledWith(false));
  });
});

describe("NewUserModal — error state", () => {
  it("test_new_user_modal_rejected_submit_shows_an_alert_and_stays_open", async () => {
    const user = userEvent.setup();
    const onOpenChange = vi.fn();
    const { promise, reject } = deferred<void>();
    const onCreateUser = vi.fn().mockReturnValue(promise);
    render(<NewUserModal open onOpenChange={onOpenChange} onCreateUser={onCreateUser} />);

    await user.type(screen.getByLabelText("Email"), "ana.perez@tekiio.com");
    await user.selectOptions(screen.getByRole("combobox", { name: "Rol" }), "qa");
    await user.click(screen.getByTestId("new-user-modal-submit-btn"));
    reject(new Error("Ya existe un usuario con ese email."));

    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent("Ya existe un usuario con ese email.");
    expect(onOpenChange).not.toHaveBeenCalledWith(false);
    expect(screen.getByTestId("new-user-modal-submit-btn")).not.toBeDisabled();
    expect(screen.getByRole("button", { name: /cancelar/i })).not.toBeDisabled();
  });

  it("test_new_user_modal_rejection_without_an_error_instance_falls_back_to_a_generic_message", async () => {
    const user = userEvent.setup();
    const onCreateUser = vi.fn().mockRejectedValue("network down");
    render(<NewUserModal open onOpenChange={vi.fn()} onCreateUser={onCreateUser} />);

    await user.type(screen.getByLabelText("Email"), "ana.perez@tekiio.com");
    await user.selectOptions(screen.getByRole("combobox", { name: "Rol" }), "qa");
    await user.click(screen.getByTestId("new-user-modal-submit-btn"));

    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent("No se pudo crear el usuario. Intentá de nuevo.");
  });
});

describe("NewUserModal — Cancelar", () => {
  it("test_new_user_modal_cancelar_calls_on_open_change_false_without_submitting", async () => {
    const user = userEvent.setup();
    const onOpenChange = vi.fn();
    const onCreateUser = vi.fn();
    render(<NewUserModal open onOpenChange={onOpenChange} onCreateUser={onCreateUser} />);

    await user.click(screen.getByRole("button", { name: /cancelar/i }));

    expect(onOpenChange).toHaveBeenCalledWith(false);
    expect(onCreateUser).not.toHaveBeenCalled();
  });
});

describe("NewUserModal — reopening resets to pristine", () => {
  it("test_new_user_modal_reopen_clears_a_previous_error_and_typed_values", async () => {
    const user = userEvent.setup();
    const onCreateUser = vi.fn().mockRejectedValue(new Error("boom"));
    const { rerender } = render(
      <NewUserModal open onOpenChange={vi.fn()} onCreateUser={onCreateUser} />
    );

    await user.type(screen.getByLabelText("Email"), "ana.perez@tekiio.com");
    await user.selectOptions(screen.getByRole("combobox", { name: "Rol" }), "qa");
    await user.click(screen.getByTestId("new-user-modal-submit-btn"));
    await screen.findByRole("alert");

    rerender(<NewUserModal open={false} onOpenChange={vi.fn()} onCreateUser={onCreateUser} />);
    rerender(<NewUserModal open onOpenChange={vi.fn()} onCreateUser={onCreateUser} />);

    expect(screen.getByLabelText("Email")).toHaveValue("");
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
  });
});

describe("NewUserModal — default onCreateUser (runtime harness, no injected mock)", () => {
  it("test_new_user_modal_default_on_create_user_resolves_and_closes_the_modal", async () => {
    const user = userEvent.setup();
    const onOpenChange = vi.fn();
    render(<NewUserModal open onOpenChange={onOpenChange} />);

    await user.type(screen.getByLabelText("Email"), "ana.perez@tekiio.com");
    await user.selectOptions(screen.getByRole("combobox", { name: "Rol" }), "qa");
    await user.click(screen.getByTestId("new-user-modal-submit-btn"));

    await waitFor(() => expect(onOpenChange).toHaveBeenCalledWith(false));
  });
});
