/**
 * collectionSources.test.ts — the client-side union of per-collection source lists
 * (sources-management §union-de-fuentes-por-coleccion-con-fallo-parcial-visible).
 *
 * The union is where a failed collection could vanish silently: a table with one
 * collection missing reads exactly like a collection with no sources. So the failed and
 * the still-pending collections are reported BY NAME, apart from each other.
 */

import { describe, it, expect, vi } from "vitest";
import { unionCollectionSources, type CollectionSourcesResult } from "@/lib/collectionSources";
import type { SourceSummary } from "@/types/api";

function source(id: string, name: string): SourceSummary {
  return { id, name, type: "manual", status: "completed", chunk_count: 1 };
}

const TIENDA = { id: "c1", name: "Tienda Nube" };
const OTRO = { id: "c2", name: "Otro Proyecto" };
const LEGALES = { id: "c3", name: "Legales" };

function result(
  collection: { id: string; name: string },
  status: CollectionSourcesResult["status"],
  data?: SourceSummary[]
): CollectionSourcesResult {
  return { collection, status, data, refetch: vi.fn() };
}

describe("unionCollectionSources", () => {
  it("test_union_labels_every_row_with_its_collection_id_and_name", () => {
    const union = unionCollectionSources([
      result(TIENDA, "success", [source("s1", "Doc A"), source("s2", "Doc B")]),
      result(OTRO, "success", [source("s3", "Doc C")]),
    ]);

    // Order: collections in the order of the resolved set, each in its fetch order.
    expect(union.rows.map((row) => [row.id, row.collection_id, row.collection_name])).toEqual([
      ["s1", "c1", "Tienda Nube"],
      ["s2", "c1", "Tienda Nube"],
      ["s3", "c2", "Otro Proyecto"],
    ]);
    expect(union.failed).toEqual([]);
    expect(union.pending).toEqual([]);
    expect(union.succeeded).toEqual([TIENDA, OTRO]);
  });

  it("test_union_keeps_arrived_rows_and_names_the_failed_collection", () => {
    const union = unionCollectionSources([
      result(TIENDA, "success", [source("s1", "Doc A")]),
      result(OTRO, "error"),
    ]);

    expect(union.rows.map((row) => row.id)).toEqual(["s1"]);
    expect(union.failed.map((c) => c.name)).toEqual(["Otro Proyecto"]);
    expect(union.pending).toEqual([]);
    expect(union.succeeded).toEqual([TIENDA]);
  });

  it("test_union_reports_pending_collections_apart_from_failed_ones", () => {
    const union = unionCollectionSources([
      result(TIENDA, "pending"),
      result(OTRO, "error"),
      result(LEGALES, "success", []),
    ]);

    expect(union.rows).toEqual([]);
    expect(union.pending.map((c) => c.name)).toEqual(["Tienda Nube"]);
    expect(union.failed.map((c) => c.name)).toEqual(["Otro Proyecto"]);
    expect(union.succeeded).toEqual([LEGALES]);
  });
});
