/**
 * sourcesSelection.ts — pure rules for the `/sources` collection selection.
 *
 * The selection is `"all" | string[]`, and `"all"` is SYMBOLIC on purpose: stored as the
 * list of ids it resolves to today, it would freeze the set, and a collection added to
 * the resolved set later would not appear under "Todas". Every function here RESOLVES the
 * stored value against the current resolved set (`GET /collections`) before deciding
 * anything, so a stored id that left the set is never requested.
 *
 * Normalization: a list that covers the whole resolved set is stored as `"all"`. That
 * keeps the tri-state "Todas" row honest — `true` always means "all, including the next
 * one" — whether the user got there by clicking "Todas" or by ticking each collection.
 *
 * An EMPTY selection is legal (tasks.md D2): it shows `SourcesPanel`'s prompt and
 * requests nothing.
 *
 * Spec requirement: sources-management §seleccion-multiple-de-colecciones-en-fuentes
 */

/** `"all"` = every collection of the resolved set, present and future. */
export type SourcesCollectionSelection = "all" | string[];

/** The value of the "Todas" row's `aria-checked`. */
export type AllCollectionsState = "true" | "false" | "mixed";

/**
 * The ids the selection stands for TODAY, in the order of the resolved set (not the
 * order in which the user ticked them) — which is also the order of the table's union.
 */
export function resolveSelectedCollectionIds(
  selection: SourcesCollectionSelection,
  availableIds: string[]
): string[] {
  if (selection === "all") return [...availableIds];
  const chosen = new Set(selection);
  return availableIds.filter((id) => chosen.has(id));
}

/** Stores `"all"` when the ids cover the whole (non-empty) resolved set. */
function normalize(ids: string[], availableIds: string[]): SourcesCollectionSelection {
  const resolved = resolveSelectedCollectionIds(ids, availableIds);
  if (availableIds.length > 0 && resolved.length === availableIds.length) return "all";
  return resolved;
}

/** Ticks or unticks one collection. Unticking the last one leaves an empty selection. */
export function toggleCollection(
  selection: SourcesCollectionSelection,
  collectionId: string,
  availableIds: string[]
): SourcesCollectionSelection {
  const resolved = resolveSelectedCollectionIds(selection, availableIds);
  const next = resolved.includes(collectionId)
    ? resolved.filter((id) => id !== collectionId)
    : [...resolved, collectionId];
  return normalize(next, availableIds);
}

/** The "Todas" row: with everything selected it clears; in any other state it selects all. */
export function toggleAllCollections(
  selection: SourcesCollectionSelection,
  availableIds: string[]
): SourcesCollectionSelection {
  return allCollectionsState(selection, availableIds) === "true" ? [] : "all";
}

/** Tri-state of the "Todas" row. With no collections at all nothing is checked. */
export function allCollectionsState(
  selection: SourcesCollectionSelection,
  availableIds: string[]
): AllCollectionsState {
  const count = resolveSelectedCollectionIds(selection, availableIds).length;
  if (count === 0) return "false";
  return count === availableIds.length ? "true" : "mixed";
}
