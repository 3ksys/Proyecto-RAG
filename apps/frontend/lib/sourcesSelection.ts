/**
 * sourcesSelection.ts — the `/sources` name for the collection selection rules.
 *
 * The rules MOVED to `lib/collectionSelection.ts` when the drive sync log started using
 * the same selector (design D7 of `bitacora-seleccion-multiple`). This file stays as a
 * re-export so `/sources`, `sourcesSelection.test.ts` and the citations of
 * `sources-management` keep holding untouched: the same functions under the old path,
 * never a copy (`test_sources_selection_re_exports_the_neutral_collection_selection_rules`).
 *
 * Spec requirement: sources-management §seleccion-multiple-de-colecciones-en-fuentes
 */

import type { CollectionSelection } from "@/lib/collectionSelection";

/** `"all"` = every collection of the resolved set, present and future. */
export type SourcesCollectionSelection = CollectionSelection;

export {
  allCollectionsState,
  resolveSelectedCollectionIds,
  toggleAllCollections,
  toggleCollection,
  type AllCollectionsState,
} from "@/lib/collectionSelection";
