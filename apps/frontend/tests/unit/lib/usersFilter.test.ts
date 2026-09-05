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
import { filterUsersBySubject } from "@/lib/users/usersFilter";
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
