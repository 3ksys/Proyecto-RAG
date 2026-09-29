/**
 * sourcesSelection.test.ts — pure selection rules of `/sources`
 * (sources-management §seleccion-multiple-de-colecciones-en-fuentes).
 *
 * The selection is `"all" | string[]`. `"all"` is SYMBOLIC on purpose: stored as the
 * list of ids it would freeze the set, and a collection added later would not show up
 * under "Todas".
 *
 * And the converse (RELIABILITY-003): ONLY the "Todas" row produces `"all"`. A list that
 * happens to cover the whole set today — ticked one by one, or remembered while the set
 * shrank — stays a list, shows as a list, and never widens by itself to a collection the
 * user did not choose.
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

  it("test_checking_every_collection_one_by_one_stores_the_list_not_all", () => {
    // Ticking the last missing one covers today's set, but the user chose THESE three,
    // not "every collection, including the next one": it stays a list, so a collection
    // added later does NOT join it by itself.
    expect(toggleCollection(["c1", "c2"], "c3", AVAILABLE)).toEqual(["c1", "c2", "c3"]);
    expect(resolveSelectedCollectionIds(["c1", "c2", "c3"], [...AVAILABLE, "c-new"])).toEqual([
      "c1",
      "c2",
      "c3",
    ]);
  });
});

describe("toggleAllCollections", () => {
  it("test_toggling_all_clears_when_everything_is_selected_and_selects_all_otherwise", () => {
    expect(toggleAllCollections("all", AVAILABLE)).toEqual([]);
    expect(toggleAllCollections(["c1"], AVAILABLE)).toBe("all");
    expect(toggleAllCollections([], AVAILABLE)).toBe("all");
    // A list that covers the whole current set is NOT "all": the row reads `mixed`, and
    // activating it turns the selection into the symbolic "all".
    expect(toggleAllCollections(["c1", "c2", "c3"], AVAILABLE)).toBe("all");
    expect(toggleAllCollections(["c1", "c2", "c3", "gone"], AVAILABLE)).toBe("all");
  });
});

describe("allCollectionsState", () => {
  it("test_all_row_state_is_true_false_or_mixed", () => {
    expect(allCollectionsState("all", AVAILABLE)).toBe("true");
    // `true` ONLY for the symbolic "all": a list covering today's set is `mixed`.
    expect(allCollectionsState(["c1", "c2", "c3"], AVAILABLE)).toBe("mixed");
    expect(allCollectionsState(["c2"], AVAILABLE)).toBe("mixed");
    expect(allCollectionsState([], AVAILABLE)).toBe("false");
    // A list whose only id left the set selects nothing.
    expect(allCollectionsState(["gone"], AVAILABLE)).toBe("false");
    // No collections at all: nothing is selected, and "Todas" is not checked.
    expect(allCollectionsState("all", [])).toBe("false");
  });
});
