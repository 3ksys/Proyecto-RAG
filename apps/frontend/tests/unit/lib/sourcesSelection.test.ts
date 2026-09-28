/**
 * sourcesSelection.test.ts — pure selection rules of `/sources`
 * (sources-management §seleccion-multiple-de-colecciones-en-fuentes).
 *
 * The selection is `"all" | string[]`. `"all"` is SYMBOLIC on purpose: stored as the
 * list of ids it would freeze the set, and a collection added later would not show up
 * under "Todas".
 */

import { describe, it, expect } from "vitest";
import {
  allCollectionsState,
  resolveSelectedCollectionIds,
  toggleAllCollections,
  toggleCollection,
} from "@/lib/sourcesSelection";

const AVAILABLE = ["c1", "c2", "c3"];

describe("resolveSelectedCollectionIds", () => {
  it("test_resolve_all_includes_every_collection_of_the_resolved_set_even_a_new_one", () => {
    expect(resolveSelectedCollectionIds("all", ["c1", "c2"])).toEqual(["c1", "c2"]);
    // Same stored value, a set that grew: the new collection is selected by itself.
    expect(resolveSelectedCollectionIds("all", ["c1", "c2", "c-new"])).toEqual([
      "c1",
      "c2",
      "c-new",
    ]);
  });

  it("test_resolve_a_list_keeps_only_ids_still_in_the_resolved_set", () => {
    // "gone" left the resolved set: it MUST NOT be requested. Order follows the set,
    // not the order in which the user ticked them.
    expect(resolveSelectedCollectionIds(["c3", "gone", "c1"], AVAILABLE)).toEqual(["c1", "c3"]);
    expect(resolveSelectedCollectionIds([], AVAILABLE)).toEqual([]);
  });
});

describe("toggleCollection", () => {
  it("test_toggling_a_collection_off_from_all_stores_the_rest_as_a_list", () => {
    expect(toggleCollection("all", "c2", AVAILABLE)).toEqual(["c1", "c3"]);
    expect(toggleCollection(["c1"], "c1", AVAILABLE)).toEqual([]);
    expect(toggleCollection(["c1"], "c3", AVAILABLE)).toEqual(["c1", "c3"]);
  });

  it("test_checking_every_collection_one_by_one_stores_all_not_the_list", () => {
    // Ticking the last missing one covers the whole set: it becomes "all", so that the
    // tri-state row reading `true` always means the same thing — and a collection
    // added later joins it.
    expect(toggleCollection(["c1", "c2"], "c3", AVAILABLE)).toBe("all");
  });
});

describe("toggleAllCollections", () => {
  it("test_toggling_all_clears_when_everything_is_selected_and_selects_all_otherwise", () => {
    expect(toggleAllCollections("all", AVAILABLE)).toEqual([]);
    expect(toggleAllCollections(["c1"], AVAILABLE)).toBe("all");
    expect(toggleAllCollections([], AVAILABLE)).toBe("all");
    // A stale list that still covers the whole current set counts as "all".
    expect(toggleAllCollections(["c1", "c2", "c3", "gone"], AVAILABLE)).toEqual([]);
  });
});

describe("allCollectionsState", () => {
  it("test_all_row_state_is_true_false_or_mixed", () => {
    expect(allCollectionsState("all", AVAILABLE)).toBe("true");
    expect(allCollectionsState(["c1", "c2", "c3"], AVAILABLE)).toBe("true");
    expect(allCollectionsState(["c2"], AVAILABLE)).toBe("mixed");
    expect(allCollectionsState([], AVAILABLE)).toBe("false");
    // A list whose only id left the set selects nothing.
    expect(allCollectionsState(["gone"], AVAILABLE)).toBe("false");
    // No collections at all: nothing is selected, and "Todas" is not checked.
    expect(allCollectionsState("all", [])).toBe("false");
  });
});
