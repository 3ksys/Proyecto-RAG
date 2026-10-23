/**
 * usersSort.test.ts — Strict TDD (RED first).
 *
 * P-10: orden por columna de la tabla "Usuarios", mismo contrato que
 * `lib/sourcesSort.ts`: puro, estable, por etiqueta VISIBLE, y sin clave de
 * orden respeta el orden de llegada de `GET /users` (`ORDER BY u.email`).
 */

import { describe, it, expect } from "vitest";
import {
  sortUsers,
  toggleUsersSort,
  DEFAULT_USERS_VIEW,
  type UserLabelResolvers,
  type UserSortKey,
} from "@/lib/users/usersSort";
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

function memberSubject(areaId: string, areaName: string): UserSubject {
  return {
    ...EMPTY_SUBJECT,
    area_id: areaId,
    area_name: areaName,
    level_id: `${areaId}-level-2`,
    level_number: 2,
  };
}

const LABELS: UserLabelResolvers = {
  statusLabel: (status) =>
    ({ active: "Activo", inactive: "Inactivo", pending: "Pendiente" })[status],
};

// Orden de LLEGADA deliberadamente distinto de cualquier orden por columna.
const ZOE: UserRecord = {
  id: "zoe",
  display_name: "Zoe Ávila",
  email: "b.zoe@tekiio.com",
  subject: memberSubject("a-tech", "Tecnología"),
  status: "pending",
  invitation: null,
};
const ANA: UserRecord = {
  id: "ana",
  display_name: "Ana Ruiz",
  email: "d.ana@tekiio.com",
  subject: { ...EMPTY_SUBJECT, is_admin: true },
  status: "inactive",
  invitation: null,
};
const ELENA: UserRecord = {
  id: "elena",
  display_name: "Élena Paz",
  email: "a.elena@tekiio.com",
  subject: EMPTY_SUBJECT,
  status: "active",
  invitation: null,
};
const BRUNO: UserRecord = {
  id: "bruno",
  display_name: "Bruno Díaz",
  email: "c.bruno@tekiio.com",
  subject: memberSubject("a-mkt", "Marketing"),
  status: "active",
  invitation: null,
};
const FETCH_ORDER = [ZOE, ANA, ELENA, BRUNO];

const ids = (users: UserRecord[]) => users.map((u) => u.id);

describe("sortUsers", () => {
  it("test_sort_users_null_key_keeps_the_fetch_order", () => {
    const result = sortUsers(FETCH_ORDER, null, "asc", LABELS);
    expect(ids(result)).toEqual(["zoe", "ana", "elena", "bruno"]);
    // Puro: devuelve un array NUEVO y no toca el del llamante.
    expect(result).not.toBe(FETCH_ORDER);
  });

  it("test_sort_users_orders_each_column_ascending_and_descending", () => {
    const expectedAsc: Record<UserSortKey, string[]> = {
      // Collator `es`: "Élena" va entre "Bruno" y "Zoe", no después de la "z".
      display_name: ["ana", "bruno", "elena", "zoe"],
      email: ["elena", "zoe", "bruno", "ana"],
      // Administrador < Marketing — Nivel 2 < Sin asignar < Tecnología — Nivel 2
      subject: ["ana", "bruno", "elena", "zoe"],
      // Activo (Bruno, Élena por desempate) < Inactivo < Pendiente
      status: ["bruno", "elena", "ana", "zoe"],
    };
    for (const key of Object.keys(expectedAsc) as UserSortKey[]) {
      expect(ids(sortUsers(FETCH_ORDER, key, "asc", LABELS)), `${key} asc`).toEqual(
        expectedAsc[key]
      );
    }
    expect(ids(sortUsers(FETCH_ORDER, "display_name", "desc", LABELS))).toEqual([
      "zoe",
      "elena",
      "bruno",
      "ana",
    ]);
    expect(ids(sortUsers(FETCH_ORDER, "email", "desc", LABELS))).toEqual([
      "ana",
      "bruno",
      "zoe",
      "elena",
    ]);
    expect(ids(sortUsers(FETCH_ORDER, "subject", "desc", LABELS))).toEqual([
      "zoe",
      "elena",
      "bruno",
      "ana",
    ]);
  });

  it("test_sort_users_status_sorts_by_visible_label_not_raw_enum", () => {
    // Por enum crudo: active < inactive < pending — coincide; por eso el caso
    // que distingue es la dirección y el desempate. Se fija la etiqueta: con
    // "Pendiente" renombrado a "En espera" el orden tiene que cambiar.
    const renamed: UserLabelResolvers = {
      statusLabel: (status) =>
        ({ active: "Activo", inactive: "Inactivo", pending: "En espera" })[status],
    };
    expect(ids(sortUsers(FETCH_ORDER, "status", "asc", renamed))).toEqual([
      "bruno",
      "elena",
      "zoe",
      "ana",
    ]);
  });

  it("test_sort_users_breaks_ties_by_name_ascending_in_both_directions", () => {
    // Bruno y Élena están los dos "Activo": el desempate por nombre NO se invierte.
    expect(ids(sortUsers(FETCH_ORDER, "status", "desc", LABELS))).toEqual([
      "zoe",
      "ana",
      "bruno",
      "elena",
    ]);
  });
});

describe("toggleUsersSort", () => {
  it("test_toggle_users_sort_cycles_asc_desc_unsorted", () => {
    const first = toggleUsersSort(DEFAULT_USERS_VIEW, "display_name");
    expect(first).toMatchObject({ sortKey: "display_name", sortDirection: "asc" });
    const second = toggleUsersSort(first, "display_name");
    expect(second).toMatchObject({ sortKey: "display_name", sortDirection: "desc" });
    const third = toggleUsersSort(second, "display_name");
    expect(third).toMatchObject({ sortKey: null, sortDirection: "asc" });
  });

  it("test_toggle_users_sort_switching_column_starts_ascending_and_keeps_the_search", () => {
    const view = { ...DEFAULT_USERS_VIEW, search: "ana", sortKey: "email" as const, sortDirection: "desc" as const };
    expect(toggleUsersSort(view, "status")).toEqual({
      search: "ana",
      sortKey: "status",
      sortDirection: "asc",
    });
  });

  it("test_default_users_view_is_unsorted_with_an_empty_search", () => {
    expect(DEFAULT_USERS_VIEW).toEqual({ search: "", sortKey: null, sortDirection: "asc" });
  });
});
