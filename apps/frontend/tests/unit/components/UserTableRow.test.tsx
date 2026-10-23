/**
 * UserTableRow.test.tsx — Strict TDD (RED first).
 *
 * Una fila de la tabla "Usuarios": Nombre / Email / **Acceso** (el SUJETO, texto
 * plano sin chip — verificado contra el markup de la fila de Figma) / Estado
 * (`UserStatusPill`) / la acción de la última columna.
 *
 * PR3b: LA COLUMNA DE ROL MURIÓ Y LA REEMPLAZA EL SUJETO
 * -------------------------------------------------------
 * La versión anterior renderizaba `ROLE_LABELS[user.role]`, y `role` es un campo
 * que `UserManagementItem` dejó de emitir en PR2b: la expresión era
 * `ROLE_LABELS[undefined]` → `undefined`, que React dibuja como **celda vacía**.
 * Degradaba en silencio, y el silencio es el defecto: un usuario sin sujeto es
 * el estado normal de un alta self-service, así que la celda en blanco era
 * exactamente el caso que había que ver.
 *
 * "Acceso" y no "Sujeto" como encabezado: "sujeto" es vocabulario del modelo, y
 * lo que la columna responde para las tres formas —Administrador, Área+Nivel, o
 * nada todavía— es a qué tiene acceso esta persona.
 */

import { describe, it, expect, vi } from "vitest";
import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { UserTableRow } from "@/components/molecules/UserTableRow";
import type { UserSubject } from "@/types/api";
import type { UserRecord } from "@/types/users";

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

function memberSubject(overrides: Partial<UserSubject> = {}): UserSubject {
  return {
    ...EMPTY_SUBJECT,
    area_id: "area-tech",
    area_name: "Tecnología",
    level_id: "level-2",
    level_number: 2,
    ...overrides,
  };
}

function buildUser(overrides: Partial<UserRecord> = {}): UserRecord {
  return {
    id: "user-1",
    display_name: "Sofía Ramírez",
    email: "sofia.ramirez@tekiio.com",
    status: "active",
    subject: EMPTY_SUBJECT,
    invitation: null,
    ...overrides,
  };
}

/** Every row is real tabular data — wrap it the way its UsersTable consumer will. */
function renderRow(user: UserRecord, onEditUser?: (user: UserRecord) => void) {
  return render(
    <table>
      <tbody>
        <UserTableRow user={user} onEditUser={onEditUser} />
      </tbody>
    </table>
  );
}

describe("UserTableRow", () => {
  it("test_user_table_row_renders_name_and_email", () => {
    renderRow(
      buildUser({ display_name: "Lucía Fernández", email: "lucia.fernandez@tekiio.com" })
    );

    expect(screen.getByText("Lucía Fernández")).toBeInTheDocument();
    expect(screen.getByText("lucia.fernandez@tekiio.com")).toBeInTheDocument();
  });

  it("test_user_table_row_renders_the_subject_as_plain_text_not_a_badge: verified against the Figma row markup", () => {
    renderRow(buildUser({ subject: memberSubject({ level_alias: "Jefatura" }) }));

    const cell = screen.getByTestId("user-table-row-subject");
    expect(cell).toHaveTextContent("Tecnología — Jefatura");
    expect(cell.querySelector('[data-testid^="status-badge"]')).toBeNull();
  });

  it("test_user_table_row_labels_an_administrator_as_administrador", () => {
    renderRow(buildUser({ subject: { ...EMPTY_SUBJECT, is_admin: true } }));

    const cell = screen.getByTestId("user-table-row-subject");
    expect(cell).toHaveTextContent("Administrador");
    expect(cell).toHaveAttribute("data-subject-state", "admin");
  });

  it("test_user_table_row_falls_back_to_the_level_number_without_an_alias", () => {
    renderRow(buildUser({ subject: memberSubject({ level_number: 3, level_alias: null }) }));
    expect(screen.getByTestId("user-table-row-subject")).toHaveTextContent(
      "Tecnología — Nivel 3"
    );
  });

  // ---------------------------------------------------------------------------
  // El caso que la celda vacía escondía. Tres aserciones distintas y ninguna
  // redundante: el TEXTO (nadie ve un `undefined`), el ESTADO estructural (una
  // señal que no depende de la copia) y el MOTIVO (por qué le falta acceso).
  // ---------------------------------------------------------------------------

  it("test_user_table_row_shows_an_explicit_signal_for_a_user_without_a_subject", () => {
    renderRow(buildUser({ subject: EMPTY_SUBJECT }));

    const cell = screen.getByTestId("user-table-row-subject");
    expect(cell).toHaveTextContent("Sin asignar");
    expect(cell).toHaveAttribute("data-subject-state", "unassigned");
  });

  it("test_user_table_row_never_renders_an_empty_subject_cell: el defecto exacto de PR2b", () => {
    // La aserción es sobre el TEXTO RENDERIZADO, no sobre el dato: la versión
    // anterior tenía el dato (un `undefined`) y renderizaba nada. Un `textContent`
    // vacío es lo único que distingue los dos casos.
    renderRow(buildUser({ subject: EMPTY_SUBJECT }));
    const cell = screen.getByTestId("user-table-row-subject");
    expect(cell.textContent?.trim()).not.toBe("");
    expect(cell.textContent).not.toContain("undefined");
  });

  it("test_user_table_row_explains_why_a_user_without_a_subject_has_no_access", () => {
    renderRow(buildUser({ subject: EMPTY_SUBJECT }));
    expect(screen.getByTestId("user-table-row-subject")).toHaveAccessibleDescription(
      /sin acceso/i
    );
  });

  it("test_user_table_row_marks_an_assigned_member_as_such: la señal distingue, no decora", () => {
    // Sin este control, `data-subject-state="unassigned"` constante haría verde
    // al test de arriba sin distinguir nada.
    renderRow(buildUser({ subject: memberSubject() }));
    expect(screen.getByTestId("user-table-row-subject")).toHaveAttribute(
      "data-subject-state",
      "member"
    );
  });

  it("test_user_table_row_renders_the_status_pill_for_every_variant", () => {
    renderRow(buildUser({ status: "inactive" }));
    expect(screen.getByTestId("user-status-pill-inactive")).toHaveTextContent("Inactivo");
  });

  it("test_user_table_row_renders_as_a_table_row_with_five_cells", () => {
    renderRow(buildUser());
    const row = screen.getByTestId("user-table-row");

    expect(row.tagName).toBe("TR");
    expect(within(row).getAllByRole("cell")).toHaveLength(5);
  });

  it("test_user_table_row_tags_the_row_with_the_users_id", () => {
    renderRow(buildUser({ id: "user-xyz" }));
    expect(screen.getByTestId("user-table-row")).toHaveAttribute("data-user-id", "user-xyz");
  });

  // ---------------------------------------------------------------------------
  // PR3b unidad 5: la acción de la última columna abre "Asignar acceso"
  // (`EditUserModal`, `PATCH /users/{id}` ya existe desde 3b.4) — deshabilitada
  // sólo cuando el caller no le inyecta `onEditUser` (mismo idioma que D.3:
  // "disabled" sigue a la ausencia de handler, no a un estado fijo).
  // ---------------------------------------------------------------------------

  it("test_user_table_row_edit_action_is_disabled_without_a_handler", () => {
    renderRow(buildUser({ display_name: "Sin handler" }));

    const button = screen.getByRole("button", { name: /asignar acceso a sin handler/i });
    expect(button).toBeDisabled();
  });

  it("test_user_table_row_edit_action_click_has_no_effect_without_a_handler", async () => {
    const user = userEvent.setup();
    renderRow(buildUser({ display_name: "Sin handler" }));

    const button = screen.getByRole("button", { name: /asignar acceso a sin handler/i });
    await user.click(button);

    expect(button).toBeDisabled();
  });

  it("test_user_table_row_edit_action_is_enabled_and_calls_onEditUser_with_the_row_user", async () => {
    const user = userEvent.setup();
    const onEditUser = vi.fn();
    const target = buildUser({ id: "user-9", display_name: "Con handler" });
    renderRow(target, onEditUser);

    const button = screen.getByRole("button", { name: "Asignar acceso a Con handler" });
    expect(button).toBeEnabled();

    await user.click(button);

    expect(onEditUser).toHaveBeenCalledTimes(1);
    expect(onEditUser).toHaveBeenCalledWith(target);
  });
});

// ---------------------------------------------------------------------------
// usuarios-invitacion-y-borrado (5.6) — el estado de la invitación de un pending
// frontend-app-shell §la-fila-de-un-pending-muestra-el-estado-de-su-invitacion
// ---------------------------------------------------------------------------

describe("UserTableRow — estado de la invitación", () => {
  it("test_user_table_row_shows_the_invitation_state_under_the_status_pill_only_for_pending", () => {
    // Mediodía UTC: el 05/10 es el 05/10 en cualquier zona horaria de la región.
    const SENT_AT = "2026-10-05T12:00:00Z";
    const cases: Array<[string, UserRecord, string | null]> = [
      [
        "pending con error: gana el error",
        buildUser({
          status: "pending",
          invitation: { last_sent_at: SENT_AT, sends_last_24h: 1, last_error: "rejected" },
        }),
        "Invitación no enviada",
      ],
      [
        "pending enviado",
        buildUser({
          status: "pending",
          invitation: { last_sent_at: SENT_AT, sends_last_24h: 1, last_error: null },
        }),
        "Invitación enviada el 05/10",
      ],
      [
        "pending sin envíos",
        buildUser({
          status: "pending",
          invitation: { last_sent_at: null, sends_last_24h: 0, last_error: null },
        }),
        null,
      ],
      ["pending sin estado de invitación", buildUser({ status: "pending", invitation: null }), null],
      [
        // El backend manda `null` para un no-pending; aunque llegara un estado,
        // la línea es SOLO de `pending`.
        "active",
        buildUser({
          status: "active",
          invitation: { last_sent_at: SENT_AT, sends_last_24h: 1, last_error: "rejected" },
        }),
        null,
      ],
    ];

    for (const [label, record, expected] of cases) {
      const { unmount } = renderRow(record);
      const pill = screen.getByText(record.status === "pending" ? "Pendiente" : "Activo");
      const statusCell = pill.closest("td") as HTMLElement;
      expect(statusCell, label).not.toBeNull();

      if (expected === null) {
        expect(screen.queryByTestId("user-table-row-invitation"), label).not.toBeInTheDocument();
        expect(screen.queryByText(/Invitación/), label).not.toBeInTheDocument();
      } else {
        // DEBAJO del pill: en la misma celda de Estado, no en otra columna.
        const line = within(statusCell).getByTestId("user-table-row-invitation");
        expect(line.textContent, label).toBe(expected);
      }
      unmount();
    }
  });
});
