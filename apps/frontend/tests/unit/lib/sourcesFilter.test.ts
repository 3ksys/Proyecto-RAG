/**
 * sourcesFilter.test.ts — Strict TDD (RED first).
 *
 * Figma migration ledger C.1. Pure client-side filtering for the "Gestion de
 * fuentes" table: a name search box and an "Estado" filter, both applied to
 * the already-fetched `GET /projects/{project_id}/sources` list — no backend
 * query params exist for either (verified against sources.py), so both must
 * be pure, total functions over `SourceSummary[]`.
 */

import { describe, it, expect } from "vitest";
import { filterSourcesBySearchAndStatus } from "@/lib/sourcesFilter";
import type { SourceSummary } from "@/types/api";

function buildSource(overrides: Partial<SourceSummary> = {}): SourceSummary {
  return {
    id: "src-1",
    name: "Propuesta Comercial",
    type: "manual",
    status: "completed",
    chunk_count: 8,
    ...overrides,
  };
}

describe("filterSourcesBySearchAndStatus", () => {
  it("test_filter_returns_every_source_when_search_is_empty_and_status_is_all", () => {
    const sources = [buildSource({ id: "1" }), buildSource({ id: "2", name: "Otro doc" })];
    expect(filterSourcesBySearchAndStatus(sources, "", "all")).toEqual(sources);
  });

  it("test_filter_matches_a_case_insensitive_substring_of_the_name", () => {
    const sources = [
      buildSource({ id: "1", name: "Propuesta Comercial" }),
      buildSource({ id: "2", name: "Reporte Anual" }),
    ];
    expect(filterSourcesBySearchAndStatus(sources, "comercial", "all")).toEqual([sources[0]]);
    expect(filterSourcesBySearchAndStatus(sources, "COMERCIAL", "all")).toEqual([sources[0]]);
  });

  it("test_filter_trims_leading_and_trailing_whitespace_from_the_search_term", () => {
    const sources = [buildSource({ id: "1", name: "Propuesta Comercial" })];
    expect(filterSourcesBySearchAndStatus(sources, "  comercial  ", "all")).toEqual(sources);
  });

  it("test_filter_by_status_returns_only_matching_rows", () => {
    const sources = [
      buildSource({ id: "1", status: "completed" }),
      buildSource({ id: "2", status: "failed" }),
    ];
    expect(filterSourcesBySearchAndStatus(sources, "", "failed")).toEqual([sources[1]]);
  });

  it("test_filter_combines_search_and_status_with_and_not_or", () => {
    const sources = [
      buildSource({ id: "1", name: "Propuesta Comercial", status: "completed" }),
      buildSource({ id: "2", name: "Propuesta Comercial", status: "failed" }),
      buildSource({ id: "3", name: "Otro doc", status: "completed" }),
    ];
    expect(filterSourcesBySearchAndStatus(sources, "propuesta", "completed")).toEqual([
      sources[0],
    ]);
  });

  it("test_filter_returns_an_empty_array_when_nothing_matches: never throws, never returns undefined", () => {
    const sources = [buildSource()];
    expect(filterSourcesBySearchAndStatus(sources, "no existe", "all")).toEqual([]);
  });

  it("test_filter_returns_an_empty_array_for_an_empty_input_list", () => {
    expect(filterSourcesBySearchAndStatus([], "algo", "all")).toEqual([]);
  });
});
