/**
 * collectionSources.ts — the client-side UNION of per-collection source lists for
 * `/sources`.
 *
 * `GET /collections/{collection_id}/sources` is per collection by path and its rows carry
 * no `collection_id`, so selecting several collections means one request per collection
 * (`useSourcesOfCollections`) and a union built here. Every row is LABELLED with the
 * collection whose response brought it — that label is what the "Colección" column shows,
 * sorts by, and what the delete uses (`sources-management §borrado-con-la-coleccion-de-la-fila`).
 *
 * The union REPORTS what it could not include, by name, never hiding it: a collection
 * whose request failed, left out silently, reads exactly like a collection with no
 * sources. `failed` and `pending` are therefore separate lists the panel names.
 *
 * `SourceSummary` itself is NOT extended: it mirrors the backend contract, and the
 * collection is a client-side label, so it lives on its own intersection type.
 *
 * Spec requirement: sources-management §union-de-fuentes-por-coleccion-con-fallo-parcial-visible
 */

import type { SourceSummary } from "@/types/api";

/** A collection of the resolved set, with the name the table shows. */
export interface CollectionRef {
  id: string;
  name: string;
}

/** A source row labelled, client-side, with the collection that returned it. */
export type CollectionSourceSummary = SourceSummary & {
  collection_id: string;
  collection_name: string;
};

/** One collection's query, as `useSourcesOfCollections` reports it. */
export interface CollectionSourcesResult {
  collection: CollectionRef;
  status: "pending" | "error" | "success";
  data: SourceSummary[] | undefined;
  /** Re-requests THIS collection only. */
  refetch: () => void;
}

export interface CollectionSourcesUnion {
  /** In the order of the resolved set, each collection in its own fetch order. */
  rows: CollectionSourceSummary[];
  succeeded: CollectionRef[];
  /** Still loading — named by the panel's partial-loading status. */
  pending: CollectionRef[];
  /** Request failed — named by the panel's alert, with a retry. Never dropped silently. */
  failed: CollectionRef[];
}

export function unionCollectionSources(results: CollectionSourcesResult[]): CollectionSourcesUnion {
  const union: CollectionSourcesUnion = { rows: [], succeeded: [], pending: [], failed: [] };

  for (const { collection, status, data } of results) {
    if (status === "error") {
      union.failed.push(collection);
      continue;
    }
    if (status === "pending") {
      union.pending.push(collection);
      continue;
    }
    union.succeeded.push(collection);
    for (const source of data ?? []) {
      union.rows.push({ ...source, collection_id: collection.id, collection_name: collection.name });
    }
  }

  return union;
}
