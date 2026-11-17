/**
 * SourcesPanel.test.tsx — Strict TDD (RED first, then GREEN via T2-11).
 *
 * Tests for SourcesPanel organism: uses useSources hook internally.
 * Tasks: T2-10 (RED), T2-11 (IMPL makes this GREEN); Phase 19
 * (web-source-upload-and-delete) adds the delete flow — gated by
 * `useCan("DELETE", collectionId)`, absent (not disabled) for every role
 * without that tier, per delete-affordance-gated-by-delete-tier.
 * Spec: R-DP-03, R-DP-04, R-DP-05, R-DP-06, delete-affordance-gated-by-delete-tier
 *
 * Tests (kept in sync with the file below — READABILITY-006: a stale test
 * map that undercounts the file's tests reads as coverage documentation but
 * lies about it):
 *   test_renders_nothing_while_the_collections_set_is_loading
 *   test_renders_nothing_while_no_collection_has_answered
 *   test_renders_empty_state_when_no_sources
 *   test_renders_error_state_on_failure
 *   test_renders_no_project_prompt_when_no_active_project
 *   test_does_not_call_api_when_no_active_project
 *   test_renders_source_list_on_success
 *   test_no_delete_controls_in_success_state (revised: gated by useCan("DELETE"))
 *   test_delete_controls_visible_and_confirm_calls_useDeleteSource_with_row_id
 *   test_delete_error_keeps_dialog_open_with_distinct_409_copy
 *   test_delete_error_without_http_status_still_shows_generic_message
 *   test_the_delete_gate_asks_for_the_admin_subject_not_a_permission
 *   test_delete_dialog_keeps_source_name_snapshot_after_row_leaves_list
 *   test_cancel_closes_dialog_without_calling_delete_mutation
 *   test_delete_success_closes_dialog
 *   test_sources_panel_shows_arrived_rows_without_any_loading_notice
 *   test_sources_panel_never_shows_the_empty_state_while_a_collection_is_pending
 *   test_sources_panel_names_the_failed_collection_while_another_is_still_pending
 *   test_sources_panel_renders_nothing_while_no_collection_has_answered
 *   test_sources_panel_names_the_failed_collection_and_retries_it
 *   test_sources_panel_all_failed_names_every_collection
 *   test_sources_panel_empty_message_for_several_collections
 *   test_sources_panel_deletes_with_the_rows_own_collection
 *   test_retry_pending_state_is_per_row_and_derived_from_mutation_state
 *   test_retry_error_shows_a_panel_alert_with_distinct_409_503_and_generic_copy
 *   test_row_retry_button_name_does_not_collide_with_the_collection_reload_retry
 *   test_a_retried_row_shows_the_server_status_after_invalidation_without_polling
 *   test_no_row_retry_button_for_a_subject_that_is_not_the_admin
 *
 * reintentar-fuentes-fallidas: the panel now also owns `useRetrySource` (a REAL
 * `useMutation` + `useMutationState`), so every render goes through a fresh
 * `QueryClientProvider` (`render` below wraps RTL's), and the HTTP boundary
 * (`apiClient`) is a hoisted spy. The retry tests run the real hook on purpose:
 * a `vi.fn()` double of it could not show per-row pending derived from the
 * mutation cache.
 *
 * selector-multiple-de-colecciones: the panel receives the SELECTED collections
 * (`collections`) and reads `useSourcesOfCollections`, one query per collection.
 * `mockHook` below keeps the single-collection tests readable: it answers every
 * collection with the same useQuery-shaped state. The multi-collection tests at
 * the end use `mockResults` to answer each collection on its own.
 */

import { describe, it, expect, vi, beforeEach, type Mock } from "vitest";
import { render as rtlRender, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import React, { useState } from "react";
import type { ReactNode } from "react";
import type { SourceSummary } from "@/types/api";
import type { CollectionSourceSummary } from "@/lib/collectionSources";

// ---------------------------------------------------------------------------
// Mocks — SourcesPanel is an organism that uses these hooks internally
// ---------------------------------------------------------------------------

vi.mock("@/lib/api/useSources");
// The spy is hoisted and handed to the factory, so the test never imports
// `@/lib/api/client` — that import trips the `components/ -> lib/api/client`
// lint boundary. Everything else in the module stays real.
const { apiClient } = vi.hoisted(() => ({
  apiClient: vi.fn<(path: string, init?: RequestInit) => Promise<unknown>>(),
}));
vi.mock("@/lib/api/client", async (importOriginal) => ({
  ...(await importOriginal<Record<string, unknown>>()),
  apiClient,
}));
vi.mock("@/lib/api/useDeleteSource", () => ({
  useDeleteSource: vi.fn(),
}));
vi.mock("@/lib/auth/useCan", () => ({
  useCan: vi.fn(),
  // PR2b: el borrado de una fuente ajena lo gatea el SUJETO Admin
  // (`require_admin_subject()` en el backend), no un permiso nombrado —
  // ninguno de los 11 cubre esa operacion. `SourcesPanel` paso a leer este
  // hook, asi que el mock del modulo tiene que exportarlo o vitest falla al
  // resolverlo (y el sintoma no nombra la causa: 16 tests con el mismo error de
  // mock).
  useIsAdminSubject: vi.fn(),
}));

// Import after mock declaration
import { useSources, useSourcesOfCollections } from "@/lib/api/useSources";
import { useDeleteSource } from "@/lib/api/useDeleteSource";
import { useCan, useIsAdminSubject } from "@/lib/auth/useCan";

// Import will fail (RED) until SourcesPanel is implemented in T2-11
import { SourcesPanel } from "@/components/organisms/SourcesPanel";
import { SourcesTableSection } from "@/components/molecules/SourcesTableSection";
import { DEFAULT_SOURCES_VIEW } from "@/lib/sourcesView";

/** A fresh QueryClient per render: `SourcesPanel` reads the mutation cache. */
function QueryWrapper({ children }: { children: ReactNode }) {
  const [client] = useState(
    () =>
      new QueryClient({
        defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
      })
  );
  return <QueryClientProvider client={client}>{children}</QueryClientProvider>;
}

function render(ui: React.ReactElement) {
  return rtlRender(ui, { wrapper: QueryWrapper });
}

// ---------------------------------------------------------------------------
// Helpers
// ---------------------------------------------------------------------------

type UseSourcesReturn = ReturnType<typeof useSources>;
type UseDeleteSourceReturn = ReturnType<typeof useDeleteSource>;

const mockUseCan = vi.mocked(useCan);
const mockUseIsAdminSubject = vi.mocked(useIsAdminSubject);
const mockDeleteMutate = vi.fn();

/** The single selected collection most tests render with. */
const PROJ_1 = [{ id: "proj-1", name: "Tienda Nube" }];

/**
 * Answers EVERY selected collection with the same useQuery-shaped state, mapped
 * onto the `status` `useSourcesOfCollections` reports.
 */
function mockHook(overrides: Partial<UseSourcesReturn>) {
  const state = {
    data: undefined,
    isSuccess: false,
    isError: false,
    ...overrides,
  } as UseSourcesReturn;
  const status = state.isError ? "error" : state.isSuccess ? "success" : "pending";
  vi.mocked(useSourcesOfCollections).mockImplementation((collections) =>
    collections.map((collection) => ({
      collection,
      status,
      data: state.data,
      refetch: vi.fn(),
    }))
  );
}

type MockResult = { status: "pending" | "error" | "success"; data?: SourceSummary[] };

/** Answers each collection id on its own; returns the per-collection `refetch` spies. */
function mockResults(byId: Record<string, MockResult>) {
  const refetches: Record<string, Mock<() => void>> = {};
  for (const id of Object.keys(byId)) refetches[id] = vi.fn<() => void>();
  vi.mocked(useSourcesOfCollections).mockImplementation((collections) =>
    collections.map((collection) => ({
      collection,
      status: byId[collection.id].status,
      data: byId[collection.id].data,
      refetch: refetches[collection.id],
    }))
  );
  return refetches;
}

function mockDeleteHook(overrides?: Record<string, unknown>) {
  vi.mocked(useDeleteSource).mockReturnValue({
    mutate: mockDeleteMutate,
    isPending: false,
    isSuccess: false,
    isError: false,
    isIdle: true,
    data: undefined,
    error: null,
    reset: vi.fn(),
    mutateAsync: vi.fn(),
    status: "idle",
    variables: undefined,
    context: undefined,
    failureCount: 0,
    failureReason: null,
    isPaused: false,
    submittedAt: 0,
    ...overrides,
  } as unknown as UseDeleteSourceReturn);
}

const MOCK_SOURCES: SourceSummary[] = [
  { id: "src-1", name: "Meeting Notes Q1", type: "manual", status: "completed", chunk_count: 12 },
  { id: "src-2", name: "Drive Folder", type: "google_drive", status: "queued", chunk_count: 0 },
];

// ---------------------------------------------------------------------------
// Tests
// ---------------------------------------------------------------------------

describe("SourcesPanel — organism", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    mockDeleteHook();
    mockUseCan.mockReturnValue(false);
mockUseIsAdminSubject.mockReturnValue(false); // default: no DELETE tier (analyst/qa/viewer)
  });

  // fuentes-sin-skeleton: while loading the panel renders NOTHING — no skeleton,
  // no spinner, no copy. Above all NOT the empty-state copy nor the "Seleccioná"
  // prompt: saying "no hay fuentes" before any answer arrived is a lie.
  it("test_renders_nothing_while_the_collections_set_is_loading", () => {
    mockHook({ isLoading: true, isPending: true, isFetching: true });
    const { container } = render(<SourcesPanel collections={undefined} />);
    expect(container).toBeEmptyDOMElement();
    expect(screen.queryByText(/no hay fuentes/i)).not.toBeInTheDocument();
    expect(screen.queryByText(/seleccioná/i)).not.toBeInTheDocument();
  });

  it("test_renders_nothing_while_no_collection_has_answered", () => {
    mockHook({ isLoading: true, isPending: true, isFetching: true });
    const { container } = render(<SourcesPanel collections={PROJ_1} />);
    expect(container).toBeEmptyDOMElement();
    expect(screen.queryByText(/no hay fuentes/i)).not.toBeInTheDocument();
    expect(screen.queryByText(/seleccioná/i)).not.toBeInTheDocument();
  });

  // R-DP-03 — empty state
  it("test_renders_empty_state_when_no_sources", () => {
    mockHook({ isLoading: false, isPending: false, isSuccess: true, data: [] });
    render(<SourcesPanel collections={PROJ_1} />);
    expect(screen.getByText(/no hay fuentes ingresadas/i)).toBeInTheDocument();
  });

  // sources-management §la-copy-de-estados-vacios-de-fuentes-dice-coleccion
  it("test_sources_panel_empty_message_says_collection", () => {
    // THE SIBLING ABOVE CANNOT FAIL FOR THIS CHANGE. `/no hay fuentes
    // ingresadas/i` matches the old copy AND the new one, so it is not coverage
    // of the rename — it is coverage of the empty state existing. This test is
    // the one that can go red.
    mockHook({ isLoading: false, isPending: false, isSuccess: true, data: [] });
    render(<SourcesPanel collections={PROJ_1} />);
    const empty = screen.getByTestId("sources-empty");
    expect(empty.textContent ?? "").toMatch(/colecci[oó]n/i);
    expect(empty.textContent ?? "").not.toMatch(/proyectos?/i);
  });

  // R-DP-06 — error state
  it("test_renders_error_state_on_failure", () => {
    mockHook({
      isLoading: false,
      isPending: false,
      isError: true,
      error: new Error("Network failure"),
    });
    render(<SourcesPanel collections={PROJ_1} />);
    expect(screen.getByText(/error al cargar las fuentes/i)).toBeInTheDocument();
  });

  // R-DP-04 — no project selected
  it("test_renders_no_project_prompt_when_no_active_project", () => {
    // When no collectionId, SourcesPanel must show a prompt — NOT call useSources with a real id
    mockHook({ isLoading: false, isPending: true });
    render(<SourcesPanel collections={[]} />);
    expect(screen.getByText(/seleccioná una colección/i)).toBeInTheDocument();
  });

  // R-DP-04 — API must NOT be called when no project
  it("test_does_not_call_api_when_no_active_project", () => {
    mockHook({ isLoading: false, isPending: true });
    render(<SourcesPanel collections={[]} />);
    // An empty selection hands the fan-out an empty list — zero queries, zero
    // requests (`useSourcesOfCollections([])` builds no query at all).
    expect(useSourcesOfCollections).toHaveBeenCalled();
    for (const call of vi.mocked(useSourcesOfCollections).mock.calls) {
      expect(call[0]).toEqual([]);
    }
    expect(useSources).not.toHaveBeenCalled();
  });

  // R-DP-01 — renders SourceList on success
  it("test_renders_source_list_on_success", () => {
    mockHook({
      isLoading: false,
      isPending: false,
      isSuccess: true,
      data: MOCK_SOURCES,
    });
    render(<SourcesPanel collections={PROJ_1} />);
    // Source names should be visible via SourceList
    expect(screen.getByText("Meeting Notes Q1")).toBeInTheDocument();
    expect(screen.getByText("Drive Folder")).toBeInTheDocument();
  });

  // Revised (Phase 19, web-source-upload-and-delete): gated by useCan("DELETE"),
  // not an unconditional read-only panel. analyst/qa/viewer (WRITE but not
  // DELETE) must see NO delete or re-ingest controls at all — absent, not disabled.
  it("test_no_delete_controls_in_success_state", () => {
    mockUseCan.mockReturnValue(false);
mockUseIsAdminSubject.mockReturnValue(false);
    mockHook({
      isLoading: false,
      isPending: false,
      isSuccess: true,
      data: MOCK_SOURCES,
    });
    render(<SourcesPanel collections={PROJ_1} />);
    expect(
      screen.queryByRole("button", { name: /eliminar|delete|borrar|reingest|re-ingest/i })
    ).not.toBeInTheDocument();
  });

  // project_manager/org_admin (useCan("DELETE") === true) sees the delete
  // affordance; confirming in DeleteConfirmDialog calls useDeleteSource with
  // that row's id.
  it("test_delete_controls_visible_and_confirm_calls_useDeleteSource_with_row_id", async () => {
    const user = userEvent.setup();
    mockUseCan.mockReturnValue(true);
mockUseIsAdminSubject.mockReturnValue(true);
    mockHook({
      isLoading: false,
      isPending: false,
      isSuccess: true,
      data: MOCK_SOURCES,
    });
    render(<SourcesPanel collections={PROJ_1} />);

    const deleteButtons = screen.getAllByRole("button", { name: /eliminar|delete|borrar/i });
    expect(deleteButtons.length).toBeGreaterThan(0);

    await user.click(deleteButtons[0]);
    // The confirmation dialog opens and names the source
    expect(screen.getByRole("dialog")).toBeInTheDocument();

    const confirmBtn = screen.getByRole("button", { name: /^eliminar$/i });
    await user.click(confirmBtn);

    expect(mockDeleteMutate).toHaveBeenCalledOnce();
    const [variables] = mockDeleteMutate.mock.calls[0] as [{ collection_id: string; source_id: string }];
    expect(variables.source_id).toBe(MOCK_SOURCES[0].id);
    expect(variables.collection_id).toBe("proj-1");
  });

  // A delete error (e.g. 409 lock-timeout) keeps the dialog open and shows
  // distinct copy — the list is not invalidated (design.md D13, CF-2).
  //
  // RELI-003: this test's name claims it exercises a failed confirm, but it
  // previously never clicked confirm — it just preset `isError: true` before
  // render and opened the dialog. Fixed to actually click confirm, THEN
  // reflect the mutation's reactive error state (the static mock is
  // refreshed post-click to mirror what TanStack Query would do once the
  // mutation settles) and assert the dialog still shows the 409 copy.
  it("test_delete_error_keeps_dialog_open_with_distinct_409_copy", async () => {
    const user = userEvent.setup();
    mockUseCan.mockReturnValue(true);
mockUseIsAdminSubject.mockReturnValue(true);
    mockHook({
      isLoading: false,
      isPending: false,
      isSuccess: true,
      data: MOCK_SOURCES,
    });
    const { rerender } = render(<SourcesPanel collections={PROJ_1} />);

    const deleteButtons = screen.getAllByRole("button", { name: /eliminar|delete|borrar/i });
    await user.click(deleteButtons[0]);
    expect(screen.getByRole("dialog")).toBeInTheDocument();
    expect(screen.queryByTestId("delete-error-message")).not.toBeInTheDocument();

    const confirmBtn = screen.getByRole("button", { name: /^eliminar$/i });
    await user.click(confirmBtn);
    expect(mockDeleteMutate).toHaveBeenCalledOnce();

    // Reflect the 409 failure that just occurred.
    mockDeleteHook({ isError: true, error: { status: 409 } });
    rerender(<SourcesPanel collections={PROJ_1} />);

    // Dialog stays open and shows the 409-specific retry copy (RELI-003
    // residual, design.md D12): assert the actual STRING, not just presence
    // — presence alone would also pass for the generic fallback copy.
    expect(screen.getByRole("dialog")).toBeInTheDocument();
    expect(screen.getByTestId("delete-error-message")).toHaveTextContent(
      "Esta fuente está siendo procesada en este momento"
    );
  });

  // RESIL-102: a network failure (offline/DNS/CORS) rejects `fetch` itself,
  // so the thrown error is a statusless TypeError, not an ApiError. The
  // dialog must still show a generic failure message — not render nothing.
  it("test_delete_error_without_http_status_still_shows_generic_message", async () => {
    const user = userEvent.setup();
    mockUseCan.mockReturnValue(true);
mockUseIsAdminSubject.mockReturnValue(true);
    mockDeleteHook({ isError: true, error: new TypeError("Failed to fetch") });
    mockHook({
      isLoading: false,
      isPending: false,
      isSuccess: true,
      data: MOCK_SOURCES,
    });
    render(<SourcesPanel collections={PROJ_1} />);

    const deleteButtons = screen.getAllByRole("button", { name: /eliminar|delete|borrar/i });
    await user.click(deleteButtons[0]);

    expect(screen.getByRole("dialog")).toBeInTheDocument();
    expect(screen.getByTestId("delete-error-message")).toBeInTheDocument();
  });

  // Task 2.6 (design.md D5/D6) — an ApiTimeoutError carries `{ timeout: true }`
  // (a structural marker, read via the established cast pattern — never a
  // real `client.ts` import). The dialog must render non-committal timeout
  // copy, distinct from the 409/generic copy, AND must be dismissible once
  // the mutation settles (isPending flips false) — the timeout bound IS
  // DELETE_TIMEOUT_MS itself, owned by useDeleteSource; SourcesPanel adds no
  // timer of its own.
  it("test_delete_timeout_renders_timeout_copy_and_dialog_is_dismissible_afterward", async () => {
    const user = userEvent.setup();
    mockUseCan.mockReturnValue(true);
mockUseIsAdminSubject.mockReturnValue(true);
    mockHook({
      isLoading: false,
      isPending: false,
      isSuccess: true,
      data: MOCK_SOURCES,
    });
    const { rerender } = render(<SourcesPanel collections={PROJ_1} />);

    const deleteButtons = screen.getAllByRole("button", { name: /eliminar|delete|borrar/i });
    await user.click(deleteButtons[0]);
    const confirmBtn = screen.getByRole("button", { name: /^eliminar$/i });
    await user.click(confirmBtn);
    expect(mockDeleteMutate).toHaveBeenCalledOnce();

    // Reflect the timeout that just settled — isPending flips back to false.
    mockDeleteHook({ isError: true, isPending: false, error: { timeout: true } });
    rerender(<SourcesPanel collections={PROJ_1} />);

    expect(screen.getByRole("dialog")).toBeInTheDocument();
    expect(screen.getByTestId("delete-error-message")).toHaveTextContent(
      "No pudimos confirmar si la fuente se eliminó"
    );

    // Dismissible afterwards — the settled (non-pending) state re-enables
    // both Escape and the header X (RESIL-106's guard only blocks while
    // isPending).
    await user.keyboard("{Escape}");
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
  });

  // RELI-002 + RISK-002: the frozen DELETE-not-WRITE tier gate (decision 8)
  // must be asserted, not merely mocked with `mockReturnValue` (which
  // ignores arguments and would keep passing even if the gate switched to
  // useCan("WRITE", collectionId)).
  it("test_the_delete_gate_asks_for_the_admin_subject_not_a_permission", () => {
    mockUseCan.mockReturnValue(true);
mockUseIsAdminSubject.mockReturnValue(true);
    mockHook({
      isLoading: false,
      isPending: false,
      isSuccess: true,
      data: MOCK_SOURCES,
    });
    render(<SourcesPanel collections={PROJ_1} />);
    // PR2b: el borrado de una fuente AJENA no lo cubre ninguno de los 11
    // `permission_key`, asi que el backend lo gatea con el SUJETO Admin
    // (`require_admin_subject()`) y el frontend espeja eso. Se asevera que se
    // llamo SIN argumentos: un `useCan(<clave>)` aca seria pedir un permiso
    // que no existe, y devolveria `false` para siempre — escondiendo el
    // control sin que ningun test falle.
    expect(mockUseIsAdminSubject).toHaveBeenCalledWith();
  });

  // RISK-001 + READABILITY-005: the dialog must SNAPSHOT the source name
  // when it opens, not re-derive it from live query data. Otherwise, if the
  // row leaves the list while the dialog is held open after an error (the
  // exact case D13 designed the dialog to stay open for), the title
  // degrades to `¿Eliminar ""?`.
  it("test_delete_dialog_keeps_source_name_snapshot_after_row_leaves_list", async () => {
    const user = userEvent.setup();
    mockUseCan.mockReturnValue(true);
mockUseIsAdminSubject.mockReturnValue(true);
    mockHook({
      isLoading: false,
      isPending: false,
      isSuccess: true,
      data: MOCK_SOURCES,
    });
    const { rerender } = render(<SourcesPanel collections={PROJ_1} />);

    const deleteButtons = screen.getAllByRole("button", { name: /eliminar|delete|borrar/i });
    await user.click(deleteButtons[0]);
    expect(screen.getByRole("dialog")).toBeInTheDocument();
    expect(
      screen.getByText(`¿Eliminar "${MOCK_SOURCES[0].name}"?`)
    ).toBeInTheDocument();

    // The delete fails (dialog stays open per D13) AND the row leaves the
    // list (e.g. a concurrent list refresh).
    mockDeleteHook({ isError: true, error: { status: 409 } });
    mockHook({
      isLoading: false,
      isPending: false,
      isSuccess: true,
      data: [MOCK_SOURCES[1]],
    });
    rerender(<SourcesPanel collections={PROJ_1} />);

    // The dialog stays open and STILL names the original source — never an
    // empty string.
    expect(screen.getByRole("dialog")).toBeInTheDocument();
    expect(
      screen.getByText(`¿Eliminar "${MOCK_SOURCES[0].name}"?`)
    ).toBeInTheDocument();
  });

  // Cancelling the dialog closes it without calling the mutation.
  it("test_cancel_closes_dialog_without_calling_delete_mutation", async () => {
    const user = userEvent.setup();
    mockUseCan.mockReturnValue(true);
mockUseIsAdminSubject.mockReturnValue(true);
    mockHook({
      isLoading: false,
      isPending: false,
      isSuccess: true,
      data: MOCK_SOURCES,
    });
    render(<SourcesPanel collections={PROJ_1} />);

    const deleteButtons = screen.getAllByRole("button", { name: /eliminar|delete|borrar/i });
    await user.click(deleteButtons[0]);
    expect(screen.getByRole("dialog")).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: /cancelar/i }));

    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    expect(mockDeleteMutate).not.toHaveBeenCalled();
  });

  // A successful delete closes the dialog (onSuccess clears pendingDeleteId).
  it("test_delete_success_closes_dialog", async () => {
    const user = userEvent.setup();
    mockUseCan.mockReturnValue(true);
mockUseIsAdminSubject.mockReturnValue(true);
    mockDeleteMutate.mockImplementation(
      (_vars: unknown, options?: { onSuccess?: () => void }) => {
        options?.onSuccess?.();
      }
    );
    mockHook({
      isLoading: false,
      isPending: false,
      isSuccess: true,
      data: MOCK_SOURCES,
    });
    render(<SourcesPanel collections={PROJ_1} />);

    const deleteButtons = screen.getAllByRole("button", { name: /eliminar|delete|borrar/i });
    await user.click(deleteButtons[0]);
    expect(screen.getByRole("dialog")).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: /^eliminar$/i }));

    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
  });
});

// ---------------------------------------------------------------------------
// selector-multiple-de-colecciones — several selected collections
// (sources-management §union-de-fuentes-por-coleccion-con-fallo-parcial-visible,
// §borrado-con-la-coleccion-de-la-fila)
// ---------------------------------------------------------------------------

describe("SourcesPanel — several collections", () => {
  const TIENDA = { id: "c1", name: "Tienda Nube" };
  const OTRO = { id: "c2", name: "Otro Proyecto" };
  const LEGALES = { id: "c3", name: "Legales" };

  beforeEach(() => {
    vi.clearAllMocks();
    mockDeleteHook();
    mockUseCan.mockReturnValue(false);
    mockUseIsAdminSubject.mockReturnValue(false);
  });

  // fuentes-carga-acotada: the partial load is NOT announced (user decision,
  // 2026-10-08) — the rows that arrived and nothing else about the pending ones.
  it("test_sources_panel_shows_arrived_rows_without_any_loading_notice", () => {
    mockResults({
      c1: { status: "success", data: [MOCK_SOURCES[0]] },
      c2: { status: "pending" },
    });
    render(<SourcesPanel collections={[TIENDA, OTRO]} />);

    // What arrived is shown — not held back behind the slowest collection...
    expect(screen.getByText("Meeting Notes Q1")).toBeInTheDocument();
    // ...and nothing names or announces the pending one.
    expect(screen.queryByRole("status")).not.toBeInTheDocument();
    expect(screen.queryByTestId("sources-partial-loading")).not.toBeInTheDocument();
    expect(screen.queryByText(/cargando/i)).not.toBeInTheDocument();
    expect(screen.queryByText(/Otro Proyecto/)).not.toBeInTheDocument();
  });

  it("test_sources_panel_never_shows_the_empty_state_while_a_collection_is_pending", () => {
    mockResults({
      c1: { status: "success", data: [] },
      c2: { status: "pending" },
    });
    render(<SourcesPanel collections={[TIENDA, OTRO]} />);

    // "No hay fuentes" is only true once nothing is left to wait for.
    expect(screen.queryByTestId("sources-empty")).not.toBeInTheDocument();
    expect(screen.queryByText(/no hay fuentes/i)).not.toBeInTheDocument();
    expect(screen.queryByText(/cargando/i)).not.toBeInTheDocument();
  });

  it("test_sources_panel_names_the_failed_collection_while_another_is_still_pending", () => {
    mockResults({
      c1: { status: "success", data: [MOCK_SOURCES[0]] },
      c2: { status: "error" },
      c3: { status: "pending" },
    });
    render(<SourcesPanel collections={[TIENDA, OTRO, LEGALES]} />);

    expect(screen.getByText("Meeting Notes Q1")).toBeInTheDocument();
    const alert = screen.getByRole("alert");
    expect(alert).toHaveTextContent("Otro Proyecto");
    expect(alert).not.toHaveTextContent("Legales");
    expect(within(alert).getByRole("button", { name: "Reintentar" })).toBeInTheDocument();
    // The pending collection is not named anywhere.
    expect(screen.queryByText(/cargando/i)).not.toBeInTheDocument();
    expect(screen.queryByText(/Legales/)).not.toBeInTheDocument();
  });

  it("test_sources_panel_renders_nothing_while_no_collection_has_answered", () => {
    mockResults({ c1: { status: "pending" }, c2: { status: "pending" } });
    const { container } = render(<SourcesPanel collections={[TIENDA, OTRO]} />);

    expect(container).toBeEmptyDOMElement();
    expect(screen.queryByText(/no hay fuentes/i)).not.toBeInTheDocument();
  });

  it("test_sources_panel_names_the_failed_collection_and_retries_it", async () => {
    const user = userEvent.setup();
    const refetches = mockResults({
      c1: { status: "success", data: [MOCK_SOURCES[0]] },
      c2: { status: "error" },
      c3: { status: "success", data: [MOCK_SOURCES[1]] },
    });
    render(<SourcesPanel collections={[TIENDA, OTRO, LEGALES]} />);

    // What arrived is on screen...
    expect(screen.getByText("Meeting Notes Q1")).toBeInTheDocument();
    expect(screen.getByText("Drive Folder")).toBeInTheDocument();
    // ...and the failed collection is NAMED, never dropped in silence.
    const alert = screen.getByRole("alert");
    expect(alert).toHaveTextContent("Otro Proyecto");
    expect(alert).not.toHaveTextContent("Tienda Nube");
    expect(alert).not.toHaveTextContent("Legales");

    await user.click(within(alert).getByRole("button", { name: "Reintentar" }));
    expect(refetches.c2).toHaveBeenCalledOnce();
    expect(refetches.c1).not.toHaveBeenCalled();
    expect(refetches.c3).not.toHaveBeenCalled();
  });

  it("test_sources_panel_all_failed_names_every_collection", async () => {
    const user = userEvent.setup();
    const refetches = mockResults({ c1: { status: "error" }, c2: { status: "error" } });
    render(<SourcesPanel collections={[TIENDA, OTRO]} />);

    const error = screen.getByTestId("sources-error");
    expect(error).toHaveTextContent(/error al cargar las fuentes/i);
    expect(error).toHaveTextContent("Tienda Nube");
    expect(error).toHaveTextContent("Otro Proyecto");

    await user.click(within(error).getByRole("button", { name: "Reintentar" }));
    expect(refetches.c1).toHaveBeenCalledOnce();
    expect(refetches.c2).toHaveBeenCalledOnce();
  });

  it("test_sources_panel_empty_message_for_several_collections", () => {
    mockResults({ c1: { status: "success", data: [] }, c2: { status: "success", data: [] } });
    render(<SourcesPanel collections={[TIENDA, OTRO]} />);

    expect(screen.getByTestId("sources-empty")).toHaveTextContent(
      "No hay fuentes ingresadas aún en las colecciones elegidas."
    );
  });

  it("test_sources_panel_deletes_with_the_rows_own_collection", async () => {
    const user = userEvent.setup();
    mockUseIsAdminSubject.mockReturnValue(true);
    mockResults({
      c1: { status: "success", data: [MOCK_SOURCES[0]] },
      c2: { status: "success", data: [MOCK_SOURCES[1]] },
    });
    render(<SourcesPanel collections={[TIENDA, OTRO]} />);

    // The row of the SECOND collection ("Drive Folder", c2).
    const rowButtons = screen.getAllByRole("button", { name: /eliminar/i });
    await user.click(rowButtons[1]);
    expect(screen.getByRole("dialog")).toHaveTextContent("Drive Folder");
    await user.click(screen.getByRole("button", { name: /^eliminar$/i }));

    expect(mockDeleteMutate).toHaveBeenCalledOnce();
    const [variables] = mockDeleteMutate.mock.calls[0] as [
      { collection_id: string; source_id: string },
    ];
    expect(variables).toEqual({ collection_id: "c2", source_id: "src-2" });
  });
});

// ---------------------------------------------------------------------------
// reintentar-fuentes-fallidas (task 2.4): the panel owns the retry flow.
// Spec: sources-management §reintento-desde-el-panel-refresca-por-invalidacion.
// The list is rendered through `renderList` -> the REAL `SourcesTableSection`,
// the same wiring `/sources` uses, so the props travel the whole chain.
// ---------------------------------------------------------------------------

describe("SourcesPanel — retry a failed source (reintentar-fuentes-fallidas)", () => {
  const TIENDA = { id: "c1", name: "Tienda Nube" };
  const OTRO = { id: "c2", name: "Otro Proyecto" };

  function failedRow(id: string, name: string, failure_code = "orphaned"): SourceSummary {
    return { id, name, type: "manual", status: "failed", chunk_count: 0, failure_code };
  }

  const DOC_A = failedRow("src-a", "Manual de ventas");
  const DOC_B = failedRow("src-b", "Contrato Marco", "embedding_throttled");

  function renderTable({
    sources,
    onRequestDelete,
    onRequestRetry,
    retryingSourceIds,
  }: {
    sources: CollectionSourceSummary[];
    onRequestDelete?: (sourceId: string) => void;
    onRequestRetry?: (sourceId: string) => void;
    retryingSourceIds?: ReadonlySet<string>;
  }) {
    return (
      <SourcesTableSection
        sources={sources}
        view={DEFAULT_SOURCES_VIEW}
        onViewChange={() => undefined}
        page={1}
        pageSize={10}
        onPageChange={() => undefined}
        onPageSizeChange={() => undefined}
        onRequestDelete={onRequestDelete}
        onRequestRetry={onRequestRetry}
        retryingSourceIds={retryingSourceIds}
      />
    );
  }

  function retryCalls(): string[] {
    return apiClient.mock.calls
      .filter(([, init]) => init?.method === "POST")
      .map(([path]) => path);
  }

  function httpError(status?: number): Error {
    return status === undefined
      ? new Error("network down")
      : Object.assign(new Error(`HTTP ${status}`), { status });
  }

  beforeEach(() => {
    vi.clearAllMocks();
    mockDeleteHook();
    mockUseCan.mockReturnValue(false);
    mockUseIsAdminSubject.mockReturnValue(true);
  });

  it("test_retry_pending_state_is_per_row_and_derived_from_mutation_state", async () => {
    const user = userEvent.setup();
    mockResults({ c1: { status: "success", data: [DOC_A, DOC_B] } });
    // The retry never resolves: the row stays pending for the whole test.
    apiClient.mockImplementation(() => new Promise(() => undefined));
    render(<SourcesPanel collections={[TIENDA]} renderList={renderTable} />);

    const buttonA = screen.getByRole("button", { name: "Reintentar Manual de ventas" });
    const buttonB = screen.getByRole("button", { name: "Reintentar Contrato Marco" });
    await user.click(buttonA);

    await waitFor(() => expect(buttonA).toBeDisabled());
    expect(within(buttonA).getByTestId("retry-spinner")).toBeInTheDocument();
    expect(buttonB).toBeEnabled();
    expect(within(buttonB).queryByTestId("retry-spinner")).toBeNull();
    expect(retryCalls()).toEqual(["/collections/c1/sources/src-a/retry"]);

    // A second row retried while the first is still in flight: each shows its
    // OWN pending state — the observer's `isPending` alone would only know about
    // the latest one.
    await user.click(buttonB);
    await waitFor(() => expect(buttonB).toBeDisabled());
    expect(buttonA).toBeDisabled();
    expect(retryCalls()).toEqual([
      "/collections/c1/sources/src-a/retry",
      "/collections/c1/sources/src-b/retry",
    ]);
  });

  it("test_retry_error_shows_a_panel_alert_with_distinct_409_503_and_generic_copy", async () => {
    const copies: string[] = [];
    for (const status of [409, 503, undefined]) {
      const user = userEvent.setup();
      mockResults({ c1: { status: "success", data: [DOC_A] } });
      apiClient.mockReset();
      apiClient.mockRejectedValueOnce(httpError(status));
      const { unmount } = render(
        <SourcesPanel collections={[TIENDA]} renderList={renderTable} />
      );
      // No alert before anything failed.
      expect(screen.queryByRole("alert")).toBeNull();

      await user.click(screen.getByRole("button", { name: "Reintentar Manual de ventas" }));

      const alert = await screen.findByRole("alert");
      expect(alert).toHaveAttribute("data-testid", "sources-retry-error");
      // Names the document...
      expect(alert).toHaveTextContent("Manual de ventas");
      // ...offers no "Reintentar" button of its own...
      expect(within(alert).queryByRole("button", { name: /reintentar/i })).toBeNull();
      // ...and never leaks the raw error.
      expect(alert).not.toHaveTextContent(/HTTP \d{3}|network down/);
      copies.push(alert.textContent ?? "");
      unmount();
    }

    const [conflict, unavailable, generic] = copies;
    expect(conflict).toMatch(/cambió de estado|no admite reintento/i);
    expect(unavailable).toMatch(/cola/i);
    expect(unavailable).toMatch(/en un rato/i);
    expect(generic).toMatch(/inesperado/i);
    expect(new Set(copies).size).toBe(3);
  });

  it("test_retry_error_alert_names_the_last_requested_retry", async () => {
    const user = userEvent.setup();
    mockResults({ c1: { status: "success", data: [DOC_A, DOC_B] } });
    apiClient
      .mockRejectedValueOnce(httpError(409))
      .mockRejectedValueOnce(httpError(503));
    render(<SourcesPanel collections={[TIENDA]} renderList={renderTable} />);

    await user.click(screen.getByRole("button", { name: "Reintentar Manual de ventas" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Manual de ventas");

    await user.click(screen.getByRole("button", { name: "Reintentar Contrato Marco" }));
    await waitFor(() => expect(screen.getByRole("alert")).toHaveTextContent("Contrato Marco"));
    expect(screen.getByRole("alert")).not.toHaveTextContent("Manual de ventas");
    expect(screen.getAllByRole("alert")).toHaveLength(1);
  });

  it("test_row_retry_button_name_does_not_collide_with_the_collection_reload_retry", () => {
    mockResults({
      c1: { status: "success", data: [DOC_A] },
      c2: { status: "error" },
    });
    render(<SourcesPanel collections={[TIENDA, OTRO]} renderList={renderTable} />);

    // Exactly one button is named exactly "Reintentar": the collection reload.
    const reload = screen.getAllByRole("button", { name: "Reintentar" });
    expect(reload).toHaveLength(1);
    expect(screen.getByTestId("sources-partial-error")).toContainElement(reload[0]);
    // The row's button is found by its own, document-qualified name.
    const rowButton = screen.getByRole("button", { name: "Reintentar Manual de ventas" });
    expect(screen.getByTestId("sources-partial-error")).not.toContainElement(rowButton);
  });

  it("test_no_row_retry_button_for_a_subject_that_is_not_the_admin", () => {
    mockUseIsAdminSubject.mockReturnValue(false);
    mockResults({ c1: { status: "success", data: [DOC_A] } });
    render(<SourcesPanel collections={[TIENDA]} renderList={renderTable} />);

    // Positive control: the row is there.
    expect(screen.getByText("Manual de ventas")).toBeInTheDocument();
    expect(screen.queryAllByRole("button", { name: /^Reintentar/ })).toHaveLength(0);
  });

  it("test_a_retried_row_shows_the_server_status_after_invalidation_without_polling", async () => {
    const user = userEvent.setup();
    // The REAL fan-out hook: the refetch after the invalidation is what must
    // bring the new status, so a doubled hook would prove nothing.
    const actual = await vi.importActual<typeof import("@/lib/api/useSources")>(
      "@/lib/api/useSources"
    );
    vi.mocked(useSourcesOfCollections).mockImplementation(actual.useSourcesOfCollections);

    let retried = false;
    apiClient.mockImplementation(async (path: string, init?: RequestInit) => {
      if (init?.method === "POST") {
        retried = true;
        return { source_id: "src-a", job_id: "job-1", status: "queued" };
      }
      if (path === "/collections/c1/sources") {
        return { sources: [retried ? { ...DOC_A, status: "queued", failure_code: null } : DOC_A] };
      }
      throw new Error(`unexpected path ${path}`);
    });
    render(<SourcesPanel collections={[TIENDA]} renderList={renderTable} />);

    await user.click(await screen.findByRole("button", { name: "Reintentar Manual de ventas" }));

    // The server's status, rendered after the invalidation refetch.
    const row = await screen.findByTestId("source-table-row");
    await waitFor(() =>
      expect(within(screen.getByTestId("source-table-row")).getByTestId("estado-cell")).toHaveTextContent("En cola")
    );
    expect(row).toBeInTheDocument();
    // The row is no longer failed, so it offers no retry anymore.
    expect(screen.queryAllByRole("button", { name: /^Reintentar/ })).toHaveLength(0);
    // No polling: nothing ever asked for a job.
    const paths = apiClient.mock.calls.map(([path]) => path);
    expect(paths.some((path) => path.includes("/jobs/"))).toBe(false);
    expect(paths.filter((path) => path === "/collections/c1/sources")).toHaveLength(2);
  });
});
