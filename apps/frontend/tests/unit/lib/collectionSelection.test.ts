/**
 * collectionSelection.test.ts — the neutral home of the collection selection rules
 * (drive-sync-event-log §la-bitacora-elige-su-propia-coleccion-y-nunca-miente-cuando-no-hay-ninguna,
 * design D7).
 *
 * The four pure rules were written for `/sources` and are now shared with the drive
 * sync log, so they MOVED to `lib/collectionSelection.ts`. `lib/sourcesSelection.ts`
 * stays as a re-export: `sourcesSelection.test.ts` keeps testing the behaviour through
 * the old path, untouched, and this file pins that the two paths are the SAME
 * functions — a copy would let the two screens drift apart in silence.
 */

import { describe, it, expect } from "vitest";
import * as neutral from "@/lib/collectionSelection";
import * as sources from "@/lib/sourcesSelection";

describe("collectionSelection — the rules live in one place", () => {
  it("test_sources_selection_re_exports_the_neutral_collection_selection_rules", () => {
    expect(typeof neutral.resolveSelectedCollectionIds).toBe("function");
    expect(sources.resolveSelectedCollectionIds).toBe(neutral.resolveSelectedCollectionIds);
    expect(sources.toggleCollection).toBe(neutral.toggleCollection);
    expect(sources.toggleAllCollections).toBe(neutral.toggleAllCollections);
    expect(sources.allCollectionsState).toBe(neutral.allCollectionsState);
  });

  it("test_collection_selection_resolves_all_against_the_given_set", () => {
    expect(neutral.resolveSelectedCollectionIds("all", ["a", "b"])).toEqual(["a", "b"]);
    expect(neutral.resolveSelectedCollectionIds(["b", "x"], ["a", "b"])).toEqual(["b"]);
  });
});
