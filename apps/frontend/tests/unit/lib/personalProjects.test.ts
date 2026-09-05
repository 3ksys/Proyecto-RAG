/**
 * personalProjects.test.ts — Strict TDD (RED first). PR4, frontend.
 *
 * Pure selectors over the `/personal-projects` payload. They are pure — and
 * live outside the hook — for one measured reason: the ordering requirement
 * (`personal-projects/spec.md` §el-orden-de-la-lista-viaja-en-la-respuesta) is
 * about a property of the DATA, and a property of the data is testable without
 * rendering anything or standing up a query client.
 *
 * Spec requirement: personal-projects
 *   §el-orden-de-la-lista-viaja-en-la-respuesta
 *   §fijar-proyecto-es-personal-y-observable
 */

import { describe, it, expect } from "vitest";
import {
  byMostRecentlyUpdated,
  pinnedOnly,
} from "@/lib/personalProjects";
import type { PersonalProject } from "@/types/api";

function project(overrides: Partial<PersonalProject> = {}): PersonalProject {
  return {
    id: "p-1",
    name: "Proyecto",
    pinned: false,
    updated_at: "2026-01-01T00:00:00Z",
    ...overrides,
  };
}

describe("byMostRecentlyUpdated", () => {
  // Scenario: el campo de orden está en el payload
  // _Verificación vitest:_ the client reproduces the order from `updated_at`
  it("orders by updated_at, most recent first", () => {
    const oldest = project({ id: "a", updated_at: "2026-01-01T00:00:00Z" });
    const newest = project({ id: "c", updated_at: "2026-03-01T00:00:00Z" });
    const middle = project({ id: "b", updated_at: "2026-02-01T00:00:00Z" });

    const ordered = byMostRecentlyUpdated([oldest, newest, middle]);

    expect(ordered.map((p) => p.id)).toEqual(["c", "b", "a"]);
  });

  /**
   * Triangulation, and the assertion that makes the ordering field LOAD-BEARING.
   *
   * The first case above is satisfiable by an implementation that sorts by `id`
   * descending, or by one that just reverses the input. This one is not: the
   * ids ascend while `updated_at` descends, and the names are alphabetical in a
   * third order. Only a comparator reading `updated_at` produces this answer.
   *
   * This is the mutation target the brief names: drop `updated_at` from the
   * comparator and this test MUST go red.
   */
  it("uses updated_at and not the id or the name or the arrival order", () => {
    const input = [
      project({ id: "a", name: "Zeta", updated_at: "2026-05-01T00:00:00Z" }),
      project({ id: "b", name: "Alfa", updated_at: "2026-07-01T00:00:00Z" }),
      project({ id: "c", name: "Mika", updated_at: "2026-06-01T00:00:00Z" }),
    ];

    expect(byMostRecentlyUpdated(input).map((p) => p.id)).toEqual([
      "b",
      "c",
      "a",
    ]);
  });

  it("does not mutate the array it was given", () => {
    const input = [
      project({ id: "a", updated_at: "2026-01-01T00:00:00Z" }),
      project({ id: "b", updated_at: "2026-02-01T00:00:00Z" }),
    ];

    byMostRecentlyUpdated(input);

    expect(input.map((p) => p.id)).toEqual(["a", "b"]);
  });

  it("returns an empty array for an empty list", () => {
    expect(byMostRecentlyUpdated([])).toEqual([]);
  });
});

describe("pinnedOnly", () => {
  // Scenario: fijar un proyecto lo muestra en el sidebar
  // _Verificación vitest:_ `sidebar lists only pinned projects` (the data half)
  it("keeps the pinned projects and drops the rest", () => {
    const projects = [
      project({ id: "a", pinned: true }),
      project({ id: "b", pinned: false }),
      project({ id: "c", pinned: true }),
    ];

    expect(pinnedOnly(projects).map((p) => p.id)).toEqual(["a", "c"]);
  });

  it("returns an empty list when nothing is pinned", () => {
    expect(pinnedOnly([project({ pinned: false })])).toEqual([]);
  });

  /**
   * The pinned set is a FILTER over the same list, never a second fetch: two
   * sources for the same rows can disagree, and the disagreement would show as
   * a project that is pinned in the sidebar and unpinned on the screen.
   *
   * It also does NOT re-order. §7.4 declares the ordering criterion BETWEEN
   * pinned projects out of scope and forbids inventing one in apply, so the
   * only order this function can honestly preserve is the one it was handed.
   */
  it("preserves the order it was given instead of inventing one between pinned projects", () => {
    const projects = byMostRecentlyUpdated([
      project({ id: "old", pinned: true, updated_at: "2026-01-01T00:00:00Z" }),
      project({ id: "new", pinned: true, updated_at: "2026-09-01T00:00:00Z" }),
    ]);

    expect(pinnedOnly(projects).map((p) => p.id)).toEqual(["new", "old"]);
  });
});
