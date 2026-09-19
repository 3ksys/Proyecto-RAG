/**
 * pagination.test.ts — Strict TDD (RED first).
 *
 * Figma migration ledger C.1 ("Gestion de fuentes - page"). `GET
 * /collections/{collection_id}/sources` has no `limit`/`offset` (verified
 * against `apps/backend/.../api/routers/sources.py` — 5 routes, not one of
 * them takes a page argument), so pagination for the Figma table happens
 * CLIENT-SIDE over the real, already-fetched list. These are the pure
 * slicing/labelling helpers behind that — no React, no hooks, directly
 * unit-testable.
 *
 * That claim is about the SOURCES router only (drive-sync-event-log, unit
 * 7.4). It must not be read as "no endpoint of this repo is paginated":
 * `GET /collections/{collection_id}/drive-sync-events` is keyset-paginated on
 * the server and does not use this module at all. Same correction as the
 * module's own docstring; the two are kept in step on purpose, because fixing
 * only one leaves the other half of the statement lying.
 */

import { describe, it, expect } from "vitest";
import {
  DEFAULT_PAGE_SIZE,
  PAGE_SIZE_OPTIONS,
  getPageCount,
  clampPage,
  paginate,
  paginationRangeLabel,
} from "@/lib/pagination";

describe("getPageCount", () => {
  it("test_get_page_count_divides_evenly", () => {
    expect(getPageCount(12, 4)).toBe(3);
  });

  it("test_get_page_count_rounds_up_a_partial_last_page", () => {
    expect(getPageCount(10, 4)).toBe(3);
  });

  it("test_get_page_count_is_at_least_one_even_when_there_are_zero_items: an empty table is still 'page 1 of 1', never 'page 1 of 0'", () => {
    expect(getPageCount(0, 4)).toBe(1);
  });

  it("test_get_page_count_treats_a_non_positive_page_size_as_zero_pages", () => {
    expect(getPageCount(10, 0)).toBe(0);
    expect(getPageCount(10, -5)).toBe(0);
  });
});

describe("clampPage", () => {
  it("test_clamp_page_keeps_an_in_range_page_unchanged", () => {
    expect(clampPage(2, 5)).toBe(2);
  });

  it("test_clamp_page_pulls_a_too_high_page_back_to_the_last_page", () => {
    expect(clampPage(99, 5)).toBe(5);
  });

  it("test_clamp_page_pulls_a_zero_or_negative_page_up_to_the_first_page", () => {
    expect(clampPage(0, 5)).toBe(1);
    expect(clampPage(-3, 5)).toBe(1);
  });

  it("test_clamp_page_falls_back_to_page_one_when_there_are_zero_pages", () => {
    expect(clampPage(4, 0)).toBe(1);
  });
});

describe("paginate", () => {
  const items = ["a", "b", "c", "d", "e", "f", "g", "h", "i", "j"]; // 10 items

  it("test_paginate_returns_the_first_full_page", () => {
    expect(paginate(items, 1, 4)).toEqual(["a", "b", "c", "d"]);
  });

  it("test_paginate_returns_the_middle_full_page", () => {
    expect(paginate(items, 2, 4)).toEqual(["e", "f", "g", "h"]);
  });

  // Scenario: la ultima pagina parcial no repite ni pierde elementos del borde
  // _Verificacion vitest:_ test_paginate_returns_a_partial_last_page_without_dropping_or_duplicating_the_boundary_item
  it("test_paginate_returns_a_partial_last_page_without_dropping_or_duplicating_the_boundary_item", () => {
    expect(paginate(items, 3, 4)).toEqual(["i", "j"]);
  });

  it("test_paginate_returns_empty_for_a_page_past_the_end", () => {
    expect(paginate(items, 10, 4)).toEqual([]);
  });

  it("test_paginate_returns_empty_for_an_empty_input", () => {
    expect(paginate([], 1, 4)).toEqual([]);
  });

  it("test_paginate_returns_empty_for_a_non_positive_page_size", () => {
    expect(paginate(items, 1, 0)).toEqual([]);
  });

  it("test_paginate_single_page_when_page_size_exceeds_total: every item fits on page 1, nothing on page 2", () => {
    expect(paginate(items, 1, 100)).toEqual(items);
    expect(paginate(items, 2, 100)).toEqual([]);
  });
});

describe("paginationRangeLabel — the 'N - M de TOTAL' readout", () => {
  it("test_pagination_range_label_first_full_page", () => {
    expect(paginationRangeLabel(100, 1, 4)).toBe("1 - 4 de 100");
  });

  it("test_pagination_range_label_middle_full_page", () => {
    expect(paginationRangeLabel(100, 2, 4)).toBe("5 - 8 de 100");
  });

  it("test_pagination_range_label_partial_last_page_shows_the_real_end_not_a_rounded_one", () => {
    expect(paginationRangeLabel(10, 3, 4)).toBe("9 - 10 de 10");
  });

  it("test_pagination_range_label_zero_items", () => {
    expect(paginationRangeLabel(0, 1, 4)).toBe("0 - 0 de 0");
  });
});

describe("constants", () => {
  it("test_default_page_size_matches_the_figma_mock_value", () => {
    expect(DEFAULT_PAGE_SIZE).toBe(4);
  });

  it("test_page_size_options_include_the_default_and_are_ascending", () => {
    expect(PAGE_SIZE_OPTIONS).toContain(DEFAULT_PAGE_SIZE);
    const sorted = [...PAGE_SIZE_OPTIONS].sort((a, b) => a - b);
    expect(PAGE_SIZE_OPTIONS).toEqual(sorted);
  });
});
