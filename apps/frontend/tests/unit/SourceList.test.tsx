/**
 * SourceList.test.tsx — Strict TDD (RED first, then GREEN via T2-11).
 *
 * Tests for SourceList pure molecule: props-only, no hooks, no store.
 * Tasks: T2-10 (RED), T2-11 (IMPL makes this GREEN); Phase 19 (web-source-upload-and-delete)
 * revises the delete-affordance assertions below — the delete control now
 * renders ONLY when `onRequestDelete` is supplied (delete-affordance-gated-by-delete-tier),
 * so every OTHER caller of this component is unaffected (no prop = no change).
 * Spec: R-DP-01, R-DP-02, delete-affordance-gated-by-delete-tier, source-list-keyed-by-source-id
 *
 * Tests:
 *   test_renders_source_name
 *   test_renders_type_badge
 *   test_renders_status_badge_completed_success_color
 *   test_renders_status_badge_failed_danger_color
 *   test_renders_status_badge_queued_muted_color
 *   test_renders_status_badge_processing_warning_color
 *   test_renders_chunk_count_number
 *   test_renders_dash_when_chunk_count_is_zero
 *   test_renders_without_provider_pure
 *   test_no_delete_button (revised: absent WITHOUT onRequestDelete)
 *   test_delete_button_present_with_onRequestDelete_and_click_passes_source_id
 *   test_no_edit_button
 *   test_rows_keyed_and_referenced_by_id_not_name_type_composite
 */

import { describe, it, expect, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import type { SourceSummary } from "@/types/api";

// Import will fail (RED) until SourceList is implemented in T2-11
import {
  SourceList,
  RETRYABLE_FAILURE_CODES,
  failureReasonFor,
} from "@/components/molecules/SourceList";

const MOCK_SOURCES: SourceSummary[] = [
  { id: "src-1", name: "Meeting Notes Q1", type: "manual", status: "completed", chunk_count: 12 },
  { id: "src-2", name: "Drive Folder", type: "google_drive", status: "failed", chunk_count: 3 },
  { id: "src-3", name: "Video Transcript", type: "video", status: "queued", chunk_count: 0 },
  { id: "src-4", name: "Open Project WP", type: "openproject", status: "processing", chunk_count: 7 },
  { id: "src-5", name: "Pending Audio", type: "transcript", status: "pending_transcription", chunk_count: 0 },
];

describe("SourceList — pure molecule", () => {
  it("test_renders_source_name", () => {
    render(<SourceList sources={MOCK_SOURCES} />);
    expect(screen.getByText("Meeting Notes Q1")).toBeInTheDocument();
    expect(screen.getByText("Drive Folder")).toBeInTheDocument();
  });

  it("test_renders_type_badge", () => {
    render(<SourceList sources={MOCK_SOURCES} />);
    // Each source type should appear as a badge
    expect(screen.getByTestId("type-badge-manual")).toBeInTheDocument();
    expect(screen.getByTestId("type-badge-google_drive")).toBeInTheDocument();
    expect(screen.getByTestId("type-badge-video")).toBeInTheDocument();
    expect(screen.getByTestId("type-badge-openproject")).toBeInTheDocument();
    expect(screen.getByTestId("type-badge-transcript")).toBeInTheDocument();
  });

  it("test_renders_status_badge_completed_success_color", () => {
    render(<SourceList sources={[MOCK_SOURCES[0]]} />);
    const badge = screen.getByTestId("status-badge-completed");
    expect(badge).toBeInTheDocument();
    // success token — data-variant="success"
    expect(badge).toHaveAttribute("data-variant", "success");
  });

  it("test_renders_status_badge_failed_danger_color", () => {
    render(<SourceList sources={[MOCK_SOURCES[1]]} />);
    const badge = screen.getByTestId("status-badge-failed");
    expect(badge).toBeInTheDocument();
    expect(badge).toHaveAttribute("data-variant", "danger");
  });

  it("test_renders_status_badge_queued_muted_color", () => {
    render(<SourceList sources={[MOCK_SOURCES[2]]} />);
    const badge = screen.getByTestId("status-badge-queued");
    expect(badge).toBeInTheDocument();
    expect(badge).toHaveAttribute("data-variant", "muted");
  });

  it("test_renders_status_badge_processing_warning_color", () => {
    render(<SourceList sources={[MOCK_SOURCES[3]]} />);
    const badge = screen.getByTestId("status-badge-processing");
    expect(badge).toBeInTheDocument();
    expect(badge).toHaveAttribute("data-variant", "warning");
  });

  it("test_renders_chunk_count_number", () => {
    render(<SourceList sources={[MOCK_SOURCES[0]]} />);
    // chunk_count=12 → "12" visible
    expect(screen.getByText("12")).toBeInTheDocument();
  });

  it("test_renders_dash_when_chunk_count_is_zero", () => {
    render(<SourceList sources={[MOCK_SOURCES[2]]} />);
    // chunk_count=0 → "—" (em dash)
    expect(screen.getByText("—")).toBeInTheDocument();
  });

  it("test_renders_without_provider_pure", () => {
    // Must render without any context provider — pure molecule
    expect(() =>
      render(<SourceList sources={MOCK_SOURCES} />)
    ).not.toThrow();
  });

  it("test_no_delete_button", () => {
    // Revised (Phase 19, web-source-upload-and-delete): the delete control is
    // absent when `onRequestDelete` is NOT supplied — every existing caller
    // that doesn't pass it stays exactly as before (delete-affordance-gated-by-delete-tier).
    render(<SourceList sources={MOCK_SOURCES} />);
    expect(screen.queryByRole("button", { name: /eliminar|delete|borrar/i })).not.toBeInTheDocument();
  });

  it("test_delete_button_present_with_onRequestDelete_and_click_passes_source_id", async () => {
    const user = userEvent.setup();
    const onRequestDelete = vi.fn();
    render(<SourceList sources={MOCK_SOURCES} onRequestDelete={onRequestDelete} />);

    const deleteButtons = screen.getAllByRole("button", { name: /eliminar|delete|borrar/i });
    expect(deleteButtons.length).toBe(MOCK_SOURCES.length);

    await user.click(deleteButtons[0]);
    expect(onRequestDelete).toHaveBeenCalledWith(MOCK_SOURCES[0].id);
  });

  it("test_rows_keyed_and_referenced_by_id_not_name_type_composite", async () => {
    const user = userEvent.setup();
    const onRequestDelete = vi.fn();
    const duplicateNameSources: SourceSummary[] = [
      { id: "src-dup-1", name: "smoke-doc", type: "manual", status: "completed", chunk_count: 1 },
      { id: "src-dup-2", name: "smoke-doc", type: "manual", status: "completed", chunk_count: 2 },
    ];
    render(<SourceList sources={duplicateNameSources} onRequestDelete={onRequestDelete} />);

    const deleteButtons = screen.getAllByRole("button", { name: /eliminar|delete|borrar/i });
    expect(deleteButtons.length).toBe(2);

    await user.click(deleteButtons[1]);
    expect(onRequestDelete).toHaveBeenCalledWith("src-dup-2");
    expect(onRequestDelete).not.toHaveBeenCalledWith("src-dup-1");
  });

  it("test_no_edit_button", () => {
    render(<SourceList sources={MOCK_SOURCES} />);
    // Read-only panel: NO edit controls (R-DP-01)
    expect(screen.queryByRole("button", { name: /editar|edit/i })).not.toBeInTheDocument();
  });

  it("test_empty_sources_renders_empty", () => {
    const { container } = render(<SourceList sources={[]} />);
    // With empty sources, the list container should be empty or render nothing
    expect(screen.queryByTestId("type-badge-manual")).not.toBeInTheDocument();
    // No crash
    expect(container).toBeTruthy();
  });
});

// ---------------------------------------------------------------------------
// sources-debt-paydown, slice B (task 3.7): failure reason + correlation id.
// One test per `failureReasonFor` branch (5 codes + null); the correlation id
// renders as the first 8 chars with the full id in `title`; a non-`failed`
// row renders neither (spec: failed-source-shows-reason-and-correlation-id).
// ---------------------------------------------------------------------------

describe("SourceList — failure reason + correlation id (sources-debt-paydown)", () => {
  const FAILED_ID = "a1b2c3d4-e5f6-47a8-89ab-cdef01234567";

  function failedSource(failure_code: string | null): SourceSummary {
    return {
      id: FAILED_ID,
      name: "Broken Source",
      type: "manual",
      status: "failed",
      chunk_count: 0,
      failure_code,
    };
  }

  it("test_failure_reason_parse_failed", () => {
    render(<SourceList sources={[failedSource("parse_failed")]} />);
    expect(screen.getByTestId("failure-reason")).toHaveTextContent(/leer el archivo/i);
  });

  it("test_failure_reason_no_text_extracted", () => {
    render(<SourceList sources={[failedSource("no_text_extracted")]} />);
    expect(screen.getByTestId("failure-reason")).toHaveTextContent(/texto/i);
  });

  it("test_failure_reason_enqueue_failed", () => {
    render(<SourceList sources={[failedSource("enqueue_failed")]} />);
    const reason = screen.getByTestId("failure-reason");
    expect(reason).toHaveTextContent(/cola/i);
    // reintentar-fuentes-fallidas, rule 5: the row's «Reintentar», never a re-upload.
    expect(reason).not.toHaveTextContent(/subirla de nuevo|subirlo de nuevo|sobrescribir/i);
  });

  it("test_failure_reason_invalid_job_payload", () => {
    render(<SourceList sources={[failedSource("invalid_job_payload")]} />);
    expect(screen.getByTestId("failure-reason")).toHaveTextContent(/problema interno/i);
  });

  it("test_failure_reason_unknown_degrades_to_generic", () => {
    render(<SourceList sources={[failedSource("unknown")]} />);
    expect(screen.getByTestId("failure-reason")).toHaveTextContent(/error inesperado/i);
  });

  // ingest-nul-sanitization-and-worker-logging (task 3.4) — the consumer half
  // of the manual pair with `_failure_code` in `api/routers/sources.py`.
  // Nothing enforces that pairing, so this test is what catches a producer
  // shipped without its copy: without the `persistence_failed` key the render
  // silently falls through to GENERIC_FAILURE_REASON and the user is told
  // "error inesperado" for a cause the system knows exactly.
  //
  // reintentar-fuentes-fallidas: the recovery path is now the row's
  // «Reintentar» button. «Sobrescribir» (re-upload the same file) is gone from
  // this copy: a Drive source has nothing to re-upload.
  it("test_failure_reason_persistence_failed_is_actionable_not_generic", () => {
    render(<SourceList sources={[failedSource("persistence_failed")]} />);
    const reason = screen.getByTestId("failure-reason");
    // Names the recovery path — the point of the code existing at all.
    expect(reason).toHaveTextContent(/reintentar/i);
    expect(reason).not.toHaveTextContent(/sobrescribir/i);
    // And is NOT the generic fallback.
    expect(reason).not.toHaveTextContent(/error inesperado/i);
  });

  // RELI-001 — the consumer half of the `storage_failed` pair. A pre-parse
  // download failure must NOT be told the story `persistence_failed` tells: its
  // copy asserts "Leímos el archivo" and instructs a re-upload with
  // «Sobrescribir», which for an S3 AccessDenied is a false claim plus a futile
  // instruction. This test pins both properties of the new copy.
  it("test_failure_reason_storage_failed_does_not_claim_the_file_was_read", () => {
    render(<SourceList sources={[failedSource("storage_failed")]} />);
    const reason = screen.getByTestId("failure-reason");
    // Names what actually happened: retrieval, not persistence.
    expect(reason).toHaveTextContent(/recuperar el archivo/i);
    // Must NOT assert the file was read...
    expect(reason).not.toHaveTextContent(/leímos el archivo/i);
    // ...nor instruct the overwrite retry that cannot fix a bucket permission.
    expect(reason).not.toHaveTextContent(/sobrescribir/i);
    // And is NOT the generic fallback this change exists to eliminate.
    expect(reason).not.toHaveTextContent(/error inesperado/i);
  });

  // The consumer half of the `timeout_failed` pair (arq's job_timeout). Two
  // properties matter and both come from real incidents:
  //
  //  1. It must not reuse the `persistence_failed` story. A cancellation can
  //     land before anything is read, so "Leímos el archivo" may be false.
  //  2. It must keep the size advice. Since the throttling backoff
  //     (resiliencia-throttling-embeddings) a timeout can also come from waits
  //     on a saturated provider, so «Reintentar» is a reasonable FIRST attempt
  //     (reintentar-fuentes-fallidas) — but a genuinely too-large file times out
  //     again, so splitting it stays named as the durable fix.
  it("test_failure_reason_timeout_failed_offers_retry_but_still_names_size_and_splitting", () => {
    render(<SourceList sources={[failedSource("timeout_failed")]} />);
    const reason = screen.getByTestId("failure-reason");
    // Offers the row's retry as a first attempt...
    expect(reason).toHaveTextContent(/reintentar/i);
    // ...and still names the size and the split, both of them.
    expect(reason).toHaveTextContent(/demasiado grande/i);
    expect(reason).toHaveTextContent(/partes más chicas/i);
    // Must NOT claim the file was read...
    expect(reason).not.toHaveTextContent(/leímos el archivo/i);
    // ...nor send the user down the overwrite path, which cannot fix a timeout.
    expect(reason).not.toHaveTextContent(/sobrescribir/i);
    // And is NOT the generic fallback — a code with no copy silently degrades to
    // it, so this assertion is what proves the pairing was actually completed.
    expect(reason).not.toHaveTextContent(/error inesperado/i);
  });

  // La otra mitad del par `orphaned`. Lo que se fija acá es que la copy NO
  // repita el consejo de `timeout_failed`: aquella culpa al tamaño y manda a
  // partir el archivo, y para un huérfano eso puede ser falso — la causa típica
  // es infraestructura, así que el MISMO archivo suele andar al reintentar.
  it("test_failure_reason_orphaned_offers_a_retry_and_never_blames_the_file", () => {
    render(<SourceList sources={[failedSource("orphaned")]} />);
    const reason = screen.getByTestId("failure-reason");
    // Nombra la interrupción y ofrece el camino que SÍ puede funcionar.
    expect(reason).toHaveTextContent(/se interrumpió/i);
    // No debe culpar al tamaño ni mandar a partir el archivo.
    expect(reason).not.toHaveTextContent(/demasiado grande|partes más chicas/i);
    // Ni afirmar que se leyó el archivo.
    expect(reason).not.toHaveTextContent(/leímos el archivo/i);
    // reintentar-fuentes-fallidas, regla 5: «Reintentar» en la fila, nunca un
    // re-upload ni «Sobrescribir».
    expect(reason).not.toHaveTextContent(/subirlo de nuevo|sobrescribir/i);
    // Y no es el genérico — un código sin copy degrada a él en silencio, así que
    // esta aserción es la que prueba que el emparejamiento se completó.
    expect(reason).not.toHaveTextContent(/error inesperado/i);
  });

  // La otra mitad del par `drive_fetch_failed` (drive-shared-drive-sync 3.14).
  // Lo que se fija es que NO reuse el diagnóstico de `storage_failed`: aquella
  // culpa a nuestro almacenamiento, y acá el objeto nunca existió porque Drive
  // se negó a producirlo — un re-upload no arregla un export que Drive rechaza.
  it("test_failure_reason_drive_fetch_failed_points_at_drive_and_not_at_our_storage", () => {
    render(<SourceList sources={[failedSource("drive_fetch_failed")]} />);
    const reason = screen.getByTestId("failure-reason");
    // Nombra a Drive, que es donde está el problema y la solución.
    expect(reason).toHaveTextContent(/google drive/i);
    // No culpa al almacenamiento nuestro ni manda a avisarle al equipo.
    expect(reason).not.toHaveTextContent(/archivo almacenado|problema del almacenamiento/i);
    // Ni afirma que se leyó el archivo.
    expect(reason).not.toHaveTextContent(/leímos el archivo/i);
    // Ni filtra el diagnóstico crudo o la credencial (U1).
    expect(reason).not.toHaveTextContent(/gserviceaccount|drive_fetch_failed:/i);
    // Y no es el genérico — un código sin copy degrada a él EN SILENCIO, así que
    // esta aserción es la única que prueba que el emparejamiento se completó.
    expect(reason).not.toHaveTextContent(/error inesperado/i);
  });

  // La otra mitad del par `drive_too_large` (corrección del review C-2). Lo que
  // se fija es que NO repita el consejo de `drive_fetch_failed`: aquella termina
  // en "subilo a mano", y el camino manual aplica EL MISMO tope, así que sería
  // una instrucción imposible — el defecto que RELI-001 cerró para
  // `storage_failed`.
  it("test_failure_reason_drive_too_large_never_sends_the_user_to_upload_by_hand", () => {
    render(<SourceList sources={[failedSource("drive_too_large")]} />);
    const reason = screen.getByTestId("failure-reason");
    // Nombra el tamaño, que es la causa real.
    expect(reason).toHaveTextContent(/tamaño máximo|reducilo|partes más chicas/i);
    // Y dice explícitamente que subirlo a mano no lo arregla.
    expect(reason).toHaveTextContent(/mismo límite/i);
    // No manda a revisarlo en Drive como si el problema fuera de Drive.
    expect(reason).not.toHaveTextContent(/revisalo en drive/i);
    // Ni filtra el diagnóstico crudo.
    expect(reason).not.toHaveTextContent(/drive_too_large:|bytes exceed/i);
    // Y no es el genérico — un código sin copy degrada a él EN SILENCIO.
    expect(reason).not.toHaveTextContent(/error inesperado/i);
  });

  // La otra mitad del par `embedding_throttled` (resiliencia-throttling-embeddings).
  // El proveedor de embeddings siguió saturado después de los reintentos
  // automáticos del job. Lo que se fija es que NO herede la copy de
  // `persistence_failed`, que es donde caía antes: "Leímos el archivo" y
  // «Sobrescribir» son falsos o imposibles acá — una fuente de Drive no tiene
  // nada que sobrescribir. Desde reintentar-fuentes-fallidas el camino real es el
  // botón «Reintentar» de la fila (antes: el identificador y el equipo, que la
  // re-encolaba con el comando de operación).
  it("test_failure_reason_embedding_throttled_never_sends_to_overwrite_or_claims_the_file_was_read", () => {
    render(<SourceList sources={[failedSource("embedding_throttled")]} />);
    const reason = screen.getByTestId("failure-reason");
    // Dice qué pasó: el proveedor estaba saturado y ya se reintentó solo.
    expect(reason).toHaveTextContent(/saturad/i);
    expect(reason).toHaveTextContent(/automáticamente/i);
    // Nombra «Reintentar» como el camino para reprocesarla.
    expect(reason).toHaveTextContent(/reintentar/i);
    // No manda a «Sobrescribir» ni a subirlo, ni afirma que se leyó el archivo.
    expect(reason).not.toHaveTextContent(/sobrescribir/i);
    expect(reason).not.toHaveTextContent(/leímos/i);
    expect(reason).not.toHaveTextContent(/subilo/i);
    // Nombra la acción por su rótulo, sin describir el control, y no deja
    // "más tarde" como única salida.
    expect(reason).not.toHaveTextContent(/botón/i);
    expect(reason).not.toHaveTextContent(/más tarde/i);
    // Y no es el genérico — un código sin copy degrada a él EN SILENCIO.
    expect(reason).not.toHaveTextContent(/error inesperado/i);
  });

  it("test_failure_reason_null_degrades_to_generic_never_raw", () => {
    // A legacy `failed` row with no failure_code MUST degrade to the SAME
    // generic copy as "unknown" — never nothing, never raw internals.
    render(<SourceList sources={[failedSource(null)]} />);
    expect(screen.getByTestId("failure-reason")).toHaveTextContent(/error inesperado/i);
  });

  // RISK-003 (review correction): `failureReasonFor` is documented as TOTAL
  // on ANY input, not merely the literal string "unknown" — this test uses a
  // code the closed set has never heard of at all (not the server's own
  // "unknown" sentinel) to prove the degradation is genuinely total, not
  // special-cased to one recognized fallback string.
  it("test_failure_reason_for_a_genuinely_unrecognized_future_code_degrades_to_generic", () => {
    render(<SourceList sources={[failedSource("some_future_code_the_frontend_never_learned")]} />);
    expect(screen.getByTestId("failure-reason")).toHaveTextContent(/error inesperado/i);
  });

  it("test_correlation_id_renders_first_8_chars_with_full_id_in_title", () => {
    render(<SourceList sources={[failedSource("parse_failed")]} />);
    const codeEl = screen.getByTitle(FAILED_ID);
    expect(codeEl).toHaveTextContent(FAILED_ID.slice(0, 8));
  });

  it("test_non_failed_row_renders_neither_reason_nor_correlation_id", () => {
    const completed: SourceSummary = {
      id: "src-ok",
      name: "Fine Source",
      type: "manual",
      status: "completed",
      chunk_count: 3,
      failure_code: null,
    };
    render(<SourceList sources={[completed]} />);
    expect(screen.queryByTestId("failure-reason")).not.toBeInTheDocument();
    expect(screen.queryByTitle("src-ok")).not.toBeInTheDocument();
  });
});

// ---------------------------------------------------------------------------
// reintentar-fuentes-fallidas (task 2.1): the retryable allowlist and the copy
// that points to «Reintentar». The backend owns the allowlist
// (`application/services/failure_codes.py::RETRYABLE_FAILURE_CODES`); its twin
// test there is `test_retryable_failure_codes_are_exactly_the_closed_allowlist`.
// Spec: sources-management §fila-fallida-reintentable-ofrece-reintentar,
//       §failed-source-shows-reason-and-correlation-id (rule 6).
// ---------------------------------------------------------------------------

/** The backend literal, copied verbatim. Changing one side alone fails here. */
const BACKEND_RETRYABLE_FAILURE_CODES = [
  "embedding_throttled",
  "orphaned",
  "persistence_failed",
  "enqueue_failed",
  "storage_failed",
  "timeout_failed",
];

/** The closed set of the classifier plus its `unknown` fallback. */
const CLOSED_FAILURE_CODES = [
  "parse_failed",
  "persistence_failed",
  "storage_failed",
  "timeout_failed",
  "orphaned",
  "drive_fetch_failed",
  "drive_too_large",
  "no_text_extracted",
  "enqueue_failed",
  "invalid_job_payload",
  "embedding_throttled",
  "unknown",
];

describe("SourceList — retryable failure codes (reintentar-fuentes-fallidas)", () => {
  it("test_frontend_retryable_failure_codes_mirror_the_backend_allowlist", () => {
    expect(Array.from(RETRYABLE_FAILURE_CODES).sort()).toEqual([...BACKEND_RETRYABLE_FAILURE_CODES].sort());
    // Anti-vacuity: a set, not a list with a duplicate hiding a missing code.
    expect(new Set(RETRYABLE_FAILURE_CODES).size).toBe(BACKEND_RETRYABLE_FAILURE_CODES.length);
  });

  it.each(CLOSED_FAILURE_CODES)(
    "test_failure_reason_mentions_retry_exactly_for_the_retryable_codes (%s)",
    (code) => {
      const copy = failureReasonFor(code);
      if (BACKEND_RETRYABLE_FAILURE_CODES.includes(code)) {
        expect(copy).toMatch(/reintentar/i);
      } else {
        expect(copy).not.toMatch(/reintentar/i);
      }
      // Every code of the closed set except the fallback has its OWN copy: a
      // code that silently degraded to the generic message would pass the
      // negative branch above for the wrong reason.
      if (code !== "unknown") {
        expect(copy).not.toBe(failureReasonFor("unknown"));
      }
    }
  );
});
