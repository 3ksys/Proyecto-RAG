/**
 * collectionSelection.ts — pure rules for a multi-collection selection ("Todas", one or
 * some), shared by `/sources` and the drive sync log (design D7 of
 * `bitacora-seleccion-multiple`). MOVED here from `lib/sourcesSelection.ts`, which stays
 * as a re-export so `/sources`, its tests and the citations of `sources-management`
 * keep holding without a single edit.
 *
 * The selection is `"all" | string[]`, and `"all"` is SYMBOLIC on purpose: stored as the
 * list of ids it resolves to today, it would freeze the set, and a collection added to
 * the set later would not appear under "Todas". Every function here RESOLVES the stored
 * value against the set it is given before deciding anything, so a stored id that left
 * the set is never requested. Each screen passes ITS set: `/sources` the whole resolved
 * set, the drive sync log only the linked collections.
 *
 * NO normalization: ONLY the "Todas" row produces `"all"`. A list that covers the whole
 * set today — ticked one by one, or remembered while the set shrank — stays a list:
 * turning it into `"all"` would widen the selection, in silence, to collections the user
 * never chose (RELIABILITY-003). So the tri-state "Todas" row reads `true` only for the
 * symbolic `"all"` — "all, including the next one" — and `mixed` for any non-empty list,
 * even one that covers the set. Activating it from there stores `"all"`.
 *
 * An EMPTY selection is legal: each screen says what to do with it, and neither requests
 * anything.
 *
 * Spec requirements: sources-management §seleccion-multiple-de-colecciones-en-fuentes,
 * drive-sync-event-log §la-bitacora-elige-su-propia-coleccion-y-nunca-miente-cuando-no-hay-ninguna
 */

/** `"all"` = every collection of the resolved set, present and future. */
export type CollectionSelection = "all" | string[];

/** The value of the "Todas" row's `aria-checked`. */
export type AllCollectionsState = "true" | "false" | "mixed";

/**
 * The ids the selection stands for TODAY, in the order of the resolved set (not the
 * order in which the user ticked them) — which is also the order of the table's union.
 */
export function resolveSelectedCollectionIds(
  selection: CollectionSelection,
  availableIds: string[]
): string[] {
  if (selection === "all") return [...availableIds];
  const chosen = new Set(selection);
  return availableIds.filter((id) => chosen.has(id));
}

/**
 * Ticks or unticks one collection. Unticking the last one leaves an empty selection;
 * ticking the last missing one leaves the full LIST, never `"all"`.
 */
export function toggleCollection(
  selection: CollectionSelection,
  collectionId: string,
  availableIds: string[]
): CollectionSelection {
  const resolved = resolveSelectedCollectionIds(selection, availableIds);
  const next = resolved.includes(collectionId)
    ? resolved.filter((id) => id !== collectionId)
    : [...resolved, collectionId];
  return resolveSelectedCollectionIds(next, availableIds);
}

/** The "Todas" row: from `"all"` it clears; in any other state it stores `"all"`. */
export function toggleAllCollections(
  selection: CollectionSelection,
  availableIds: string[]
): CollectionSelection {
  return allCollectionsState(selection, availableIds) === "true" ? [] : "all";
}

/**
 * Tri-state of the "Todas" row: `true` only for the symbolic `"all"`, `mixed` for any list
 * that selects something (even all of today's set), `false` when nothing is selected.
 * With no collections at all nothing is checked.
 */
export function allCollectionsState(
  selection: CollectionSelection,
  availableIds: string[]
): AllCollectionsState {
  if (resolveSelectedCollectionIds(selection, availableIds).length === 0) return "false";
  return selection === "all" ? "true" : "mixed";
}
