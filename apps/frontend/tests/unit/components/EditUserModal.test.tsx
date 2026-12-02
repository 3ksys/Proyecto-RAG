/**
 * EditUserModal.test.tsx — Strict TDD (RED first).
 *
 * PR3b: EL MODAL PASA A SER "ASIGNAR ACCESO", Y LOS TRES CONTROLES ANTERIORES
 * NO TENÍAN ENDPOINT
 * ---------------------------------------------------------------------------
 * Tenía "Nombre", "Rol" y un switch "Activo". `PATCH /users/{id}` —el único
 * endpoint que escribe una fila existente— acepta **sólo** Área, Sub-área y
 * Nivel:
 *
 * - `display_name` no viaja en el cuerpo.
 * - `role` no existe: el enum se retiró.
 * - `status` tampoco: activar es del primer login, y el `UPDATE` nombra
 *   exactamente las dos columnas del sujeto de Miembro, así que el tipo de
 *   sujeto y la activación no pueden cambiar por esta vía ni por accidente.
 *
 * O sea que los tres controles eran editables en pantalla y **cero de ellos era
 * persistible**. Se reemplazan por lo único que se puede asignar.
 *
 * EL CONTRATO D.4/D.5 SOBREVIVE
 * ------------------------------
 * "Guardar cambios" se habilita cuando algo cambió respecto del sujeto
 * ORIGINAL, y el botón cambia de gris a verde. Lo que cambió es QUÉ se compara.
 *
 * UN OBJETIVO ADMINISTRADOR NO SE PUEDE ASIGNAR
 * ----------------------------------------------
 * El backend responde 422 si el objetivo es administrador: Admin y Miembro son
 * tipos mutuamente excluyentes y el CHECK haría de la escritura un 500. El modal
 * lo DICE en vez de ofrecer tres selectores que garantizan un 422.
 */

import { describe, it, expect, vi } from "vitest";
import { render, screen, within, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { EditUserModal } from "@/components/organisms/EditUserModal";
import type { Area, UserSubject } from "@/types/api";
import type { AssignSubjectTarget } from "@/types/users";

const AREAS: Area[] = [
  {
    id: "a-mkt",
    name: "Marketing",
    levels: [{ id: "l-mkt-1", level_number: 1, alias: null }],
    subareas: [],
    folders_linked_count: 0,
  },
  {
    id: "a-tech",
    name: "Tecnología",
    levels: [
      { id: "l-tech-1", level_number: 1, alias: null },
      { id: "l-tech-2", level_number: 2, alias: "Jefatura" },
    ],
    subareas: [{ id: "s-plataforma", name: "Plataforma" }],
    folders_linked_count: 0,
  },
];

const EMPTY_SUBJECT: UserSubject = {
  is_admin: false,
  area_id: null,
  area_name: null,
  subarea_id: null,
  subarea_name: null,
  level_id: null,
  level_number: null,
  level_alias: null,
};

const ASSIGNED_SUBJECT: UserSubject = {
  is_admin: false,
  area_id: "a-tech",
  area_name: "Tecnología",
  subarea_id: "s-plataforma",
  subarea_name: "Plataforma",
  level_id: "l-tech-2",
  level_number: 2,
  level_alias: "Jefatura",
};

function target(overrides: Partial<AssignSubjectTarget> = {}): AssignSubjectTarget {
  return {
    id: "user-1",
    display_name: "Sofía Ramírez",
    email: "sofia.ramirez@tekiio.com",
    status: "active",
    subject: ASSIGNED_SUBJECT,
    ...overrides,
  };
}

function deferred<T>() {
  let resolve!: (value: T) => void;
  let reject!: (reason?: unknown) => void;
  const promise = new Promise<T>((res, rej) => {
    resolve = res;
    reject = rej;
  });
  return { promise, resolve, reject };
}

function renderModal(overrides: Partial<Parameters<typeof EditUserModal>[0]> = {}) {
  const props = {
    open: true,
    onOpenChange: vi.fn(),
    user: target(),
    areas: AREAS,
    ...overrides,
  };
  return { ...render(<EditUserModal {...props} />), props };
}

describe("EditUserModal — visibility", () => {
  it("test_edit_user_modal_renders_nothing_when_closed", () => {
    renderModal({ open: false });
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
  });

  it("test_edit_user_modal_renders_the_assign_access_title", () => {
    renderModal();
    const dialog = screen.getByRole("dialog");
    expect(within(dialog).getByText("Asignar acceso")).toBeInTheDocument();
  });
});

describe("EditUserModal — identidad, en lectura", () => {
  it("test_edit_user_modal_shows_who_is_being_assigned", () => {
    renderModal();
    expect(screen.getByText("Sofía Ramírez")).toBeInTheDocument();
    expect(screen.getByText("sofia.ramirez@tekiio.com")).toBeInTheDocument();
  });

  it("test_edit_user_modal_no_longer_renders_the_role_and_active_controls", () => {
    // Dos de los tres controles anteriores. Ninguno tiene endpoint: mantenerlos
    // sería ofrecer ediciones que se descartan en silencio. "Nombre" volvió en
    // edit-user-display-name, con su PROPIO guardado (`PUT /users/{id}/display-name`):
    // ver el bloque "sección Nombre" al final de este archivo.
    renderModal();
    expect(screen.queryByRole("combobox", { name: "Rol" })).not.toBeInTheDocument();
    expect(screen.queryByRole("switch", { name: "Activo" })).not.toBeInTheDocument();
  });
});

describe("EditUserModal — pristine (ledger D.4)", () => {
  it("test_edit_user_modal_prefills_the_three_fields_from_the_current_subject", () => {
    renderModal();
    expect(screen.getByLabelText("Área")).toHaveValue("a-tech");
    expect(screen.getByLabelText("Nivel")).toHaveValue("l-tech-2");
    expect(screen.getByLabelText("Sub-área")).toHaveValue("s-plataforma");
  });

  it("test_edit_user_modal_prefills_empty_for_a_user_without_a_subject", () => {
    // El caso central: es el estado normal de un auto-aprovisionado, y este
    // modal es el ÚNICO camino para sacarlo de ahí.
    renderModal({ user: target({ subject: EMPTY_SUBJECT }) });
    expect(screen.getByLabelText("Área")).toHaveValue("");
  });

  it("test_edit_user_modal_pristine_guardar_cambios_is_disabled_and_grey_not_green", () => {
    renderModal();
    const button = screen.getByTestId("edit-user-modal-submit-btn");
    expect(button).toBeDisabled();
    expect(button.className).toContain("bg-muted");
    expect(button.className).not.toContain("bg-success");
  });
});

describe("EditUserModal — dirty (ledger D.5)", () => {
  it("test_edit_user_modal_changing_the_level_enables_guardar_cambios_and_turns_it_green", async () => {
    const user = userEvent.setup();
    renderModal();

    await user.selectOptions(screen.getByLabelText("Nivel"), "l-tech-1");

    const button = screen.getByTestId("edit-user-modal-submit-btn");
    expect(button).toBeEnabled();
    expect(button.className).toContain("bg-success");
  });

  it("test_edit_user_modal_going_back_to_the_original_value_re_disables_guardar_cambios", async () => {
    const user = userEvent.setup();
    renderModal();

    await user.selectOptions(screen.getByLabelText("Nivel"), "l-tech-1");
    await user.selectOptions(screen.getByLabelText("Nivel"), "l-tech-2");

    expect(screen.getByTestId("edit-user-modal-submit-btn")).toBeDisabled();
  });

  it("test_edit_user_modal_changing_the_area_is_dirty_but_blocked_until_a_level_is_chosen", async () => {
    const user = userEvent.setup();
    renderModal();

    await user.selectOptions(screen.getByLabelText("Área"), "a-mkt");

    // Cambiar de Área limpia el Nivel (`withArea`), así que el borrador queda
    // con el par incompleto — 422 en el servidor. Sucio pero no enviable.
    expect(screen.getByLabelText("Nivel")).toHaveValue("");
    expect(screen.getByTestId("edit-user-modal-submit-btn")).toBeDisabled();

    await user.selectOptions(screen.getByLabelText("Nivel"), "l-mkt-1");
    expect(screen.getByTestId("edit-user-modal-submit-btn")).toBeEnabled();
  });
});

describe("EditUserModal — retirar el sujeto", () => {
  it("test_edit_user_modal_clearing_the_area_enables_submit_and_sends_three_nulls", async () => {
    const user = userEvent.setup();
    const onAssignSubject = vi.fn().mockResolvedValue(undefined);
    renderModal({ onAssignSubject });

    await user.selectOptions(screen.getByLabelText("Área"), "");
    expect(screen.getByTestId("edit-user-modal-submit-btn")).toBeEnabled();

    await user.click(screen.getByTestId("edit-user-modal-submit-btn"));

    // La rama "o ninguno" del par. Sin ella, una asignación equivocada no se
    // revierte por API.
    await waitFor(() =>
      expect(onAssignSubject).toHaveBeenCalledWith("user-1", {
        area_id: null,
        subarea_id: null,
        level_id: null,
      })
    );
  });
});

describe("EditUserModal — un administrador no se puede asignar", () => {
  it("test_edit_user_modal_explains_why_instead_of_offering_the_three_fields", () => {
    renderModal({
      user: target({ subject: { ...EMPTY_SUBJECT, is_admin: true } }),
    });

    expect(screen.queryByLabelText("Área")).not.toBeInTheDocument();
    // Acotado al texto explicativo: "administrador" aparece también en el
    // botón "Quitar rol de administrador" de la sección de tipo.
    expect(
      screen.getByText(/no se le puede asignar Área, Sub-área ni Nivel/i)
    ).toBeInTheDocument();
  });

  it("test_edit_user_modal_has_no_submit_for_an_administrator_target", () => {
    // Ofrecer el botón garantizaría un 422: el handler rechaza el objetivo
    // administrador ANTES de tocar la base, porque el `UPDATE` violaría
    // `users_subject_shape`.
    renderModal({
      user: target({ subject: { ...EMPTY_SUBJECT, is_admin: true } }),
    });
    expect(screen.queryByTestId("edit-user-modal-submit-btn")).not.toBeInTheDocument();
  });
});

describe("EditUserModal — el catálogo puede no estar disponible", () => {
  it("test_edit_user_modal_says_why_the_fields_are_missing", () => {
    renderModal({ areas: [], areasNotice: "No tenés permiso para asignar Área y Nivel." });

    expect(screen.queryByLabelText("Área")).not.toBeInTheDocument();
    expect(
      screen.getByText("No tenés permiso para asignar Área y Nivel.")
    ).toBeInTheDocument();
    expect(screen.queryByTestId("edit-user-modal-submit-btn")).not.toBeInTheDocument();
  });
});

describe("EditUserModal — submitting state", () => {
  it("test_edit_user_modal_submit_shows_pending_ui_and_disables_cancelar", async () => {
    const user = userEvent.setup();
    const { promise, resolve } = deferred<void>();
    const onAssignSubject = vi.fn().mockReturnValue(promise);
    renderModal({ onAssignSubject });

    await user.selectOptions(screen.getByLabelText("Nivel"), "l-tech-1");
    await user.click(screen.getByTestId("edit-user-modal-submit-btn"));

    const button = screen.getByTestId("edit-user-modal-submit-btn");
    expect(button).toBeDisabled();
    expect(button).toHaveAttribute("aria-busy", "true");
    expect(button).toHaveTextContent("Guardando...");
    expect(screen.getByRole("button", { name: /cancelar/i })).toBeDisabled();

    resolve();
    await waitFor(() => expect(screen.getByRole("button", { name: /cancelar/i })).toBeEnabled());
  });

  it("test_edit_user_modal_submit_calls_on_assign_subject_with_the_user_id_and_the_wire_body", async () => {
    const user = userEvent.setup();
    const onAssignSubject = vi.fn().mockResolvedValue(undefined);
    renderModal({ onAssignSubject });

    await user.selectOptions(screen.getByLabelText("Área"), "a-mkt");
    await user.selectOptions(screen.getByLabelText("Nivel"), "l-mkt-1");
    await user.click(screen.getByTestId("edit-user-modal-submit-btn"));

    // La Sub-área quedó limpia al cambiar de Área y viaja como `null`, nunca
    // como el id de la Sub-área de la Área anterior — que satisfaría las dos
    // FKs compuestas y sólo lo rechazaría el handler.
    await waitFor(() =>
      expect(onAssignSubject).toHaveBeenCalledWith("user-1", {
        area_id: "a-mkt",
        subarea_id: null,
        level_id: "l-mkt-1",
      })
    );
  });
});

describe("EditUserModal — success closes the modal", () => {
  it("test_edit_user_modal_resolved_submit_calls_on_open_change_false", async () => {
    const user = userEvent.setup();
    const onOpenChange = vi.fn();
    const onAssignSubject = vi.fn().mockResolvedValue(undefined);
    renderModal({ onOpenChange, onAssignSubject });

    await user.selectOptions(screen.getByLabelText("Nivel"), "l-tech-1");
    await user.click(screen.getByTestId("edit-user-modal-submit-btn"));

    await waitFor(() => expect(onOpenChange).toHaveBeenCalledWith(false));
  });
});

describe("EditUserModal — error state", () => {
  it("test_edit_user_modal_rejected_submit_shows_an_alert_and_stays_open", async () => {
    const user = userEvent.setup();
    const onOpenChange = vi.fn();
    const { promise, reject } = deferred<void>();
    const onAssignSubject = vi.fn().mockReturnValue(promise);
    renderModal({ onOpenChange, onAssignSubject });

    await user.selectOptions(screen.getByLabelText("Nivel"), "l-tech-1");
    await user.click(screen.getByTestId("edit-user-modal-submit-btn"));
    reject(new Error("No tenés permisos para asignar acceso."));

    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent("No tenés permisos para asignar acceso.");
    expect(onOpenChange).not.toHaveBeenCalledWith(false);
    expect(screen.getByRole("button", { name: /cancelar/i })).toBeEnabled();
  });

  it("test_edit_user_modal_rejection_without_an_error_instance_falls_back_to_a_generic_message", async () => {
    const user = userEvent.setup();
    const onAssignSubject = vi.fn().mockRejectedValue("network down");
    renderModal({ onAssignSubject });

    await user.selectOptions(screen.getByLabelText("Nivel"), "l-tech-1");
    await user.click(screen.getByTestId("edit-user-modal-submit-btn"));

    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent("No se pudo asignar el acceso. Intentá de nuevo.");
  });
});

describe("EditUserModal — Cancelar", () => {
  it("test_edit_user_modal_cancelar_calls_on_open_change_false_without_saving", async () => {
    const user = userEvent.setup();
    const onOpenChange = vi.fn();
    const onAssignSubject = vi.fn();
    renderModal({ onOpenChange, onAssignSubject });

    await user.click(screen.getByRole("button", { name: /cancelar/i }));

    expect(onOpenChange).toHaveBeenCalledWith(false);
    expect(onAssignSubject).not.toHaveBeenCalled();
  });
});

describe("EditUserModal — reopening re-syncs to the current subject", () => {
  it("test_edit_user_modal_reopen_discards_an_unsaved_change_and_a_previous_error", async () => {
    const user = userEvent.setup();
    const onAssignSubject = vi.fn().mockRejectedValue(new Error("boom"));
    const props = {
      onOpenChange: vi.fn(),
      user: target(),
      areas: AREAS,
      onAssignSubject,
    };
    const { rerender } = render(<EditUserModal open {...props} />);

    await user.selectOptions(screen.getByLabelText("Nivel"), "l-tech-1");
    await user.click(screen.getByTestId("edit-user-modal-submit-btn"));
    await screen.findByRole("alert");

    rerender(<EditUserModal open={false} {...props} />);
    rerender(<EditUserModal open {...props} />);

    expect(screen.getByLabelText("Nivel")).toHaveValue("l-tech-2");
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
  });

  it("test_edit_user_modal_reusing_the_instance_for_another_user_re_syncs_the_fields", async () => {
    // Un modal reutilizado para otra persona con el borrador de la anterior
    // asignaría el sujeto equivocado — y el 200 diría que salió bien.
    const props = { open: true, onOpenChange: vi.fn(), areas: AREAS };
    const { rerender } = render(<EditUserModal {...props} user={target()} />);
    expect(screen.getByLabelText("Área")).toHaveValue("a-tech");

    rerender(
      <EditUserModal
        {...props}
        user={target({ id: "user-2", subject: EMPTY_SUBJECT })}
      />
    );
    expect(screen.getByLabelText("Área")).toHaveValue("");
  });
});

describe("EditUserModal — tipo de usuario (PUT /users/{id}/admin)", () => {
  const ADMIN_TARGET = { ...EMPTY_SUBJECT, is_admin: true };

  it("test_edit_user_modal_offers_convert_to_admin_for_a_member", () => {
    renderModal();
    expect(screen.getByRole("button", { name: "Convertir en administrador" })).toBeInTheDocument();
    expect(
      screen.queryByRole("button", { name: "Quitar rol de administrador" })
    ).not.toBeInTheDocument();
  });

  it("test_edit_user_modal_offers_remove_admin_for_an_admin", () => {
    renderModal({ user: target({ subject: ADMIN_TARGET }) });
    expect(screen.getByRole("button", { name: "Quitar rol de administrador" })).toBeInTheDocument();
    expect(
      screen.queryByRole("button", { name: "Convertir en administrador" })
    ).not.toBeInTheDocument();
    // Reemplaza al texto que decía que cambiar de tipo no estaba disponible.
    expect(screen.queryByText(/no está disponible todavía/i)).not.toBeInTheDocument();
    // A un administrador siguen sin ofrecérsele los selectores ni el envío de asignación.
    expect(screen.queryByLabelText("Área")).not.toBeInTheDocument();
    expect(screen.queryByLabelText("Sub-área")).not.toBeInTheDocument();
    expect(screen.queryByLabelText("Nivel")).not.toBeInTheDocument();
    expect(screen.queryByTestId("edit-user-modal-submit-btn")).not.toBeInTheDocument();
  });

  it("test_edit_user_modal_role_section_shows_even_with_areas_notice", () => {
    // Cambiar el tipo no necesita el catálogo: un 403 de `GET /areas` no la oculta.
    renderModal({ areas: [], areasNotice: "No tenés permiso para asignar Área y Nivel." });
    expect(screen.getByText("No tenés permiso para asignar Área y Nivel.")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Convertir en administrador" })).toBeInTheDocument();
  });

  it("test_edit_user_modal_promote_confirmation_depends_on_the_target", async () => {
    // READABILITY-004: un `pending` Sin asignar no pierde nada y no tiene
    // sesión que cerrar. El modal le pasa al texto el `status` y el Nivel del
    // objetivo; sin eso diría las pérdidas y el cierre de sesión del Miembro.
    const user = userEvent.setup();
    renderModal({ user: target({ status: "pending", subject: EMPTY_SUBJECT }) });

    await user.click(screen.getByRole("button", { name: "Convertir en administrador" }));

    const dialog = screen.getByRole("dialog");
    expect(dialog).toHaveTextContent(/no pierde ninguna asignación/i);
    expect(dialog).toHaveTextContent(/nunca inició sesión/i);
    expect(dialog).not.toHaveTextContent(/se cierra/i);
    expect(dialog).not.toHaveTextContent(/permisos de plataforma/i);
  });

  it("test_edit_user_modal_confirmation_lists_losses_and_cancel_does_not_call", async () => {
    const user = userEvent.setup();
    const onSetAdminRole = vi.fn().mockResolvedValue(undefined);
    const onOpenChange = vi.fn();
    renderModal({ onSetAdminRole, onOpenChange });

    await user.click(screen.getByRole("button", { name: "Convertir en administrador" }));

    // Elegir la acción NO llama: muestra la confirmación, dentro del mismo modal.
    expect(onSetAdminRole).not.toHaveBeenCalled();
    const dialog = screen.getByRole("dialog");
    expect(dialog).toHaveTextContent(/Área/);
    expect(dialog).toHaveTextContent(/Nivel/);
    expect(dialog).toHaveTextContent(/permisos de plataforma/i);
    expect(dialog).toHaveTextContent(/compartir/i);
    expect(dialog).toHaveTextContent(/se cierra su sesión/i);
    // Los selectores del formulario no conviven con la confirmación.
    expect(screen.queryByLabelText("Área")).not.toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Cancelar" }));

    expect(onSetAdminRole).not.toHaveBeenCalled();
    // "Cancelar" en la confirmación vuelve al formulario; no cierra el modal.
    expect(onOpenChange).not.toHaveBeenCalled();
    expect(screen.queryByTestId("edit-user-modal-role-confirm-btn")).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Convertir en administrador" })).toBeInTheDocument();
  });

  it("test_edit_user_modal_confirm_calls_on_set_admin_role_with_the_opposite_value", async () => {
    const user = userEvent.setup();
    const onSetAdminRole = vi.fn().mockResolvedValue(undefined);
    renderModal({ user: target({ subject: ADMIN_TARGET }), onSetAdminRole });

    await user.click(screen.getByRole("button", { name: "Quitar rol de administrador" }));
    await user.click(screen.getByTestId("edit-user-modal-role-confirm-btn"));

    await waitFor(() => expect(onSetAdminRole).toHaveBeenCalledTimes(1));
    expect(onSetAdminRole).toHaveBeenCalledWith("user-1", false);
  });

  it("test_edit_user_modal_confirm_promotes_a_member_with_true", async () => {
    // Triangulación del valor opuesto: el sentido inverso.
    const user = userEvent.setup();
    const onSetAdminRole = vi.fn().mockResolvedValue(undefined);
    renderModal({ onSetAdminRole });

    await user.click(screen.getByRole("button", { name: "Convertir en administrador" }));
    await user.click(screen.getByTestId("edit-user-modal-role-confirm-btn"));

    await waitFor(() => expect(onSetAdminRole).toHaveBeenCalledWith("user-1", true));
  });

  it("test_edit_user_modal_self_demotion_confirmation_speaks_of_your_own_session", async () => {
    const user = userEvent.setup();
    renderModal({ user: target({ subject: ADMIN_TARGET }), isSelf: true });

    await user.click(screen.getByRole("button", { name: "Quitar rol de administrador" }));

    const dialog = screen.getByRole("dialog");
    expect(dialog).toHaveTextContent(/tu sesión/i);
    expect(dialog).toHaveTextContent(/Área y Nivel/);
  });

  it("test_edit_user_modal_demoting_another_admin_does_not_speak_of_your_own_session", async () => {
    const user = userEvent.setup();
    renderModal({ user: target({ subject: ADMIN_TARGET }) });

    await user.click(screen.getByRole("button", { name: "Quitar rol de administrador" }));

    const dialog = screen.getByRole("dialog");
    expect(dialog).not.toHaveTextContent(/tu sesión/i);
    expect(dialog).toHaveTextContent(/no va a poder entrar/i);
  });

  it("test_edit_user_modal_resolved_role_change_closes_the_modal", async () => {
    const user = userEvent.setup();
    const onOpenChange = vi.fn();
    const onSetAdminRole = vi.fn().mockResolvedValue(undefined);
    renderModal({ onOpenChange, onSetAdminRole });

    await user.click(screen.getByRole("button", { name: "Convertir en administrador" }));
    await user.click(screen.getByTestId("edit-user-modal-role-confirm-btn"));

    await waitFor(() => expect(onOpenChange).toHaveBeenCalledWith(false));
  });

  it("test_edit_user_modal_rejected_role_change_shows_an_alert_and_stays_open", async () => {
    const user = userEvent.setup();
    const onOpenChange = vi.fn();
    const onSetAdminRole = vi
      .fn()
      .mockRejectedValue(
        new Error("No se puede quitar el rol: es el último administrador activo de la organización.")
      );
    renderModal({ user: target({ subject: ADMIN_TARGET }), onOpenChange, onSetAdminRole });

    await user.click(screen.getByRole("button", { name: "Quitar rol de administrador" }));
    await user.click(screen.getByTestId("edit-user-modal-role-confirm-btn"));

    expect(await screen.findByRole("alert")).toHaveTextContent(/último administrador activo/);
    expect(onOpenChange).not.toHaveBeenCalledWith(false);
    expect(screen.getByRole("dialog")).toBeInTheDocument();
  });

  it("test_edit_user_modal_role_change_pending_disables_both_buttons", async () => {
    const user = userEvent.setup();
    const { promise, resolve } = deferred<void>();
    const onSetAdminRole = vi.fn().mockReturnValue(promise);
    renderModal({ onSetAdminRole });

    await user.click(screen.getByRole("button", { name: "Convertir en administrador" }));
    await user.click(screen.getByTestId("edit-user-modal-role-confirm-btn"));

    const confirm = screen.getByTestId("edit-user-modal-role-confirm-btn");
    expect(confirm).toBeDisabled();
    expect(confirm).toHaveAttribute("aria-busy", "true");
    expect(screen.getByRole("button", { name: "Cancelar" })).toBeDisabled();

    resolve();
    await waitFor(() => expect(onSetAdminRole).toHaveBeenCalledTimes(1));
  });

  it("test_edit_user_modal_role_change_resolving_after_unmount_touches_nothing", async () => {
    // "¿Qué pasa si la mutación resuelve con el modal desmontado?" La
    // autodegradación limpia la sesión, `AuthGuard` desmonta la página y el
    // modal con ella, y RECIÉN DESPUÉS termina el `await` del handler. Lo que
    // sigue al `await` (cerrar, `setState`) MUST NOT correr sobre un modal que
    // ya no está: el efecto de sesión vive en el hook, no acá.
    const user = userEvent.setup();
    const consoleError = vi.spyOn(console, "error").mockImplementation(() => {});
    const { promise, resolve } = deferred<void>();
    const onSetAdminRole = vi.fn().mockReturnValue(promise);
    const onOpenChange = vi.fn();
    const { unmount } = renderModal({
      user: target({ subject: ADMIN_TARGET }),
      isSelf: true,
      onSetAdminRole,
      onOpenChange,
    });

    await user.click(screen.getByRole("button", { name: "Quitar rol de administrador" }));
    await user.click(screen.getByTestId("edit-user-modal-role-confirm-btn"));
    expect(onSetAdminRole).toHaveBeenCalledTimes(1);

    unmount();
    resolve();
    await promise;
    await new Promise((r) => setTimeout(r, 0));

    expect(onOpenChange).not.toHaveBeenCalled();
    expect(consoleError).not.toHaveBeenCalled();
    consoleError.mockRestore();
  });
});

describe("EditUserModal — default onAssignSubject (runtime harness, no injected mock)", () => {
  it("test_edit_user_modal_default_on_assign_subject_resolves_and_closes_the_modal", async () => {
    const user = userEvent.setup();
    const onOpenChange = vi.fn();
    renderModal({ onOpenChange });

    await user.selectOptions(screen.getByLabelText("Nivel"), "l-tech-1");
    await user.click(screen.getByTestId("edit-user-modal-submit-btn"));

    await waitFor(() => expect(onOpenChange).toHaveBeenCalledWith(false));
  });
});

// ---------------------------------------------------------------------------
// usuarios-invitacion-y-borrado (5.4) — acciones de acceso por estado
// frontend-app-shell §el-modal-de-usuario-ofrece-invitacion-y-acceso-segun-el-estado
// ---------------------------------------------------------------------------

const DELETE_WARNING = "Si esta persona tiene cuenta de Google de Tekiio, igual va a poder ingresar.";
const DEACTIVATE_LINE_1 = (email: string) =>
  `Al desactivar al usuario ${email} éste perderá el acceso a la plataforma de forma inmediata.`;
const DEACTIVATE_LINE_2 = "Sus datos se conservan. Podés reactivarlo cuando quieras.";

/** Las acciones de ciclo de vida presentes, en orden de aparición esperado. */
function lifecycleButtons() {
  const names = ["Reenviar invitación", "Eliminar usuario", "Desactivar usuario", "Reactivar usuario"];
  return names.filter((name) => screen.queryByRole("button", { name }) !== null);
}

describe("EditUserModal — acciones de acceso por estado", () => {
  it("test_edit_user_modal_offers_lifecycle_actions_by_status", () => {
    const pending = renderModal({
      user: target({ status: "pending", subject: EMPTY_SUBJECT }),
      invitationsEnabled: true,
    });
    expect(lifecycleButtons()).toEqual(["Reenviar invitación", "Eliminar usuario", "Desactivar usuario"]);
    pending.unmount();

    const active = renderModal({ user: target({ status: "active" }), invitationsEnabled: true });
    expect(lifecycleButtons()).toEqual(["Desactivar usuario"]);
    active.unmount();

    renderModal({ user: target({ status: "inactive" }), invitationsEnabled: true });
    expect(lifecycleButtons()).toEqual(["Reactivar usuario"]);
  });

  it("test_edit_user_modal_hides_deactivate_for_self_with_a_note", () => {
    renderModal({ user: target({ status: "active" }), isSelf: true });

    expect(screen.queryByRole("button", { name: "Desactivar usuario" })).not.toBeInTheDocument();
    expect(screen.getByText("No podés desactivar tu propio usuario.")).toBeInTheDocument();
    // Ocultar el botón no oculta el resto del modal: el tipo de usuario sigue ahí.
    expect(screen.getByTestId("edit-user-modal-role-btn")).toBeInTheDocument();
  });

  it("test_edit_user_modal_delete_confirmation_warns_and_cancel_does_not_call", async () => {
    const user = userEvent.setup();
    const onDeleteUser = vi.fn().mockResolvedValue(undefined);
    const onOpenChange = vi.fn();
    renderModal({
      user: target({ status: "pending", subject: EMPTY_SUBJECT }),
      onDeleteUser,
      onOpenChange,
    });

    await user.click(screen.getByRole("button", { name: "Eliminar usuario" }));

    // Elegir la acción NO llama: confirma dentro del mismo modal.
    expect(onDeleteUser).not.toHaveBeenCalled();
    const dialog = screen.getByRole("dialog");
    expect(dialog).toHaveTextContent("sofia.ramirez@tekiio.com");
    expect(dialog).toHaveTextContent(DELETE_WARNING);
    // El formulario no convive con la confirmación.
    expect(screen.queryByTestId("edit-user-modal-role-btn")).not.toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Cancelar" }));

    expect(onDeleteUser).not.toHaveBeenCalled();
    expect(onOpenChange).not.toHaveBeenCalled();
    expect(screen.queryByText(DELETE_WARNING)).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Eliminar usuario" })).toBeInTheDocument();
  });

  it("test_edit_user_modal_delete_confirm_calls_once_and_closes", async () => {
    const user = userEvent.setup();
    const onDeleteUser = vi.fn().mockResolvedValue(undefined);
    const onOpenChange = vi.fn();
    renderModal({
      user: target({ status: "pending", subject: EMPTY_SUBJECT }),
      onDeleteUser,
      onOpenChange,
    });

    await user.click(screen.getByRole("button", { name: "Eliminar usuario" }));
    await user.click(screen.getByRole("button", { name: "Confirmar" }));

    await waitFor(() => expect(onOpenChange).toHaveBeenCalledWith(false));
    expect(onDeleteUser).toHaveBeenCalledTimes(1);
    expect(onDeleteUser).toHaveBeenCalledWith("user-1");
  });

  it("test_edit_user_modal_deactivate_confirmation_calls_once_with_deactivated_true", async () => {
    const user = userEvent.setup();
    const onSetDeactivation = vi.fn().mockResolvedValue(undefined);
    const onOpenChange = vi.fn();
    renderModal({ user: target({ status: "active" }), onSetDeactivation, onOpenChange });

    await user.click(screen.getByRole("button", { name: "Desactivar usuario" }));

    expect(onSetDeactivation).not.toHaveBeenCalled();
    const dialog = screen.getByRole("dialog");
    expect(dialog).toHaveTextContent(DEACTIVATE_LINE_1("sofia.ramirez@tekiio.com"));
    expect(dialog).toHaveTextContent(DEACTIVATE_LINE_2);

    await user.click(screen.getByRole("button", { name: "Confirmar" }));

    await waitFor(() => expect(onOpenChange).toHaveBeenCalledWith(false));
    expect(onSetDeactivation).toHaveBeenCalledTimes(1);
    expect(onSetDeactivation).toHaveBeenCalledWith("user-1", true);
  });

  it("test_edit_user_modal_reactivate_calls_once_with_deactivated_false", async () => {
    const user = userEvent.setup();
    const onSetDeactivation = vi.fn().mockResolvedValue(undefined);
    const onOpenChange = vi.fn();
    renderModal({ user: target({ status: "inactive" }), onSetDeactivation, onOpenChange });

    await user.click(screen.getByRole("button", { name: "Reactivar usuario" }));

    expect(onSetDeactivation).not.toHaveBeenCalled();
    expect(screen.getByRole("dialog")).toHaveTextContent("sofia.ramirez@tekiio.com");

    await user.click(screen.getByRole("button", { name: "Confirmar" }));

    await waitFor(() => expect(onOpenChange).toHaveBeenCalledWith(false));
    expect(onSetDeactivation).toHaveBeenCalledTimes(1);
    expect(onSetDeactivation).toHaveBeenCalledWith("user-1", false);
  });

  it("test_edit_user_modal_rejected_deactivation_shows_the_copy_of_its_code_and_stays_open", async () => {
    // Se decide por `problem.code`, no por el `detail` en inglés ni por el status.
    const user = userEvent.setup();
    const onOpenChange = vi.fn();
    const onSetDeactivation = vi.fn().mockRejectedValue({
      name: "ApiError",
      status: 409,
      detail: "Conflict.",
      problem: { status: 409, code: "last_active_admin" },
    });
    renderModal({ user: target({ status: "active" }), onSetDeactivation, onOpenChange });

    await user.click(screen.getByRole("button", { name: "Desactivar usuario" }));
    await user.click(screen.getByRole("button", { name: "Confirmar" }));

    expect(await screen.findByRole("alert")).toHaveTextContent(
      "No se puede desactivar: es el último administrador activo de la organización."
    );
    expect(onOpenChange).not.toHaveBeenCalled();
    expect(screen.getByRole("dialog")).toBeInTheDocument();
  });
});

// ---------------------------------------------------------------------------
// usuarios-invitacion-y-borrado (5.5) — invitación y resultados tardíos
// frontend-app-shell §el-modal-de-usuario-ofrece-invitacion-y-acceso-segun-el-estado
// ---------------------------------------------------------------------------

const PENDING_TARGET = target({ status: "pending", subject: EMPTY_SUBJECT });

function codedRejection(code: string, status: number) {
  return {
    name: "ApiError",
    status,
    detail: "User management rejection.",
    problem: { status, code, retry_after_seconds: 60 },
  };
}

describe("EditUserModal — invitación", () => {
  it("test_edit_user_modal_hides_resend_invitation_when_invitations_are_disabled", () => {
    // Explícito y por defecto: con el envío apagado el botón NO EXISTE, ni
    // deshabilitado. Un botón gris prometería una acción que el backend
    // rechazaría con 409 `invitations_disabled`.
    const explicit = renderModal({ user: PENDING_TARGET, invitationsEnabled: false });
    expect(screen.queryByRole("button", { name: "Reenviar invitación" })).not.toBeInTheDocument();
    expect(screen.queryByText("Reenviar invitación")).not.toBeInTheDocument();
    expect(screen.queryByTestId("edit-user-modal-resend-btn")).not.toBeInTheDocument();
    // Control: el resto de las acciones del `pending` sigue ahí.
    expect(screen.getByRole("button", { name: "Eliminar usuario" })).toBeInTheDocument();
    explicit.unmount();

    renderModal({ user: PENDING_TARGET });
    expect(screen.queryByText("Reenviar invitación")).not.toBeInTheDocument();
  });

  it("test_edit_user_modal_resend_shows_the_sent_or_failed_result_inline", async () => {
    for (const [outcome, copy] of [
      ["sent", "Invitación enviada a sofia.ramirez@tekiio.com."],
      ["failed", "No pudimos enviar la invitación."],
    ] as const) {
      const user = userEvent.setup();
      const onOpenChange = vi.fn();
      const onResendInvitation = vi.fn().mockResolvedValue(outcome);
      const { unmount } = renderModal({
        user: PENDING_TARGET,
        invitationsEnabled: true,
        onResendInvitation,
        onOpenChange,
      });

      await user.click(screen.getByRole("button", { name: "Reenviar invitación" }));

      // Sin confirmación previa: el click llama una vez, directo.
      expect(onResendInvitation, outcome).toHaveBeenCalledTimes(1);
      expect(onResendInvitation, outcome).toHaveBeenCalledWith("user-1");
      expect(await screen.findByText(copy), outcome).toBeInTheDocument();
      // El resultado se muestra DENTRO del modal, que sigue abierto en el formulario.
      expect(onOpenChange, outcome).not.toHaveBeenCalled();
      expect(screen.queryByRole("button", { name: "Confirmar" }), outcome).not.toBeInTheDocument();
      expect(screen.getByRole("button", { name: "Reenviar invitación" }), outcome).toBeEnabled();
      unmount();
    }
  });

  it("test_edit_user_modal_resend_429_shows_the_copy_of_its_code", async () => {
    for (const [code, copy] of [
      ["invitation_cooldown", "Ya enviamos una invitación hace menos de un minuto."],
      ["invitation_daily_limit", "Ya se enviaron 5 invitaciones en las últimas 24 horas."],
    ] as const) {
      const user = userEvent.setup();
      const onOpenChange = vi.fn();
      const onResendInvitation = vi.fn().mockRejectedValue(codedRejection(code, 429));
      const { unmount } = renderModal({
        user: PENDING_TARGET,
        invitationsEnabled: true,
        onResendInvitation,
        onOpenChange,
      });

      await user.click(screen.getByRole("button", { name: "Reenviar invitación" }));

      expect(await screen.findByRole("alert"), code).toHaveTextContent(copy);
      expect(onOpenChange, code).not.toHaveBeenCalled();
      expect(screen.getByRole("dialog"), code).toBeInTheDocument();
      unmount();
    }
  });
});

describe("EditUserModal — un resultado tardío no toca el modal reabierto", () => {
  type Pending = ReturnType<typeof deferred<unknown>>;

  /** Lanza la acción hasta que su llamada queda en vuelo. */
  const ACTIONS: Record<
    "delete" | "deactivate" | "resend" | "role",
    (user: ReturnType<typeof userEvent.setup>) => Promise<void>
  > = {
    delete: async (user) => {
      await user.click(screen.getByRole("button", { name: "Eliminar usuario" }));
      await user.click(screen.getByRole("button", { name: "Confirmar" }));
    },
    deactivate: async (user) => {
      await user.click(screen.getByRole("button", { name: "Desactivar usuario" }));
      await user.click(screen.getByRole("button", { name: "Confirmar" }));
    },
    resend: async (user) => {
      await user.click(screen.getByRole("button", { name: "Reenviar invitación" }));
    },
    role: async (user) => {
      await user.click(screen.getByRole("button", { name: "Convertir en administrador" }));
      await user.click(screen.getByTestId("edit-user-modal-role-confirm-btn"));
    },
  };

  it("test_edit_user_modal_late_action_result_after_close_does_not_touch_the_reopened_modal", async () => {
    const other = target({
      id: "user-2",
      display_name: "Martín Gómez",
      email: "martin.gomez@tekiio.com",
      status: "pending",
      subject: EMPTY_SUBJECT,
    });

    for (const action of ["delete", "deactivate", "resend", "role"] as const) {
      for (const settle of ["resolve", "reject"] as const) {
        const label = `${action}/${settle}`;
        const user = userEvent.setup();
        const inFlight: Pending = deferred<unknown>();
        const handler = vi.fn().mockReturnValue(inFlight.promise);
        const onOpenChange = vi.fn();
        const props = {
          areas: AREAS,
          onOpenChange,
          invitationsEnabled: true,
          onDeleteUser: handler,
          onSetDeactivation: handler,
          onResendInvitation: handler,
          onSetAdminRole: handler,
        };
        const { rerender, unmount } = render(<EditUserModal open user={PENDING_TARGET} {...props} />);

        await ACTIONS[action](user);
        expect(handler, label).toHaveBeenCalledTimes(1);

        // Se cierra, se reabre sobre OTRO usuario, y recién entonces llega la respuesta.
        rerender(<EditUserModal open={false} user={PENDING_TARGET} {...props} />);
        rerender(<EditUserModal open user={other} {...props} />);
        if (settle === "resolve") {
          inFlight.resolve(action === "resend" ? "sent" : undefined);
        } else {
          inFlight.reject(codedRejection("user_not_pending", 409));
        }
        await inFlight.promise.catch(() => undefined);
        await new Promise((r) => setTimeout(r, 0));

        // Ni cierre, ni resultado, ni error, ni confirmación de la acción vieja.
        expect(onOpenChange, label).not.toHaveBeenCalled();
        expect(screen.queryByRole("alert"), label).not.toBeInTheDocument();
        expect(screen.queryByText(/Invitación enviada/), label).not.toBeInTheDocument();
        expect(screen.queryByText("No pudimos enviar la invitación."), label).not.toBeInTheDocument();
        expect(screen.queryByRole("button", { name: "Confirmar" }), label).not.toBeInTheDocument();
        // El modal reabierto es el del otro usuario, en su formulario y usable.
        expect(screen.getByText("martin.gomez@tekiio.com"), label).toBeInTheDocument();
        expect(screen.getByRole("button", { name: "Eliminar usuario" }), label).toBeEnabled();
        unmount();
      }
    }
  });

  // `handleSubmit` (asignar acceso) tiene el mismo par de guardas que las otras
  // cuatro acciones; el test de arriba no la recorre. Sin la guarda de éxito, un
  // guardado viejo cierra el modal reabierto; sin la del error, le pinta su alerta.
  it("test_edit_user_modal_late_subject_assignment_after_close_does_not_touch_the_reopened_modal", async () => {
    const other = target({
      id: "user-2",
      display_name: "Martín Gómez",
      email: "martin.gomez@tekiio.com",
      status: "pending",
      subject: EMPTY_SUBJECT,
    });

    for (const settle of ["resolve", "reject"] as const) {
      const user = userEvent.setup();
      const inFlight = deferred<void>();
      const onAssignSubject = vi.fn().mockReturnValue(inFlight.promise);
      const onOpenChange = vi.fn();
      const props = { areas: AREAS, onOpenChange, onAssignSubject };
      const { rerender, unmount } = render(<EditUserModal open user={PENDING_TARGET} {...props} />);

      await user.selectOptions(screen.getByLabelText("Área"), "a-tech");
      await user.selectOptions(screen.getByLabelText("Nivel"), "l-tech-1");
      await user.click(screen.getByTestId("edit-user-modal-submit-btn"));
      expect(onAssignSubject, settle).toHaveBeenCalledTimes(1);

      // Se cierra, se reabre sobre OTRO usuario, y recién entonces llega la respuesta.
      rerender(<EditUserModal open={false} user={PENDING_TARGET} {...props} />);
      rerender(<EditUserModal open user={other} {...props} />);
      if (settle === "resolve") {
        inFlight.resolve();
      } else {
        inFlight.reject(new Error("No tenés permisos para asignar acceso."));
      }
      await inFlight.promise.catch(() => undefined);
      await new Promise((r) => setTimeout(r, 0));

      // Ni cierre ni alerta del guardado viejo; el modal reabierto sigue usable.
      expect(onOpenChange, settle).not.toHaveBeenCalled();
      expect(screen.queryByRole("alert"), settle).not.toBeInTheDocument();
      expect(screen.getByText("martin.gomez@tekiio.com"), settle).toBeInTheDocument();
      expect(screen.getByRole("button", { name: /cancelar/i }), settle).toBeEnabled();
      unmount();
    }
  });
});

// ---------------------------------------------------------------------------
// edit-user-display-name — la sección "Nombre", con su propio guardado
// (frontend-app-shell §el-modal-de-usuario-edita-el-nombre-con-su-propio-guardado)
// ---------------------------------------------------------------------------

describe("EditUserModal — sección Nombre (edit-user-display-name)", () => {
  function nameSection() {
    return screen.getByTestId("edit-user-modal-name-section");
  }
  function nameInput() {
    return within(nameSection()).getByLabelText("Nombre") as HTMLInputElement;
  }
  function saveNameButton() {
    return within(nameSection()).getByRole("button", { name: "Guardar nombre" });
  }

  it("test_edit_user_modal_name_section_starts_with_the_current_name_and_save_disabled", () => {
    const targets = [
      target({ id: "u-p", display_name: "Pía Pendiente", status: "pending", subject: EMPTY_SUBJECT }),
      target({ id: "u-a", display_name: "Andrés Activo", status: "active" }),
      target({ id: "u-i", display_name: "Inés Inactiva", status: "inactive" }),
      target({
        id: "u-adm",
        display_name: "Adela Admin",
        status: "active",
        subject: { ...EMPTY_SUBJECT, is_admin: true },
      }),
    ];
    for (const user of targets) {
      const { unmount } = renderModal({ user });
      expect(nameInput(), user.id).toHaveValue(user.display_name);
      expect(nameInput(), user.id).toHaveAttribute("maxLength", "200");
      expect(saveNameButton(), user.id).toBeDisabled();
      unmount();
    }
  });

  it("test_edit_user_modal_save_name_is_disabled_for_a_blank_or_unchanged_trimmed_value", async () => {
    const user = userEvent.setup();
    renderModal({ user: target({ display_name: "Ana" }) });

    await user.clear(nameInput());
    await user.type(nameInput(), "   ");
    expect(saveNameButton()).toBeDisabled();

    await user.clear(nameInput());
    await user.type(nameInput(), "  Ana  ");
    expect(saveNameButton()).toBeDisabled();

    // Control: un nombre distinto SÍ habilita, así que lo de arriba no es un botón muerto.
    await user.clear(nameInput());
    await user.type(nameInput(), "Ana María");
    expect(saveNameButton()).toBeEnabled();
  });

  it("test_edit_user_modal_save_name_calls_rename_once_with_the_trimmed_value", async () => {
    const user = userEvent.setup();
    const onRenameUser = vi.fn().mockResolvedValue(undefined);
    const onAssignSubject = vi.fn().mockResolvedValue(undefined);
    renderModal({ user: target({ display_name: "Ana" }), onRenameUser, onAssignSubject });

    await user.clear(nameInput());
    await user.type(nameInput(), "  Ana María  ");
    await user.click(saveNameButton());

    await waitFor(() => expect(onRenameUser).toHaveBeenCalledTimes(1));
    expect(onRenameUser).toHaveBeenCalledWith("user-1", "Ana María");
    expect(onAssignSubject).not.toHaveBeenCalled();
  });

  it("test_edit_user_modal_name_edits_do_not_count_as_unsaved_subject_changes", async () => {
    const user = userEvent.setup();
    renderModal({ user: target({ display_name: "Ana" }) });
    expect(screen.getByTestId("edit-user-modal-submit-btn")).toBeDisabled();

    await user.clear(nameInput());
    await user.type(nameInput(), "Ana María");

    const submit = screen.getByTestId("edit-user-modal-submit-btn");
    expect(submit).toBeDisabled();
    expect(submit.className).toContain("bg-muted");
    expect(submit.className).not.toContain("bg-success");
  });

  it("test_edit_user_modal_rename_success_keeps_the_modal_open_with_the_new_name", async () => {
    const user = userEvent.setup();
    const onRenameUser = vi.fn().mockResolvedValue(undefined);
    const onOpenChange = vi.fn();
    renderModal({ user: target({ display_name: "Ana" }), onRenameUser, onOpenChange });

    // Un cambio de Nivel SIN guardar, que el guardado del nombre no puede tocar.
    await user.selectOptions(screen.getByLabelText("Nivel"), "l-tech-1");
    expect(screen.getByTestId("edit-user-modal-submit-btn")).toBeEnabled();

    await user.clear(nameInput());
    await user.type(nameInput(), "Ana María");
    await user.click(saveNameButton());

    expect(await within(nameSection()).findByRole("status")).toHaveTextContent(
      "Nombre actualizado."
    );
    expect(screen.getByRole("dialog")).toBeInTheDocument();
    expect(onOpenChange).not.toHaveBeenCalledWith(false);
    // El encabezado muestra el nombre nuevo, y es el vigente: el botón se deshabilita.
    expect(screen.getByText("Ana María")).toBeInTheDocument();
    expect(screen.queryByText("Ana")).not.toBeInTheDocument();
    expect(nameInput()).toHaveValue("Ana María");
    expect(saveNameButton()).toBeDisabled();
    // El formulario del sujeto sigue como estaba: el cambio de Nivel, sin guardar.
    expect(screen.getByLabelText("Nivel")).toHaveValue("l-tech-1");
    expect(screen.getByTestId("edit-user-modal-submit-btn")).toBeEnabled();
  });

  it("test_edit_user_modal_rename_error_stays_inside_the_modal", async () => {
    const failures = [
      new Error("Este usuario ya no existe. Actualizá la lista."),
      new Error("El nombre no es válido. Revisalo e intentá de nuevo."),
    ];
    for (const failure of failures) {
      const user = userEvent.setup();
      const onRenameUser = vi.fn().mockRejectedValue(failure);
      const onOpenChange = vi.fn();
      const { unmount } = renderModal({
        user: target({ display_name: "Ana" }),
        onRenameUser,
        onOpenChange,
      });

      await user.clear(nameInput());
      await user.type(nameInput(), "Ana María");
      await user.click(saveNameButton());

      expect(await within(nameSection()).findByRole("alert"), failure.message).toHaveTextContent(
        failure.message
      );
      expect(screen.getByRole("dialog")).toBeInTheDocument();
      expect(onOpenChange).not.toHaveBeenCalled();
      expect(nameInput()).toHaveValue("Ana María");
      expect(within(nameSection()).queryByRole("status")).not.toBeInTheDocument();
      unmount();
    }
  });

  it("test_edit_user_modal_late_rename_after_close_does_not_touch_the_reopened_modal", async () => {
    const first = target({ display_name: "Ana" });
    const other = target({
      id: "user-2",
      display_name: "Martín Gómez",
      email: "martin.gomez@tekiio.com",
    });

    for (const settle of ["resolve", "reject"] as const) {
      const user = userEvent.setup();
      const inFlight = deferred<void>();
      const onRenameUser = vi.fn().mockReturnValue(inFlight.promise);
      const onOpenChange = vi.fn();
      const props = { areas: AREAS, onOpenChange, onRenameUser };
      const { rerender, unmount } = render(<EditUserModal open user={first} {...props} />);

      await user.clear(nameInput());
      await user.type(nameInput(), "Ana María");
      await user.click(saveNameButton());
      expect(onRenameUser, settle).toHaveBeenCalledTimes(1);

      // Se cierra, se reabre sobre OTRO usuario, y recién entonces llega la respuesta.
      rerender(<EditUserModal open={false} user={first} {...props} />);
      rerender(<EditUserModal open user={other} {...props} />);
      if (settle === "resolve") {
        inFlight.resolve();
      } else {
        inFlight.reject(new Error("Este usuario ya no existe. Actualizá la lista."));
      }
      await inFlight.promise.catch(() => undefined);
      await new Promise((r) => setTimeout(r, 0));

      expect(onOpenChange, settle).not.toHaveBeenCalled();
      expect(screen.queryByText("Nombre actualizado."), settle).not.toBeInTheDocument();
      expect(screen.queryByRole("alert"), settle).not.toBeInTheDocument();
      expect(screen.queryByText("Ana María"), settle).not.toBeInTheDocument();
      expect(screen.queryByText("Ana"), settle).not.toBeInTheDocument();
      // El modal reabierto es el del otro usuario, con SU nombre, y usable.
      expect(screen.getByText("Martín Gómez"), settle).toBeInTheDocument();
      expect(nameInput(), settle).toHaveValue("Martín Gómez");
      expect(nameInput(), settle).toBeEnabled();
      expect(saveNameButton(), settle).toBeDisabled();
      unmount();
    }
  });
});
