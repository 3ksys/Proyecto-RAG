/**
 * userSubject.test.ts — Strict TDD (RED first).
 *
 * PR3b. El SUJETO de un usuario —Administrador, o Área + Nivel, o **todavía
 * ninguno**— y las opciones de FILTRO derivadas de las filas ya cargadas.
 *
 * LOS TRES ESTADOS SON REALES Y HAY QUE DISTINGUIRLOS
 * ---------------------------------------------------
 * El tercero es el que la pantalla dibujaba en blanco: `GET /users` usa
 * `LEFT JOIN` a propósito porque un usuario sin sujeto es el estado NORMAL de
 * un alta self-service, y si se ve vacío el único que puede arreglarlo no se da
 * cuenta. "Sin asignar" no es un placeholder: es la única señal de que a esa
 * persona le falta acceso.
 *
 * LA TRAMPA DE DERIVACIÓN QUE ESTE ARCHIVO FIJA
 * ----------------------------------------------
 * Las opciones de **filtro** SE derivan de la lista cargada, y es correcto:
 * sólo se puede filtrar lo que se cargó. Las opciones **asignables** NO —salen
 * de `GET /areas` (`useAreas`)—, porque derivadas de la lista la primera
 * persona de un Área no sería creable nunca y un Área nueva sería invisible.
 * Las dos derivaciones se ven iguales y sólo una es válida.
 */

import { describe, it, expect } from "vitest";
import {
  ADMIN_SUBJECT_LABEL,
  UNASSIGNED_SUBJECT_LABEL,
  levelDisplayName,
  subjectFilterOptions,
  subjectLabel,
  subjectState,
} from "@/lib/users/userSubject";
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

function member(overrides: Partial<UserSubject> = {}): UserSubject {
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

describe("subjectState — los tres estados, distinguibles", () => {
  it("test_subject_state_admin", () => {
    expect(subjectState({ ...EMPTY_SUBJECT, is_admin: true })).toBe("admin");
  });

  it("test_subject_state_member", () => {
    expect(subjectState(member())).toBe("member");
  });

  it("test_subject_state_unassigned_is_a_real_state_not_an_error", () => {
    expect(subjectState(EMPTY_SUBJECT)).toBe("unassigned");
  });

  it("test_subject_state_a_subarea_alone_is_still_unassigned: el Nivel es la identidad funcional", () => {
    // El backend rechaza una Sub-área sola con 422, pero una fila vieja podría
    // tenerla. Sin Nivel no hay NINGÚN grant posible (`level_area_access` está
    // keyeada por `(área, nivel)`), así que mostrarla como Miembro prometería
    // un acceso inexistente.
    expect(
      subjectState({ ...EMPTY_SUBJECT, subarea_id: "sa-1", subarea_name: "Plataforma" })
    ).toBe("unassigned");
  });
});

describe("levelDisplayName — el alias gana sobre el número, y ninguno se inventa", () => {
  it("test_level_display_name_prefers_the_alias", () => {
    expect(levelDisplayName(2, "Jefatura")).toBe("Jefatura");
  });

  it("test_level_display_name_falls_back_to_the_number", () => {
    expect(levelDisplayName(3, null)).toBe("Nivel 3");
  });

  it("test_level_display_name_ignores_a_blank_alias: una cadena vacía no es un nombre", () => {
    expect(levelDisplayName(1, "")).toBe("Nivel 1");
  });
});

describe("subjectLabel", () => {
  it("test_subject_label_admin", () => {
    expect(subjectLabel({ ...EMPTY_SUBJECT, is_admin: true })).toBe(ADMIN_SUBJECT_LABEL);
    expect(ADMIN_SUBJECT_LABEL).toBe("Administrador");
  });

  it("test_subject_label_member_uses_the_area_and_the_level_alias", () => {
    expect(subjectLabel(member({ level_alias: "Jefatura" }))).toBe("Tecnología — Jefatura");
  });

  it("test_subject_label_member_without_alias_uses_the_level_number", () => {
    expect(subjectLabel(member({ level_number: 3, level_alias: null }))).toBe(
      "Tecnología — Nivel 3"
    );
  });

  it("test_subject_label_unassigned_is_explicit_never_an_empty_string", () => {
    // El defecto que esto cierra: `ROLE_LABELS[undefined]` era `undefined`, que
    // React dibuja como celda VACÍA. Una celda vacía no le dice a nadie que
    // falta asignar acceso.
    const label = subjectLabel(EMPTY_SUBJECT);
    expect(label).toBe(UNASSIGNED_SUBJECT_LABEL);
    expect(label.trim().length).toBeGreaterThan(0);
  });

  it("test_subject_label_a_member_without_area_name_still_names_its_level", () => {
    // Payload roto (el backend DERIVA el nombre del Área del JOIN, así que no
    // debería pasar). Aun así: mejor "Nivel 2" que "null — Nivel 2".
    expect(subjectLabel(member({ area_name: null }))).toBe("Nivel 2");
  });
});

describe("subjectFilterOptions — DERIVADAS de las filas cargadas", () => {
  it("test_filter_options_always_offer_todos_even_for_an_empty_list", () => {
    expect(subjectFilterOptions([])).toEqual([{ value: "all", label: "Todos" }]);
  });

  it("test_filter_options_offer_one_entry_per_distinct_area_sorted_by_name", () => {
    const users = [
      buildUser({ id: "1", subject: member({ area_id: "b", area_name: "Tecnología" }) }),
      buildUser({ id: "2", subject: member({ area_id: "a", area_name: "Marketing" }) }),
      buildUser({ id: "3", subject: member({ area_id: "b", area_name: "Tecnología" }) }),
    ];
    expect(subjectFilterOptions(users)).toEqual([
      { value: "all", label: "Todos" },
      { value: "area:a", label: "Marketing" },
      { value: "area:b", label: "Tecnología" },
    ]);
  });

  it("test_filter_options_offer_administrador_only_when_some_row_is_admin", () => {
    const withoutAdmin = [buildUser({ subject: member() })];
    expect(subjectFilterOptions(withoutAdmin).map((o) => o.value)).not.toContain("admin");

    const withAdmin = [
      ...withoutAdmin,
      buildUser({ id: "2", subject: { ...EMPTY_SUBJECT, is_admin: true } }),
    ];
    expect(subjectFilterOptions(withAdmin).map((o) => o.value)).toContain("admin");
  });

  it("test_filter_options_offer_sin_asignar_only_when_some_row_has_no_subject", () => {
    const assigned = [buildUser({ subject: member() })];
    expect(subjectFilterOptions(assigned).map((o) => o.value)).not.toContain("unassigned");

    const withUnassigned = [...assigned, buildUser({ id: "2" })];
    const options = subjectFilterOptions(withUnassigned);
    expect(options).toContainEqual({ value: "unassigned", label: UNASSIGNED_SUBJECT_LABEL });
  });

  it("test_filter_options_never_invent_an_area_nobody_has: es la razón por la que el ALTA no puede usar esto", () => {
    // La aserción de fondo del archivo. Este resultado es CORRECTO para
    // filtrar y CATASTRÓFICO para asignar: si el alta derivara sus opciones de
    // acá, "Marketing" no existiría hasta que alguien de Marketing ya
    // estuviera cargado — o sea que la primera persona de un Área no sería
    // creable nunca.
    const users = [buildUser({ subject: member({ area_id: "b", area_name: "Tecnología" }) })];
    const labels = subjectFilterOptions(users).map((o) => o.label);
    expect(labels).toEqual(["Todos", "Tecnología"]);
    expect(labels).not.toContain("Marketing");
  });
});
