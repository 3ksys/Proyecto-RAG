/**
 * NewUserModal.test.tsx — Strict TDD (RED first).
 *
 * Figma migration ledger D.3 ("Nuevo usuario - modal", frame 943:23543).
 *
 * PR3b — EL CUERPO DEL ALTA CAMBIÓ ENTERO, Y CON ÉL EL FORMULARIO
 * ---------------------------------------------------------------
 * `CreateUserRequest` ya no es `{email, role}`: es nombre, apellido, email y la
 * disyunción **Administrador / Área+Nivel (+Sub-área opcional)**. Consecuencias
 * concretas para este modal, cada una con su test:
 *
 * - **"Nombre" VUELVE, y "Apellido" con él.** La versión anterior los había
 *   quitado con un argumento correcto para su momento: el cuerpo aceptaba sólo
 *   `{email, role}` y `display_name` se derivaba del local-part del email, así
 *   que un input "Nombre" habría sido tipeado y descartado en silencio. Ahora el
 *   cuerpo los pide y `display_name` se deriva de los dos.
 * - **"Rol" MUERE.** `RoleSelectField` ofrecía los 5 valores de un enum
 *   retirado; el sujeto no es un escalar.
 * - **UC-R1: con la marca de administrador tildada, los tres campos de Miembro
 *   NO SE MUESTRAN.** El backend responde 422 si un administrador trae
 *   Área/Nivel —"MUST NOT aceptar", no "ignora"—, así que el formulario no tiene
 *   que poder ARMAR ese cuerpo. Y tildarla LIMPIA lo ya elegido: campos ocultos
 *   con estado vivo son la forma más común de mandar lo que el usuario cree
 *   haber descartado.
 * - **El sujeto es OPCIONAL.** Se puede crear a alguien sin Área ni Nivel; queda
 *   en el mismo estado que un auto-aprovisionado y `PATCH /users/{id}` es la vía
 *   de asignación. Es una divergencia declarada de UC-R1, que los pedía
 *   obligatorios.
 */

import { describe, it, expect, vi } from "vitest";
import { render, screen, within, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { NewUserModal } from "@/components/organisms/NewUserModal";
import type { Area } from "@/types/api";

const AREAS: Area[] = [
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

function renderModal(overrides: Partial<Parameters<typeof NewUserModal>[0]> = {}) {
  const props = {
    open: true,
    onOpenChange: vi.fn(),
    areas: AREAS,
    ...overrides,
  };
  return { ...render(<NewUserModal {...props} />), props };
}

async function fillIdentity(user: ReturnType<typeof userEvent.setup>) {
  await user.type(screen.getByLabelText("Nombre"), "Ana");
  await user.type(screen.getByLabelText("Apellido"), "Pérez");
  await user.type(screen.getByLabelText("Email"), "ana.perez@tekiio.com");
}

const ADMIN_CHECKBOX = { name: /administrador/i };

describe("NewUserModal — visibility", () => {
  it("test_new_user_modal_renders_nothing_when_closed", () => {
    renderModal({ open: false });
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
  });

  it("test_new_user_modal_renders_the_figma_title_when_open", () => {
    renderModal();
    const dialog = screen.getByRole("dialog");
    expect(within(dialog).getByText("Nuevo usuario")).toBeInTheDocument();
  });
});

describe("NewUserModal — pristine state", () => {
  it("test_new_user_modal_pristine_identity_fields_are_empty", () => {
    renderModal();
    expect(screen.getByLabelText("Nombre")).toHaveValue("");
    expect(screen.getByLabelText("Apellido")).toHaveValue("");
    expect(screen.getByLabelText("Email")).toHaveValue("");
  });

  it("test_new_user_modal_pristine_admin_flag_is_unchecked_and_member_fields_are_visible", () => {
    renderModal();
    expect(screen.getByRole("checkbox", ADMIN_CHECKBOX)).not.toBeChecked();
    expect(screen.getByLabelText("Área")).toBeInTheDocument();
  });

  it("test_new_user_modal_no_longer_renders_a_rol_select: el enum se retiró", () => {
    renderModal();
    expect(screen.queryByRole("combobox", { name: "Rol" })).not.toBeInTheDocument();
  });

  it("test_new_user_modal_renders_the_pending_until_first_login_note: the UI must not imply the account is ready to use", () => {
    renderModal();
    expect(screen.getByText(/se crea como pendiente/i)).toBeInTheDocument();
  });

  it("test_new_user_modal_no_longer_renders_an_activo_switch", () => {
    renderModal();
    expect(screen.queryByRole("switch", { name: "Activo" })).not.toBeInTheDocument();
  });

  it("test_new_user_modal_submit_is_disabled_with_no_fields_filled", () => {
    renderModal();
    expect(screen.getByTestId("new-user-modal-submit-btn")).toBeDisabled();
  });

  // Figma frame V2, D.3: sub-línea del checkbox de administrador.
  it("test_new_user_modal_renders_the_admin_checkbox_sub_line", () => {
    renderModal();
    expect(
      screen.getByText("Acceso completo a la plataforma, sin restricción de área")
    ).toBeInTheDocument();
  });
});

// ---------------------------------------------------------------------------
// UC-R1 — la disyunción, y que la UI no pueda armar la rama inválida
// ---------------------------------------------------------------------------

describe("NewUserModal — la marca de administrador (UC-R1)", () => {
  it("test_new_user_modal_checking_admin_hides_the_three_member_fields", async () => {
    const user = userEvent.setup();
    renderModal();

    await user.click(screen.getByRole("checkbox", ADMIN_CHECKBOX));

    // NO se muestran — no "se muestran deshabilitados": el cuerpo de un
    // administrador MUST NOT aceptar ninguno de los tres, así que un control
    // presente prometería una configuración que el servidor rechaza con 422.
    expect(screen.queryByLabelText("Área")).not.toBeInTheDocument();
    expect(screen.queryByLabelText("Nivel")).not.toBeInTheDocument();
    expect(screen.queryByLabelText("Sub-área")).not.toBeInTheDocument();
  });

  it("test_new_user_modal_checking_admin_clears_an_already_chosen_subject", async () => {
    const user = userEvent.setup();
    const onCreateUser = vi.fn().mockResolvedValue(undefined);
    renderModal({ onCreateUser });

    await fillIdentity(user);
    await user.selectOptions(screen.getByLabelText("Área"), "a-tech");
    await user.selectOptions(screen.getByLabelText("Nivel"), "l-tech-2");
    await user.click(screen.getByRole("checkbox", ADMIN_CHECKBOX));
    await user.click(screen.getByTestId("new-user-modal-submit-btn"));

    // La aserción de fondo: el cuerpo enviado NO arrastra los ids que el
    // usuario cree haber descartado al tildar la marca. Un campo oculto con
    // estado vivo es la forma más común de mandar exactamente eso.
    await waitFor(() =>
      expect(onCreateUser).toHaveBeenCalledWith({
        first_name: "Ana",
        last_name: "Pérez",
        email: "ana.perez@tekiio.com",
        is_admin: true,
        subject: { areaId: "", levelId: "", subareaId: "" },
      })
    );
  });

  it("test_new_user_modal_unchecking_admin_brings_the_member_fields_back_empty", async () => {
    const user = userEvent.setup();
    renderModal();

    await user.selectOptions(screen.getByLabelText("Área"), "a-tech");
    await user.click(screen.getByRole("checkbox", ADMIN_CHECKBOX));
    await user.click(screen.getByRole("checkbox", ADMIN_CHECKBOX));

    expect(screen.getByLabelText("Área")).toHaveValue("");
  });

  it("test_new_user_modal_admin_submit_needs_no_subject_at_all", async () => {
    const user = userEvent.setup();
    renderModal();

    await fillIdentity(user);
    await user.click(screen.getByRole("checkbox", ADMIN_CHECKBOX));

    expect(screen.getByTestId("new-user-modal-submit-btn")).toBeEnabled();
  });
});

describe("NewUserModal — el sujeto es OPCIONAL y el par es ATÓMICO", () => {
  it("test_new_user_modal_submit_enables_with_identity_and_no_subject", async () => {
    const user = userEvent.setup();
    renderModal();

    await fillIdentity(user);

    // Divergencia declarada de UC-R1: crear sin sujeto es válido y deja a la
    // persona en el mismo estado que un auto-aprovisionado.
    expect(screen.getByTestId("new-user-modal-submit-btn")).toBeEnabled();
  });

  it("test_new_user_modal_submit_is_blocked_by_an_area_without_its_level", async () => {
    const user = userEvent.setup();
    renderModal();

    await fillIdentity(user);
    await user.selectOptions(screen.getByLabelText("Área"), "a-tech");

    // El par incompleto es 422 en el servidor; acá el botón no se habilita, así
    // que el cuerpo inválido no es expresable desde la UI.
    expect(screen.getByTestId("new-user-modal-submit-btn")).toBeDisabled();
  });

  it("test_new_user_modal_submit_enables_once_the_pair_is_complete", async () => {
    const user = userEvent.setup();
    renderModal();

    await fillIdentity(user);
    await user.selectOptions(screen.getByLabelText("Área"), "a-tech");
    await user.selectOptions(screen.getByLabelText("Nivel"), "l-tech-1");

    expect(screen.getByTestId("new-user-modal-submit-btn")).toBeEnabled();
  });

  it.each([
    ["Nombre", "Apellido"],
    ["Apellido", "Nombre"],
  ])(
    "test_new_user_modal_submit_stays_disabled_without_%s",
    async (missing, present) => {
      const user = userEvent.setup();
      renderModal();

      await user.type(screen.getByLabelText(present), "Algo");
      await user.type(screen.getByLabelText("Email"), "ana.perez@tekiio.com");

      expect(screen.getByLabelText(missing)).toHaveValue("");
      expect(screen.getByTestId("new-user-modal-submit-btn")).toBeDisabled();
    }
  );

  it("test_new_user_modal_submit_stays_disabled_with_a_blank_email", async () => {
    const user = userEvent.setup();
    renderModal();

    await user.type(screen.getByLabelText("Nombre"), "Ana");
    await user.type(screen.getByLabelText("Apellido"), "Pérez");
    await user.type(screen.getByLabelText("Email"), "   ");

    expect(screen.getByTestId("new-user-modal-submit-btn")).toBeDisabled();
  });
});

describe("NewUserModal — el catálogo puede no estar disponible", () => {
  it("test_new_user_modal_says_why_the_member_fields_are_missing_instead_of_showing_empty_selects", () => {
    // `GET /areas` está gateado con `asignar_area_subarea_nivel` y el alta con
    // `crear_editar_desactivar_usuarios`: son claves DISTINTAS, así que un 403
    // del catálogo es un caso real, no defensivo. Tres selectores vacíos se
    // leerían como "no hay Áreas".
    renderModal({ areas: [], areasNotice: "No tenés permiso para ver las Áreas." });

    expect(screen.getByText("No tenés permiso para ver las Áreas.")).toBeInTheDocument();
    expect(screen.queryByLabelText("Área")).not.toBeInTheDocument();
  });

  it("test_new_user_modal_can_still_create_an_administrator_without_the_catalog", async () => {
    const user = userEvent.setup();
    renderModal({ areas: [], areasNotice: "No tenés permiso para ver las Áreas." });

    await fillIdentity(user);
    await user.click(screen.getByRole("checkbox", ADMIN_CHECKBOX));

    expect(screen.getByTestId("new-user-modal-submit-btn")).toBeEnabled();
  });
});

describe("NewUserModal — submitting state", () => {
  it("test_new_user_modal_submit_shows_pending_ui_and_disables_cancelar", async () => {
    const user = userEvent.setup();
    const { promise, resolve } = deferred<void>();
    const onCreateUser = vi.fn().mockReturnValue(promise);
    renderModal({ onCreateUser });

    await fillIdentity(user);
    await user.click(screen.getByTestId("new-user-modal-submit-btn"));

    const submitBtn = screen.getByTestId("new-user-modal-submit-btn");
    expect(submitBtn).toBeDisabled();
    expect(submitBtn).toHaveAttribute("aria-busy", "true");
    expect(submitBtn).toHaveTextContent("Creando...");
    expect(screen.getByRole("button", { name: /cancelar/i })).toBeDisabled();

    resolve();
    expect(await screen.findByText(/Usuario creado/)).toBeInTheDocument();
  });

  it("test_new_user_modal_submit_calls_on_create_user_with_the_identity_and_the_subject", async () => {
    const user = userEvent.setup();
    const onCreateUser = vi.fn().mockResolvedValue(undefined);
    renderModal({ onCreateUser });

    await fillIdentity(user);
    await user.selectOptions(screen.getByLabelText("Área"), "a-tech");
    await user.selectOptions(screen.getByLabelText("Nivel"), "l-tech-2");
    await user.selectOptions(screen.getByLabelText("Sub-área"), "s-plataforma");
    await user.click(screen.getByTestId("new-user-modal-submit-btn"));

    await waitFor(() =>
      expect(onCreateUser).toHaveBeenCalledWith({
        first_name: "Ana",
        last_name: "Pérez",
        email: "ana.perez@tekiio.com",
        is_admin: false,
        subject: { areaId: "a-tech", levelId: "l-tech-2", subareaId: "s-plataforma" },
      })
    );
  });
});

describe("NewUserModal — U-02a (UAT-54779): el alta no promete un mail", () => {
  it("test_new_user_modal_submit_button_says_crear_usuario_and_never_promises_an_invitation", () => {
    renderModal();
    expect(screen.getByTestId("new-user-modal-submit-btn")).toHaveTextContent("Crear usuario");
    const dialog = screen.getByRole("dialog");
    expect(dialog).not.toHaveTextContent(/invitaci[oó]n/i);
    expect(dialog).not.toHaveTextContent(/enviar|te enviamos|recibir[aá]/i);
  });

  it("test_new_user_modal_success_shows_the_google_login_link_instead_of_closing", async () => {
    const user = userEvent.setup();
    const onOpenChange = vi.fn();
    const onCreateUser = vi.fn().mockResolvedValue(undefined);
    renderModal({ onOpenChange, onCreateUser });

    await fillIdentity(user);
    await user.click(screen.getByTestId("new-user-modal-submit-btn"));

    const notice = await screen.findByTestId("new-user-modal-success");
    expect(notice).toHaveTextContent(
      "Usuario creado. Todavía no enviamos invitaciones por mail: avisale que ingrese con su cuenta de Google en"
    );
    expect(screen.getByTestId("new-user-modal-app-link")).toHaveTextContent(window.location.origin);
    // El formulario ya no está: no se puede reenviar el mismo alta por error.
    expect(screen.queryByTestId("new-user-modal-submit-btn")).not.toBeInTheDocument();
    expect(onOpenChange).not.toHaveBeenCalled();
  });

  it("test_new_user_modal_copiar_link_writes_the_url_and_says_copiado", async () => {
    const user = userEvent.setup();
    // Después de `setup()`: user-event instala su propio portapapeles.
    const writeText = vi.spyOn(navigator.clipboard, "writeText").mockResolvedValue(undefined);
    renderModal({ onCreateUser: vi.fn().mockResolvedValue(undefined) });

    await fillIdentity(user);
    await user.click(screen.getByTestId("new-user-modal-submit-btn"));
    await user.click(await screen.findByRole("button", { name: "Copiar link" }));

    expect(writeText).toHaveBeenCalledWith(window.location.origin);
    expect(await screen.findByRole("button", { name: "Copiado" })).toBeInTheDocument();
  });

  it("test_new_user_modal_copy_failure_keeps_the_link_visible", async () => {
    const user = userEvent.setup();
    vi.spyOn(navigator.clipboard, "writeText").mockRejectedValue(new Error("denied"));
    renderModal({ onCreateUser: vi.fn().mockResolvedValue(undefined) });

    await fillIdentity(user);
    await user.click(screen.getByTestId("new-user-modal-submit-btn"));
    await user.click(await screen.findByRole("button", { name: "Copiar link" }));

    expect(screen.queryByRole("button", { name: "Copiado" })).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Copiar link" })).toBeInTheDocument();
    expect(screen.getByTestId("new-user-modal-app-link")).toHaveTextContent(window.location.origin);
  });

  it("test_new_user_modal_listo_closes_the_modal", async () => {
    const user = userEvent.setup();
    const onOpenChange = vi.fn();
    renderModal({ onOpenChange, onCreateUser: vi.fn().mockResolvedValue(undefined) });

    await fillIdentity(user);
    await user.click(screen.getByTestId("new-user-modal-submit-btn"));
    await user.click(await screen.findByRole("button", { name: "Listo" }));

    expect(onOpenChange).toHaveBeenCalledWith(false);
  });

  it("test_new_user_modal_late_resolution_after_close_does_not_show_success", async () => {
    // Pregunta de diseño (b): una creación que resuelve con el modal cerrado
    // —Escape u overlay durante el envío— no puede dejar el éxito "pegado" en
    // el próximo alta, ni reabrir el modal.
    const user = userEvent.setup();
    const onOpenChange = vi.fn();
    const { promise, resolve } = deferred<void>();
    const onCreateUser = vi.fn().mockReturnValue(promise);
    const { rerender } = render(
      <NewUserModal open onOpenChange={onOpenChange} areas={AREAS} onCreateUser={onCreateUser} />
    );

    await fillIdentity(user);
    await user.click(screen.getByTestId("new-user-modal-submit-btn"));

    rerender(
      <NewUserModal
        open={false}
        onOpenChange={onOpenChange}
        areas={AREAS}
        onCreateUser={onCreateUser}
      />
    );
    rerender(
      <NewUserModal open onOpenChange={onOpenChange} areas={AREAS} onCreateUser={onCreateUser} />
    );
    resolve();
    await promise;
    await new Promise((r) => setTimeout(r, 0));

    expect(screen.queryByTestId("new-user-modal-success")).not.toBeInTheDocument();
    expect(screen.getByLabelText("Email")).toHaveValue("");
    expect(screen.getByTestId("new-user-modal-submit-btn")).toHaveTextContent("Crear usuario");
    expect(onOpenChange).not.toHaveBeenCalledWith(true);
  });

  it("test_new_user_modal_late_rejection_after_close_and_reopen_shows_no_error", async () => {
    // RELIABILITY-001: la rama de RECHAZO tiene su propia guarda de intento.
    // Un alta abandonada (cerrar durante el envío) que falla con el modal ya
    // reabierto no puede pintar su error sobre el formulario en blanco: el
    // usuario leería "Ya existe un usuario con ese email." sobre un alta que
    // todavía no envió.
    const user = userEvent.setup();
    const onOpenChange = vi.fn();
    const { promise, reject } = deferred<void>();
    const onCreateUser = vi.fn().mockReturnValue(promise);
    const { rerender } = render(
      <NewUserModal open onOpenChange={onOpenChange} areas={AREAS} onCreateUser={onCreateUser} />
    );

    await fillIdentity(user);
    await user.click(screen.getByTestId("new-user-modal-submit-btn"));

    rerender(
      <NewUserModal
        open={false}
        onOpenChange={onOpenChange}
        areas={AREAS}
        onCreateUser={onCreateUser}
      />
    );
    rerender(
      <NewUserModal open onOpenChange={onOpenChange} areas={AREAS} onCreateUser={onCreateUser} />
    );
    reject(new Error("Ya existe un usuario con ese email."));
    await promise.catch(() => undefined);
    await new Promise((r) => setTimeout(r, 0));

    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
    expect(screen.queryByText("Ya existe un usuario con ese email.")).not.toBeInTheDocument();
    expect(screen.getByLabelText("Email")).toHaveValue("");
    expect(screen.getByTestId("new-user-modal-submit-btn")).toHaveTextContent("Crear usuario");

    // Y el formulario reabierto sigue usable: el alta nueva sale con lo que se
    // tipeó ahora, no queda trabada por el intento viejo.
    await fillIdentity(user);
    expect(screen.getByTestId("new-user-modal-submit-btn")).toBeEnabled();
  });

  it("test_new_user_modal_reopen_after_success_shows_a_pristine_form", async () => {
    const user = userEvent.setup();
    const onCreateUser = vi.fn().mockResolvedValue(undefined);
    const { rerender } = render(
      <NewUserModal open onOpenChange={vi.fn()} areas={AREAS} onCreateUser={onCreateUser} />
    );
    await fillIdentity(user);
    await user.click(screen.getByTestId("new-user-modal-submit-btn"));
    await screen.findByTestId("new-user-modal-success");

    rerender(
      <NewUserModal open={false} onOpenChange={vi.fn()} areas={AREAS} onCreateUser={onCreateUser} />
    );
    rerender(
      <NewUserModal open onOpenChange={vi.fn()} areas={AREAS} onCreateUser={onCreateUser} />
    );

    expect(screen.queryByTestId("new-user-modal-success")).not.toBeInTheDocument();
    expect(screen.getByLabelText("Email")).toHaveValue("");
  });

  it("test_new_user_modal_success_text_follows_the_invitation_status", async () => {
    // usuarios-invitacion-y-borrado (5.3): el texto de éxito depende de lo que
    // la creación informa. Sólo `sent` afirma que se envió una invitación; los
    // tres muestran la URL seleccionable, "Copiar link" y "Listo".
    const origin = window.location.origin;
    const expected = {
      disabled: `Usuario creado. Todavía no enviamos invitaciones por mail: avisale que ingrese con su cuenta de Google en ${origin}.`,
      sent: "Usuario creado. Le enviamos una invitación a ana.perez@tekiio.com.",
      failed: `Usuario creado, pero no pudimos enviar la invitación. Podés reenviarla desde el detalle del usuario o pasarle este link: ${origin}`,
    } as const;

    for (const status of ["disabled", "sent", "failed"] as const) {
      const user = userEvent.setup();
      const onOpenChange = vi.fn();
      const { unmount } = renderModal({
        onOpenChange,
        onCreateUser: vi.fn().mockResolvedValue(status),
      });

      await fillIdentity(user);
      await user.click(screen.getByTestId("new-user-modal-submit-btn"));

      const notice = await screen.findByTestId("new-user-modal-success");
      expect(notice.textContent, status).toBe(expected[status]);
      if (status === "sent") {
        expect(notice).toHaveTextContent(/Le enviamos una invitación/);
      } else {
        expect(notice, status).not.toHaveTextContent(/Le enviamos|enviamos una invitación a/i);
      }
      expect(screen.getByTestId("new-user-modal-app-link"), status).toHaveTextContent(origin);
      expect(screen.getByRole("button", { name: "Copiar link" }), status).toBeInTheDocument();
      expect(screen.getByRole("button", { name: "Listo" }), status).toBeInTheDocument();
      expect(onOpenChange, status).not.toHaveBeenCalled();
      unmount();
    }
  });

  it("test_new_user_modal_shows_the_domain_rejection_built_from_allowed_domains", async () => {
    // El 422 `email_domain_not_allowed` se muestra EN EL FORMULARIO, con los
    // dominios armados desde `allowed_domains` (dos → "a o b"). Se decide por
    // `problem.code`, leído estructuralmente: el rechazo no es un `Error`.
    const user = userEvent.setup();
    const onOpenChange = vi.fn();
    const onCreateUser = vi.fn().mockRejectedValue({
      name: "ApiError",
      status: 422,
      detail: "Email domain not allowed.",
      problem: {
        status: 422,
        code: "email_domain_not_allowed",
        allowed_domains: ["tekiio.com", "tekiio.com.ar"],
      },
    });
    renderModal({ onOpenChange, onCreateUser });

    await user.type(screen.getByLabelText("Nombre"), "Persona");
    await user.type(screen.getByLabelText("Apellido"), "Externa");
    await user.type(screen.getByLabelText("Email"), "persona@gmail.com");
    await user.click(screen.getByTestId("new-user-modal-submit-btn"));

    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Solo se pueden dar de alta mails de tekiio.com o tekiio.com.ar."
    );
    // Sigue en el formulario, con lo tipeado, y sin estado de éxito.
    expect(screen.getByLabelText("Email")).toHaveValue("persona@gmail.com");
    expect(screen.queryByTestId("new-user-modal-success")).not.toBeInTheDocument();
    expect(onOpenChange).not.toHaveBeenCalled();
  });
});

describe("NewUserModal — error state", () => {
  it("test_new_user_modal_rejected_submit_shows_an_alert_and_stays_open", async () => {
    const user = userEvent.setup();
    const onOpenChange = vi.fn();
    const { promise, reject } = deferred<void>();
    const onCreateUser = vi.fn().mockReturnValue(promise);
    renderModal({ onOpenChange, onCreateUser });

    await fillIdentity(user);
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
    renderModal({ onCreateUser });

    await fillIdentity(user);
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
    renderModal({ onOpenChange, onCreateUser });

    await user.click(screen.getByRole("button", { name: /cancelar/i }));

    expect(onOpenChange).toHaveBeenCalledWith(false);
    expect(onCreateUser).not.toHaveBeenCalled();
  });
});

describe("NewUserModal — reopening resets to pristine", () => {
  it("test_new_user_modal_reopen_clears_a_previous_error_the_typed_values_and_the_subject", async () => {
    const user = userEvent.setup();
    const onCreateUser = vi.fn().mockRejectedValue(new Error("boom"));
    const { rerender } = render(
      <NewUserModal open onOpenChange={vi.fn()} areas={AREAS} onCreateUser={onCreateUser} />
    );

    await fillIdentity(user);
    await user.selectOptions(screen.getByLabelText("Área"), "a-tech");
    await user.selectOptions(screen.getByLabelText("Nivel"), "l-tech-1");
    await user.click(screen.getByTestId("new-user-modal-submit-btn"));
    await screen.findByRole("alert");

    rerender(
      <NewUserModal
        open={false}
        onOpenChange={vi.fn()}
        areas={AREAS}
        onCreateUser={onCreateUser}
      />
    );
    rerender(
      <NewUserModal open onOpenChange={vi.fn()} areas={AREAS} onCreateUser={onCreateUser} />
    );

    expect(screen.getByLabelText("Email")).toHaveValue("");
    expect(screen.getByLabelText("Área")).toHaveValue("");
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
  });
});

describe("NewUserModal — default onCreateUser (runtime harness, no injected mock)", () => {
  it("test_new_user_modal_default_on_create_user_resolves_and_shows_the_success_state", async () => {
    const user = userEvent.setup();
    const onOpenChange = vi.fn();
    renderModal({ onOpenChange });

    await fillIdentity(user);
    await user.click(screen.getByTestId("new-user-modal-submit-btn"));

    expect(await screen.findByTestId("new-user-modal-success")).toBeInTheDocument();
    expect(onOpenChange).not.toHaveBeenCalled();
  });
});
