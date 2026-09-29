/**
 * sourcesSort.test.ts — Strict TDD (RED first).
 *
 * Pure client-side sorting for the "Gestión de fuentes" table. `GET
 * /collections/{collection_id}/sources` accepts no ordering param (verified against
 * `apps/backend/src/mobeats_kb/api/routers/sources.py:394` — the handler takes
 * only `collection_id`), and `useSources(collectionId)` fetches EVERY source for the
 * project in one request. Sorting therefore runs over the complete dataset in
 * memory, which is the only reason a sort header here cannot lie: it can never
 * order a page while claiming to order rows it never saw.
 *
 * The labels are injected rather than imported by `lib/`: no file under `lib/`
 * imports from `components/` anywhere in this repo (verified by grep), and the
 * two label maps this table needs are already single sources of truth inside
 * components (`SOURCE_TYPE_LABELS` in `SourceTypeSelector.tsx`,
 * `getStatusConfig` in `SourceList.tsx`). Duplicating them into `lib/` would
 * create the third copy this repo has repeatedly refused to add.
 *
 * Spec requirements: comparador-de-orden-locale-estable-y-nulls-last,
 * orden-y-filtro-son-cliente-sobre-el-dataset-completo
 */

import { describe, it, expect } from "vitest";
import { sortSources } from "@/lib/sourcesSort";
import { SOURCE_TYPE_LABELS } from "@/components/atoms/SourceTypeSelector";
import { getStatusConfig } from "@/components/molecules/SourceList";
import type { SourceSummary } from "@/types/api";

/**
 * The REAL label maps, not stand-ins. Sorting `Tipo`/`Estado` by the visible
 * label instead of the raw enum only matters because the two orders differ —
 * a fake map could accidentally make them agree and hide the very behaviour
 * under test.
 */
const LABELS = {
  typeLabel: (type: SourceSummary["type"]) => SOURCE_TYPE_LABELS[type],
  statusLabel: (status: SourceSummary["status"]) => getStatusConfig(status).label,
};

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

function names(sources: SourceSummary[]): string[] {
  return sources.map((source) => source.name);
}

describe("sortSources — locale-aware ordering", () => {
  it("test_sort_sources_orders_accented_names_by_es_locale_not_code_point", () => {
    // "Z" is U+005A and "Á" is U+00C1, so `"Zapato" < "Ábaco"` is TRUE by code
    // point — a naive comparison sorts every accented name after "z". The
    // assertion below can only pass through a locale-aware comparator.
    expect("Zapato" < "Ábaco").toBe(true);

    const sources = [
      buildSource({ id: "1", name: "Zapato" }),
      buildSource({ id: "2", name: "Ábaco" }),
    ];

    expect(names(sortSources(sources, "name", "asc", LABELS))).toEqual([
      "Ábaco",
      "Zapato",
    ]);
    expect(names(sortSources(sources, "name", "desc", LABELS))).toEqual([
      "Zapato",
      "Ábaco",
    ]);
  });

  it("test_sort_sources_orders_portuguese_and_spanish_accents_from_the_real_dataset", () => {
    // The real corpus contains "Especificação" and "Requisição" — but note
    // WHERE the accent sits: in both, it is past the first differing character,
    // so a code-point sort happens to order those two correctly and a fixture
    // of only those two proves nothing about the collator. Verified by mutating
    // the collator to a naive `<`: this test stayed GREEN, which is exactly the
    // "passes for a different reason than its name" defect this repo tracks.
    // "Ámbito" is added because its accent IS the first character, which is the
    // only shape that discriminates.
    const corpus = ["Requisição", "Zoom", "Ámbito", "Especificação"];
    const naive = [...corpus].sort((a, b) => (a < b ? -1 : a > b ? 1 : 0));
    expect(naive).toEqual(["Especificação", "Requisição", "Zoom", "Ámbito"]);

    const sources = corpus.map((name, i) =>
      buildSource({ id: String(i + 1), name })
    );

    expect(names(sortSources(sources, "name", "asc", LABELS))).toEqual([
      "Ámbito",
      "Especificação",
      "Requisição",
      "Zoom",
    ]);
  });
});

describe("sortSources — nulls last in both directions", () => {
  it("test_sort_sources_puts_null_format_last_in_both_directions", () => {
    // `format_label` is nullable on purpose: a connector source has no
    // content_type at all and renders "Sin formato". Nulls-last is a chosen
    // convention, so it is asserted in BOTH directions — inverting the
    // comparator must not drag the nulls to the front.
    const sources = [
      buildSource({ id: "1", name: "Doc CSV", format_label: "CSV Document" }),
      buildSource({ id: "2", name: "Doc sin formato", format_label: null }),
      buildSource({ id: "3", name: "Doc PDF", format_label: "PDF Document" }),
    ];

    expect(names(sortSources(sources, "format_label", "asc", LABELS))).toEqual([
      "Doc CSV",
      "Doc PDF",
      "Doc sin formato",
    ]);
    expect(names(sortSources(sources, "format_label", "desc", LABELS))).toEqual([
      "Doc PDF",
      "Doc CSV",
      "Doc sin formato",
    ]);
  });

  it("test_sort_sources_treats_an_omitted_format_label_the_same_as_an_explicit_null", () => {
    const sources = [
      buildSource({ id: "1", name: "Sin la clave" }),
      buildSource({ id: "2", name: "Con formato", format_label: "PDF Document" }),
    ];

    expect(names(sortSources(sources, "format_label", "asc", LABELS))).toEqual([
      "Con formato",
      "Sin la clave",
    ]);
    expect(names(sortSources(sources, "format_label", "desc", LABELS))).toEqual([
      "Con formato",
      "Sin la clave",
    ]);
  });

  it("test_sort_sources_orders_two_nulls_by_the_name_tiebreak", () => {
    const sources = [
      buildSource({ id: "1", name: "Beta", format_label: null }),
      buildSource({ id: "2", name: "Alfa", format_label: null }),
    ];

    expect(names(sortSources(sources, "format_label", "asc", LABELS))).toEqual([
      "Alfa",
      "Beta",
    ]);
    expect(names(sortSources(sources, "format_label", "desc", LABELS))).toEqual([
      "Alfa",
      "Beta",
    ]);
  });
});

describe("sortSources — stable tie-break", () => {
  it("test_sort_sources_breaks_ties_by_name_ascending_in_both_directions", () => {
    // Three rows sharing a sort value, deliberately: with many sources sharing
    // a format or a status, ties are the norm, and without a deterministic
    // secondary key the rows jitter between renders.
    const sources = [
      buildSource({ id: "1", name: "Gamma", format_label: "PDF Document" }),
      buildSource({ id: "2", name: "Alfa", format_label: "PDF Document" }),
      buildSource({ id: "3", name: "Beta", format_label: "PDF Document" }),
    ];

    // The tie-break is ALWAYS ascending — it is not inverted along with the
    // primary key, or "descending by format" would silently also reverse the
    // names inside every group.
    expect(names(sortSources(sources, "format_label", "asc", LABELS))).toEqual([
      "Alfa",
      "Beta",
      "Gamma",
    ]);
    expect(names(sortSources(sources, "format_label", "desc", LABELS))).toEqual([
      "Alfa",
      "Beta",
      "Gamma",
    ]);
  });

  it("test_sort_sources_breaks_status_ties_by_name_with_three_rows_sharing_a_status", () => {
    const sources = [
      buildSource({ id: "1", name: "Gamma", status: "failed" }),
      buildSource({ id: "2", name: "Alfa", status: "failed" }),
      buildSource({ id: "3", name: "Beta", status: "failed" }),
    ];

    expect(names(sortSources(sources, "status", "asc", LABELS))).toEqual([
      "Alfa",
      "Beta",
      "Gamma",
    ]);
  });

  it("test_sort_sources_breaks_chunk_count_ties_by_name", () => {
    const sources = [
      buildSource({ id: "1", name: "Gamma", chunk_count: 5 }),
      buildSource({ id: "2", name: "Alfa", chunk_count: 5 }),
      buildSource({ id: "3", name: "Beta", chunk_count: 5 }),
    ];

    expect(names(sortSources(sources, "chunk_count", "desc", LABELS))).toEqual([
      "Alfa",
      "Beta",
      "Gamma",
    ]);
  });
});

describe("sortSources — sorts Tipo and Estado by the visible label, not the raw enum", () => {
  it("test_sort_sources_orders_status_by_its_spanish_label_not_the_enum_value", () => {
    // Raw enum ascending:  completed, failed,   queued
    // Label ascending:     Completado, En cola, Fallido  -> completed, queued, failed
    // The two disagree, so this test can only pass if the label drives the order.
    const sources = [
      buildSource({ id: "1", name: "Doc fallido", status: "failed" }),
      buildSource({ id: "2", name: "Doc en cola", status: "queued" }),
      buildSource({ id: "3", name: "Doc completado", status: "completed" }),
    ];

    expect(names(sortSources(sources, "status", "asc", LABELS))).toEqual([
      "Doc completado", // Completado
      "Doc en cola", // En cola
      "Doc fallido", // Fallido
    ]);
  });

  it("test_sort_sources_orders_type_in_the_expected_order_for_the_real_taxonomy", () => {
    // Characterization only. This test CANNOT prove the sort uses the label: for
    // the closed 5-value SourceType set the enum order and the label order are
    // identical (google_drive/Google Drive < manual/Manual < openproject/
    // OpenProject < transcript/Transcript < video/Video — g < m < o < t < v in
    // both), so no fixture drawn from real data discriminates
    // `typeLabel(a.type)` from `a.type`. The next test does, via the injected
    // resolver. Keeping both: this one pins what users actually see today, that
    // one pins the contract.
    const sources = [
      buildSource({ id: "1", name: "Doc video", type: "video" }),
      buildSource({ id: "2", name: "Doc drive", type: "google_drive" }),
      buildSource({ id: "3", name: "Doc manual", type: "manual" }),
    ];

    expect(names(sortSources(sources, "type", "asc", LABELS))).toEqual([
      "Doc drive", // Google Drive
      "Doc manual", // Manual
      "Doc video", // Video
    ]);
  });

  it("test_sort_sources_orders_type_by_its_visible_label", () => {
    // The resolvers are INJECTED, which is what makes the contract testable at
    // all: this one maps the enum to labels whose alphabetical order is the
    // INVERSE of the enum keys' (google_drive -> "Zeta", video -> "Alfa"), so
    // sorting by label and sorting by raw enum give opposite results and only
    // the label-based implementation passes. `status` diverges on real data, but
    // `type` never can, so the seam is the only place this MUST is provable.
    const invertedLabels = {
      ...LABELS,
      typeLabel: (type: SourceSummary["type"]) =>
        type === "google_drive" ? "Zeta" : type === "video" ? "Alfa" : type,
    };
    const sources = [
      buildSource({ id: "1", name: "Doc drive", type: "google_drive" }),
      buildSource({ id: "2", name: "Doc video", type: "video" }),
    ];

    // By raw enum this would be ["Doc drive", "Doc video"] (google_drive < video).
    expect(names(sortSources(sources, "type", "asc", invertedLabels))).toEqual([
      "Doc video", // Alfa
      "Doc drive", // Zeta
    ]);
  });
});

describe("sortSources — Colección", () => {
  it("test_sort_sources_by_collection_orders_by_collection_name_with_name_tiebreak", () => {
    const rows = [
      { ...buildSource({ id: "1", name: "Zeta" }), collection_name: "Tienda Nube" },
      { ...buildSource({ id: "2", name: "Alfa" }), collection_name: "Tienda Nube" },
      { ...buildSource({ id: "3", name: "Mu" }), collection_name: "Árbol" },
      { ...buildSource({ id: "4", name: "Beta" }), collection_name: "Legales 10" },
      { ...buildSource({ id: "5", name: "Gama" }), collection_name: "Legales 2" },
    ];

    // es-locale + numeric, like every other text column: "Árbol" before "Legales",
    // "Legales 2" before "Legales 10".
    expect(names(sortSources(rows, "collection", "asc", LABELS))).toEqual([
      "Mu",
      "Gama",
      "Beta",
      "Alfa",
      "Zeta",
    ]);
    // Descending reverses the collections, NOT the names inside one.
    expect(names(sortSources(rows, "collection", "desc", LABELS))).toEqual([
      "Alfa",
      "Zeta",
      "Beta",
      "Gama",
      "Mu",
    ]);
  });
});

describe("sortSources — numeric column", () => {
  it("test_sort_sources_orders_chunk_count_numerically_not_lexicographically", () => {
    // Lexicographic ascending would give 10, 2, 9 — the classic string-sort
    // defect on a numeric column.
    const sources = [
      buildSource({ id: "1", name: "Nueve", chunk_count: 9 }),
      buildSource({ id: "2", name: "Diez", chunk_count: 10 }),
      buildSource({ id: "3", name: "Dos", chunk_count: 2 }),
    ];

    expect(names(sortSources(sources, "chunk_count", "asc", LABELS))).toEqual([
      "Dos",
      "Nueve",
      "Diez",
    ]);
    expect(names(sortSources(sources, "chunk_count", "desc", LABELS))).toEqual([
      "Diez",
      "Nueve",
      "Dos",
    ]);
  });
});

describe("sortSources — pure and total", () => {
  it("test_sort_sources_is_total_and_does_not_mutate_its_input", () => {
    const sources = [
      buildSource({ id: "1", name: "Zeta" }),
      buildSource({ id: "2", name: "Alfa" }),
    ];
    const snapshot = names(sources);

    const sorted = sortSources(sources, "name", "asc", LABELS);

    expect(names(sorted)).toEqual(["Alfa", "Zeta"]);
    // The caller's array is untouched — React state elsewhere holds this exact
    // reference, and sorting it in place would mutate rendered state.
    expect(names(sources)).toEqual(snapshot);
    expect(sorted).not.toBe(sources);
  });

  it("test_sort_sources_returns_the_input_order_when_no_sort_key_is_active", () => {
    const sources = [
      buildSource({ id: "1", name: "Zeta" }),
      buildSource({ id: "2", name: "Alfa" }),
    ];

    expect(names(sortSources(sources, null, "asc", LABELS))).toEqual([
      "Zeta",
      "Alfa",
    ]);
  });

  it("test_sort_sources_returns_an_empty_array_for_an_empty_input_list", () => {
    expect(sortSources([], "name", "asc", LABELS)).toEqual([]);
  });
});
