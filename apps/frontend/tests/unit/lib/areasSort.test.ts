/**
 * areasSort.test.ts — Strict TDD (RED first). areas-eliminar-y-ordenar, unidad G1.
 *
 * Spec: areas-folders-levels §la-lista-de-areas-se-ordena-por-cualquier-columna.
 */

import { describe, it, expect } from "vitest";
import {
  DEFAULT_AREAS_SORT,
  sortAreas,
  toggleAreasSort,
} from "@/lib/areas/areasSort";
import type { Area } from "@/types/api";

function area(id: string, name: string, subareas = 0, linked = 0): Area {
  return {
    id,
    name,
    levels: [],
    subareas: Array.from({ length: subareas }, (_, i) => ({ id: `${id}-s${i}`, name: `S${i}` })),
    folders_linked_count: linked,
  };
}

const names = (rows: Area[]) => rows.map((a) => a.name);

describe("sortAreas", () => {
  it("test_areas_default_order_is_name_ascending_accent_and_case_insensitive", () => {
    expect(DEFAULT_AREAS_SORT).toEqual({ key: "name", direction: "asc" });

    const rows = [area("1", "Zeta"), area("2", "Área 10"), area("3", "Bodega"), area("4", "área 2")];
    expect(names(sortAreas(rows, DEFAULT_AREAS_SORT))).toEqual([
      "área 2",
      "Área 10",
      "Bodega",
      "Zeta",
    ]);

    expect(names(sortAreas(rows, { key: "name", direction: "desc" }))).toEqual([
      "Zeta",
      "Bodega",
      "Área 10",
      "área 2",
    ]);
  });

  it("test_areas_numeric_columns_sort_by_count_with_name_ascending_ties", () => {
    const rows = [
      area("1", "Delta", 2, 3),
      area("2", "alfa", 0, 1),
      area("3", "Charlie", 2, 1),
      area("4", "Bravo", 1, 3),
      area("5", "Echo", 0, 0),
    ];

    expect(names(sortAreas(rows, { key: "subareas", direction: "asc" }))).toEqual([
      "alfa",
      "Echo",
      "Bravo",
      "Charlie",
      "Delta",
    ]);
    // Descendente: la cantidad se invierte, el desempate por nombre NO.
    expect(names(sortAreas(rows, { key: "subareas", direction: "desc" }))).toEqual([
      "Charlie",
      "Delta",
      "Bravo",
      "alfa",
      "Echo",
    ]);

    expect(names(sortAreas(rows, { key: "connection", direction: "asc" }))).toEqual([
      "Echo",
      "alfa",
      "Charlie",
      "Bravo",
      "Delta",
    ]);
    expect(names(sortAreas(rows, { key: "connection", direction: "desc" }))).toEqual([
      "Bravo",
      "Delta",
      "alfa",
      "Charlie",
      "Echo",
    ]);
  });

  it("test_areas_sort_equal_names_are_stable_by_id_in_both_directions", () => {
    const rows = [area("b", "ventas"), area("a", "Ventas")];
    expect(sortAreas(rows, DEFAULT_AREAS_SORT).map((a) => a.id)).toEqual(["a", "b"]);
    expect(sortAreas(rows, { key: "name", direction: "desc" }).map((a) => a.id)).toEqual(["a", "b"]);
    expect(sortAreas([...rows].reverse(), DEFAULT_AREAS_SORT).map((a) => a.id)).toEqual(["a", "b"]);
  });

  it("test_areas_sort_returns_a_new_array_and_does_not_mutate_its_input", () => {
    const rows = [area("1", "Zeta"), area("2", "Alfa")];
    const snapshot = [...rows];
    const sorted = sortAreas(rows, DEFAULT_AREAS_SORT);
    expect(sorted).not.toBe(rows);
    expect(rows).toEqual(snapshot);
    expect(sortAreas([], DEFAULT_AREAS_SORT)).toEqual([]);
  });
});

describe("toggleAreasSort", () => {
  it("test_toggle_areas_sort_has_two_states", () => {
    const subAsc = toggleAreasSort(DEFAULT_AREAS_SORT, "subareas");
    expect(subAsc).toEqual({ key: "subareas", direction: "asc" });
    const subDesc = toggleAreasSort(subAsc, "subareas");
    expect(subDesc).toEqual({ key: "subareas", direction: "desc" });
    // Sin estado "sin orden": un tercer toque vuelve a ascendente.
    expect(toggleAreasSort(subDesc, "subareas")).toEqual({ key: "subareas", direction: "asc" });
    // Otra columna arranca ascendente aunque la actual esté descendente.
    expect(toggleAreasSort(subDesc, "name")).toEqual({ key: "name", direction: "asc" });
  });
});
