/**
 * usersFilter.test.ts — Strict TDD (RED first).
 *
 * PR3b: el filtro pasa del ROL retirado al SUJETO. `GET /users` no tiene ningún
 * query param de filtrado, así que sigue siendo puro y del lado del cliente
 * sobre la lista ya traída (`useUsers`), misma forma que `lib/sourcesFilter.ts`:
 * puro y total — ninguna entrada, ni la lista vacía, tira o devuelve
 * `undefined`.
 *
 * `filterUsersByRole` MURIÓ con el enum. El eje viejo era UN valor ordenado por
 * usuario; el nuevo es una disyunción de tres estados —Administrador, Miembro de
 * un Área concreta, o sin asignar— y no es un renombre: "sin asignar" es un
 * valor FILTRABLE y `"none"` nunca lo fue (sólo aparecía bajo "Todos").
 */

import { describe, it, expect } from "vitest";
import {
  filterUsersBySubject,
  filterUsersBySearch,
  filterUsersByStatus,
  userStatusFilterOptions,
} from "@/lib/users/usersFilter";
import type { UserStatusFilterValue } from "@/lib/users/usersFilter";
import { invitationLineText } from "@/lib/users/invitationLine";
import { getUserStatusConfig } from "@/components/molecules/UserStatusPill";
import type { UserLabelResolvers } from "@/lib/users/usersSort";
import type { SubjectFilterValue } from "@/lib/users/userSubject";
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

const ADMIN_SUBJECT: UserSubject = { ...EMPTY_SUBJECT, is_admin: true };

function memberSubject(areaId: string, areaName: string): UserSubject {
  return {
    ...EMPTY_SUBJECT,
    area_id: areaId,
    area_name: areaName,
    level_id: `${areaId}-level-2`,
    level_number: 2,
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

const ADMIN = buildUser({ id: "admin", subject: ADMIN_SUBJECT });
const TECH = buildUser({ id: "tech", subject: memberSubject("a-tech", "Tecnología") });
const MKT = buildUser({ id: "mkt", subject: memberSubject("a-mkt", "Marketing") });
const UNASSIGNED = buildUser({ id: "nadie" });

describe("filterUsersBySubject", () => {
  it("test_filter_returns_every_user_when_the_filter_is_all", () => {
    const users = [ADMIN, TECH, MKT, UNASSIGNED];
    expect(filterUsersBySubject(users, "all")).toEqual(users);
  });

  it("test_filter_by_area_returns_only_the_members_of_that_area", () => {
    expect(filterUsersBySubject([ADMIN, TECH, MKT, UNASSIGNED], "area:a-tech")).toEqual([TECH]);
  });

  it("test_filter_by_area_matches_the_id_not_the_name: dos Áreas pueden llamarse parecido", () => {
    const homonym = buildUser({ id: "otro", subject: memberSubject("a-otro", "Tecnología") });
    expect(filterUsersBySubject([TECH, homonym], "area:a-tech")).toEqual([TECH]);
  });

  it("test_filter_by_admin_returns_only_administrators", () => {
    expect(filterUsersBySubject([ADMIN, TECH, UNASSIGNED], "admin")).toEqual([ADMIN]);
  });

  it("test_filter_by_unassigned_returns_the_users_without_a_subject", () => {
    // El filtro que la pantalla necesita más: es la lista de trabajo del
    // administrador —a quién le falta acceso— y antes de PR3b no existía porque
    // ese estado se dibujaba como una celda vacía.
    expect(filterUsersBySubject([ADMIN, TECH, UNASSIGNED], "unassigned")).toEqual([UNASSIGNED]);
  });

  it("test_filter_an_administrator_never_matches_an_area_filter", () => {
    // Un Admin no es de ningún Área (`users_subject_shape` garantiza que no
    // tiene Nivel), así que devolverlo bajo un filtro de Área afirmaría que sí.
    expect(filterUsersBySubject([ADMIN], "area:a-tech")).toEqual([]);
  });

  it("test_filter_returns_an_empty_array_when_nothing_matches: never throws, never returns undefined", () => {
    expect(filterUsersBySubject([TECH], "area:no-existe")).toEqual([]);
  });

  it("test_filter_returns_an_empty_array_for_an_empty_input_list", () => {
    expect(filterUsersBySubject([], "all")).toEqual([]);
  });
});

/**
 * P-10 — buscador general. Las etiquetas de Estado se INYECTAN (viven en
 * `UserStatusPill`, un componente), igual que `lib/sourcesFilter.ts`.
 */
const LABELS: UserLabelResolvers = {
  statusLabel: (status) =>
    ({ active: "Activo", inactive: "Inactivo", pending: "Pendiente" })[status],
};

const LUCIA = buildUser({
  id: "lucia",
  display_name: "Lucía Fernández",
  email: "lucia.fernandez@tekiio.com",
  subject: memberSubject("a-mkt", "Marketing"),
  status: "inactive",
});
const MARTIN = buildUser({
  id: "martin",
  display_name: "Martín Gómez",
  email: "martin.gomez@tekiio.com",
  subject: memberSubject("a-tech", "Tecnología"),
  status: "active",
});
const CAMILA = buildUser({
  id: "camila",
  display_name: "Camila Sosa",
  email: "camila.sosa@tekiio.com",
  subject: EMPTY_SUBJECT,
  status: "pending",
});
const SEARCH_USERS = [LUCIA, MARTIN, CAMILA];

describe("filterUsersBySearch", () => {
  it("test_filter_users_by_search_matches_every_visible_text_column", () => {
    // Nombre, Email, Acceso (etiqueta del sujeto) y Estado (etiqueta visible).
    expect(filterUsersBySearch(SEARCH_USERS, "Fernández", LABELS)).toEqual([LUCIA]);
    expect(filterUsersBySearch(SEARCH_USERS, "martin.gomez@", LABELS)).toEqual([MARTIN]);
    expect(filterUsersBySearch(SEARCH_USERS, "Tecnología", LABELS)).toEqual([MARTIN]);
    expect(filterUsersBySearch(SEARCH_USERS, "Sin asignar", LABELS)).toEqual([CAMILA]);
    expect(filterUsersBySearch(SEARCH_USERS, "Pendiente", LABELS)).toEqual([CAMILA]);
  });

  it("test_filter_users_by_search_ignores_accents_and_case", () => {
    expect(filterUsersBySearch(SEARCH_USERS, "lucia", LABELS)).toEqual([LUCIA]);
    expect(filterUsersBySearch(SEARCH_USERS, "MARTIN.GOMEZ", LABELS)).toEqual([MARTIN]);
    expect(filterUsersBySearch(SEARCH_USERS, "tecnologia", LABELS)).toEqual([MARTIN]);
    expect(filterUsersBySearch(SEARCH_USERS, "  INACTIVO ", LABELS)).toEqual([LUCIA]);
  });

  it("test_filter_users_by_search_with_a_blank_query_returns_every_user", () => {
    expect(filterUsersBySearch(SEARCH_USERS, "", LABELS)).toEqual(SEARCH_USERS);
    expect(filterUsersBySearch(SEARCH_USERS, "   ", LABELS)).toEqual(SEARCH_USERS);
    expect(filterUsersBySearch([], "lucia", LABELS)).toEqual([]);
  });

  it("test_filter_users_by_search_never_matches_raw_enum_values", () => {
    // `pending` es el valor crudo de Camila; en pantalla dice "Pendiente".
    expect(filterUsersBySearch(SEARCH_USERS, "pending", LABELS)).toEqual([]);
  });

  it("test_filter_users_by_search_matches_within_one_cell_never_across_two", () => {
    // "Sosa camila" no aparece en ninguna celda: unir campos lo haría matchear.
    expect(filterUsersBySearch(SEARCH_USERS, "sosa camila", LABELS)).toEqual([]);
  });

  it("test_filter_users_by_search_activo_also_matches_inactivo_by_design", () => {
    // RELIABILITY-002: el buscador es texto libre y matchea por SUBCADENA, así
    // que "activo" está dentro de "Inactivo". Es lo esperable en un buscador y
    // NO se cambia: para aislar "Activo" está el filtro "Estado".
    expect(filterUsersBySearch(SEARCH_USERS, "activo", LABELS)).toEqual([LUCIA, MARTIN]);
  });
});

/**
 * RELIABILITY-002 — filtro "Estado". Compara el VALOR (`active`, `pending`,
 * `inactive`) por igualdad exacta, nunca la etiqueta por subcadena: "Activo"
 * está dentro de "Inactivo" y `"active"` está dentro de `"inactive"`.
 */
describe("filterUsersByStatus", () => {
  it("test_filter_users_by_status_activo_isolates_active_users_only", () => {
    expect(filterUsersByStatus(SEARCH_USERS, "active")).toEqual([MARTIN]);
  });

  it("test_filter_users_by_status_matches_each_status_exactly", () => {
    expect(filterUsersByStatus(SEARCH_USERS, "inactive")).toEqual([LUCIA]);
    expect(filterUsersByStatus(SEARCH_USERS, "pending")).toEqual([CAMILA]);
  });

  it("test_filter_users_by_status_todos_returns_every_user", () => {
    expect(filterUsersByStatus(SEARCH_USERS, "all")).toEqual(SEARCH_USERS);
    expect(filterUsersByStatus([], "active")).toEqual([]);
  });

  it("test_filter_users_by_status_combines_with_subject_and_search", () => {
    // Las tres condiciones con AND, en el mismo orden que `UsersTableSection`.
    const PAULA = buildUser({
      id: "paula",
      display_name: "Paula Gómez",
      email: "paula.gomez@tekiio.com",
      subject: memberSubject("a-tech", "Tecnología"),
      status: "inactive",
    });
    const users = [...SEARCH_USERS, PAULA];
    const apply = (subject: SubjectFilterValue, status: UserStatusFilterValue, query: string) =>
      filterUsersBySearch(
        filterUsersByStatus(filterUsersBySubject(users, subject), status),
        query,
        LABELS
      );

    expect(apply("area:a-tech", "all", "gomez")).toEqual([MARTIN, PAULA]);
    expect(apply("area:a-tech", "active", "gomez")).toEqual([MARTIN]);
    expect(apply("area:a-tech", "inactive", "gomez")).toEqual([PAULA]);
    expect(apply("area:a-mkt", "active", "")).toEqual([]);
  });
});

describe("userStatusFilterOptions", () => {
  it("test_user_status_filter_options_are_the_closed_set_with_the_pill_labels", () => {
    // Las etiquetas salen de `getUserStatusConfig` —las mismas que muestra el
    // `UserStatusPill` de la fila—, no de una lista nueva escrita a mano.
    const pillLabels: UserLabelResolvers = {
      statusLabel: (status) => getUserStatusConfig(status).label,
    };
    expect(userStatusFilterOptions(pillLabels)).toEqual([
      { value: "all", label: "Todos los estados" },
      { value: "active", label: "Activo" },
      { value: "pending", label: "Pendiente" },
      { value: "inactive", label: "Inactivo" },
    ]);
  });
});

// ---------------------------------------------------------------------------
// usuarios-invitacion-y-borrado (5.6) — la línea de invitación es informativa
// frontend-app-shell §la-fila-de-un-pending-muestra-el-estado-de-su-invitacion
// ---------------------------------------------------------------------------

describe("filterUsersBySearch — la línea de invitación no se busca", () => {
  it("test_filter_users_by_search_ignores_the_invitation_line", () => {
    const failed = buildUser({
      id: "pedro",
      display_name: "Pedro Paz",
      email: "pedro.paz@tekiio.com",
      status: "pending",
      invitation: { last_sent_at: "2026-10-05T12:00:00Z", sends_last_24h: 1, last_error: "rejected" },
    });
    const sent = buildUser({
      id: "rosa",
      display_name: "Rosa Ruiz",
      email: "rosa.ruiz@tekiio.com",
      status: "pending",
      invitation: { last_sent_at: "2026-10-05T12:00:00Z", sends_last_24h: 1, last_error: null },
    });
    const users = [failed, sent];

    // Control anti-vacuidad: esas filas SÍ muestran la línea que se busca.
    expect(invitationLineText(failed)).toBe("Invitación no enviada");
    expect(invitationLineText(sent)).toBe("Invitación enviada el 05/10");

    expect(filterUsersBySearch(users, "no enviada", LABELS)).toEqual([]);
    expect(filterUsersBySearch(users, "Invitación", LABELS)).toEqual([]);
    expect(filterUsersBySearch(users, "05/10", LABELS)).toEqual([]);
    // Y las filas siguen encontrándose por lo que el buscador sí lee.
    expect(filterUsersBySearch(users, "Pendiente", LABELS)).toEqual(users);
    expect(filterUsersBySearch(users, "pedro.paz", LABELS)).toEqual([failed]);
  });
});
