/**
 * DeactivateUserModal.test.tsx — Strict TDD (RED first).
 *
 * Figma migration ledger D.6 ("Desactivar usuario - modal", frame 943:23591 — the last
 * item of batch D). See components/organisms/DeactivateUserModal.tsx for the documented
 * closed/open/submitting/error state contract and the success-vs-destructive rationale.
 */

import { describe, it, expect, vi } from "vitest";
import { render, screen, within, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { DeactivateUserModal } from "@/components/organisms/DeactivateUserModal";
import type { DeactivateUserTarget } from "@/types/users";

const USER: DeactivateUserTarget = {
  id: "user-1",
  email: "sofia.ramirez@tekiio.com",
};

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

describe("DeactivateUserModal — visibility", () => {
  it("test_deactivate_user_modal_renders_nothing_when_closed", () => {
    render(<DeactivateUserModal open={false} onOpenChange={vi.fn()} user={USER} />);
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
  });

  it("test_deactivate_user_modal_renders_the_figma_title_when_open", () => {
    render(<DeactivateUserModal open onOpenChange={vi.fn()} user={USER} />);
    const dialog = screen.getByRole("dialog");
    expect(within(dialog).getByText("Desactivar usuario")).toBeInTheDocument();
  });
});

describe("DeactivateUserModal — open state", () => {
  it("test_deactivate_user_modal_shows_the_confirmation_copy_with_the_users_email_interpolated", () => {
    render(<DeactivateUserModal open onOpenChange={vi.fn()} user={USER} />);

    expect(
      screen.getByText(
        "Al desactivar al usuario sofia.ramirez@tekiio.com éste perderá el acceso a la plataforma de forma inmediata."
      )
    ).toBeInTheDocument();
  });

  it("test_deactivate_user_modal_confirm_is_enabled_and_not_busy_when_freshly_opened", () => {
    render(<DeactivateUserModal open onOpenChange={vi.fn()} user={USER} />);

    const confirmBtn = screen.getByTestId("deactivate-user-modal-submit-btn");
    expect(confirmBtn).not.toBeDisabled();
    expect(confirmBtn).toHaveAttribute("aria-busy", "false");
    expect(confirmBtn).toHaveTextContent("Confirmar");
  });
});

describe("DeactivateUserModal — submitting state", () => {
  it("test_deactivate_user_modal_confirm_shows_pending_ui_and_disables_cancelar", async () => {
    const user = userEvent.setup();
    const { promise, resolve } = deferred<void>();
    const onDeactivateUser = vi.fn().mockReturnValue(promise);
    render(
      <DeactivateUserModal
        open
        onOpenChange={vi.fn()}
        user={USER}
        onDeactivateUser={onDeactivateUser}
      />
    );

    await user.click(screen.getByTestId("deactivate-user-modal-submit-btn"));

    const confirmBtn = screen.getByTestId("deactivate-user-modal-submit-btn");
    expect(confirmBtn).toBeDisabled();
    expect(confirmBtn).toHaveAttribute("aria-busy", "true");
    expect(confirmBtn).toHaveTextContent("Confirmando...");
    expect(screen.getByRole("button", { name: /cancelar/i })).toBeDisabled();

    resolve();
    await waitFor(() => expect(confirmBtn).not.toBeDisabled());
  });

  it("test_deactivate_user_modal_confirm_calls_on_deactivate_user_with_the_user_id", async () => {
    const user = userEvent.setup();
    const onDeactivateUser = vi.fn().mockResolvedValue(undefined);
    render(
      <DeactivateUserModal
        open
        onOpenChange={vi.fn()}
        user={USER}
        onDeactivateUser={onDeactivateUser}
      />
    );

    await user.click(screen.getByTestId("deactivate-user-modal-submit-btn"));

    await waitFor(() => expect(onDeactivateUser).toHaveBeenCalledWith("user-1"));
  });
});

describe("DeactivateUserModal — success closes the modal", () => {
  it("test_deactivate_user_modal_resolved_confirm_calls_on_open_change_false", async () => {
    const user = userEvent.setup();
    const onOpenChange = vi.fn();
    const onDeactivateUser = vi.fn().mockResolvedValue(undefined);
    render(
      <DeactivateUserModal
        open
        onOpenChange={onOpenChange}
        user={USER}
        onDeactivateUser={onDeactivateUser}
      />
    );

    await user.click(screen.getByTestId("deactivate-user-modal-submit-btn"));

    await waitFor(() => expect(onOpenChange).toHaveBeenCalledWith(false));
  });
});

describe("DeactivateUserModal — error state", () => {
  it("test_deactivate_user_modal_rejected_confirm_shows_an_alert_and_stays_open", async () => {
    const user = userEvent.setup();
    const onOpenChange = vi.fn();
    const { promise, reject } = deferred<void>();
    const onDeactivateUser = vi.fn().mockReturnValue(promise);
    render(
      <DeactivateUserModal
        open
        onOpenChange={onOpenChange}
        user={USER}
        onDeactivateUser={onDeactivateUser}
      />
    );

    await user.click(screen.getByTestId("deactivate-user-modal-submit-btn"));
    reject(new Error("No se pudo desactivar al usuario custom"));

    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent("No se pudo desactivar al usuario custom");
    expect(onOpenChange).not.toHaveBeenCalledWith(false);
    expect(screen.getByTestId("deactivate-user-modal-submit-btn")).not.toBeDisabled();
    expect(screen.getByRole("button", { name: /cancelar/i })).not.toBeDisabled();
  });

  it("test_deactivate_user_modal_rejection_without_an_error_instance_falls_back_to_a_generic_message", async () => {
    const user = userEvent.setup();
    const onDeactivateUser = vi.fn().mockRejectedValue("network down");
    render(
      <DeactivateUserModal
        open
        onOpenChange={vi.fn()}
        user={USER}
        onDeactivateUser={onDeactivateUser}
      />
    );

    await user.click(screen.getByTestId("deactivate-user-modal-submit-btn"));

    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent("No se pudo desactivar al usuario. Intentá de nuevo.");
  });
});

describe("DeactivateUserModal — Cancelar", () => {
  it("test_deactivate_user_modal_cancelar_calls_on_open_change_false_without_deactivating", async () => {
    const user = userEvent.setup();
    const onOpenChange = vi.fn();
    const onDeactivateUser = vi.fn();
    render(
      <DeactivateUserModal
        open
        onOpenChange={onOpenChange}
        user={USER}
        onDeactivateUser={onDeactivateUser}
      />
    );

    await user.click(screen.getByRole("button", { name: /cancelar/i }));

    expect(onOpenChange).toHaveBeenCalledWith(false);
    expect(onDeactivateUser).not.toHaveBeenCalled();
  });
});

describe("DeactivateUserModal — reopening resets a previous error", () => {
  it("test_deactivate_user_modal_reopen_clears_a_previous_error", async () => {
    const user = userEvent.setup();
    const onDeactivateUser = vi.fn().mockRejectedValue(new Error("boom"));
    const { rerender } = render(
      <DeactivateUserModal
        open
        onOpenChange={vi.fn()}
        user={USER}
        onDeactivateUser={onDeactivateUser}
      />
    );

    await user.click(screen.getByTestId("deactivate-user-modal-submit-btn"));
    await screen.findByRole("alert");

    rerender(
      <DeactivateUserModal
        open={false}
        onOpenChange={vi.fn()}
        user={USER}
        onDeactivateUser={onDeactivateUser}
      />
    );
    rerender(
      <DeactivateUserModal
        open
        onOpenChange={vi.fn()}
        user={USER}
        onDeactivateUser={onDeactivateUser}
      />
    );

    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
  });
});

describe("DeactivateUserModal — default onDeactivateUser (runtime harness, no injected mock)", () => {
  it("test_deactivate_user_modal_default_on_deactivate_user_resolves_and_closes_the_modal", async () => {
    const user = userEvent.setup();
    const onOpenChange = vi.fn();
    render(<DeactivateUserModal open onOpenChange={onOpenChange} user={USER} />);

    await user.click(screen.getByTestId("deactivate-user-modal-submit-btn"));

    await waitFor(() => expect(onOpenChange).toHaveBeenCalledWith(false));
  });
});
