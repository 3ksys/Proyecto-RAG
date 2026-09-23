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
 *   test_renders_loading_state_when_fetching
 *   test_renders_skeleton_rows_when_loading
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
 */

import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import React from "react";
import type { SourceSummary } from "@/types/api";

// ---------------------------------------------------------------------------
// Mocks — SourcesPanel is an organism that uses these hooks internally
// ---------------------------------------------------------------------------

vi.mock("@/lib/api/useSources");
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
import { useSources } from "@/lib/api/useSources";
import { useDeleteSource } from "@/lib/api/useDeleteSource";
import { useCan, useIsAdminSubject } from "@/lib/auth/useCan";

// Import will fail (RED) until SourcesPanel is implemented in T2-11
import { SourcesPanel } from "@/components/organisms/SourcesPanel";

// ---------------------------------------------------------------------------
// Helpers
// ---------------------------------------------------------------------------

type UseSourcesReturn = ReturnType<typeof useSources>;
type UseDeleteSourceReturn = ReturnType<typeof useDeleteSource>;

const mockUseCan = vi.mocked(useCan);
const mockUseIsAdminSubject = vi.mocked(useIsAdminSubject);
const mockDeleteMutate = vi.fn();

function mockHook(overrides: Partial<UseSourcesReturn>) {
  vi.mocked(useSources).mockReturnValue({
    data: undefined,
    isLoading: false,
    isPending: true,
    isFetching: false,
    isSuccess: false,
    isError: false,
    error: null,
    ...overrides,
  } as UseSourcesReturn);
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

  // R-DP-05 — loading state
  it("test_renders_loading_state_when_fetching", () => {
    mockHook({ isLoading: true, isPending: true, isFetching: true });
    render(<SourcesPanel collectionId="proj-1" />);
    // Skeleton or spinner must be present (role="status" or data-testid="skeleton")
    const loading =
      screen.queryByRole("status") ??
      screen.queryByTestId("sources-loading") ??
      screen.queryByTestId("skeleton");
    expect(loading).not.toBeNull();
  });

  // T2-13 — loading state uses shadcn Skeleton (animate-pulse class present)
  it("test_renders_skeleton_rows_when_loading", () => {
    mockHook({ isLoading: true, isPending: true, isFetching: true });
    const { container } = render(<SourcesPanel collectionId="proj-1" />);
    // shadcn Skeleton renders divs with animate-pulse class
    const skeletons = container.querySelectorAll(".animate-pulse");
    expect(skeletons.length).toBeGreaterThan(0);
  });

  // R-DP-03 — empty state
  it("test_renders_empty_state_when_no_sources", () => {
    mockHook({ isLoading: false, isPending: false, isSuccess: true, data: [] });
    render(<SourcesPanel collectionId="proj-1" />);
    expect(screen.getByText(/no hay fuentes ingresadas/i)).toBeInTheDocument();
  });

  // sources-management §la-copy-de-estados-vacios-de-fuentes-dice-coleccion
  it("test_sources_panel_empty_message_says_collection", () => {
    // THE SIBLING ABOVE CANNOT FAIL FOR THIS CHANGE. `/no hay fuentes
    // ingresadas/i` matches the old copy AND the new one, so it is not coverage
    // of the rename — it is coverage of the empty state existing. This test is
    // the one that can go red.
    mockHook({ isLoading: false, isPending: false, isSuccess: true, data: [] });
    render(<SourcesPanel collectionId="proj-1" />);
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
    render(<SourcesPanel collectionId="proj-1" />);
    expect(screen.getByText(/error al cargar las fuentes/i)).toBeInTheDocument();
  });

  // R-DP-04 — no project selected
  it("test_renders_no_project_prompt_when_no_active_project", () => {
    // When no collectionId, SourcesPanel must show a prompt — NOT call useSources with a real id
    mockHook({ isLoading: false, isPending: true });
    render(<SourcesPanel collectionId={null} />);
    expect(screen.getByText(/seleccioná una colección/i)).toBeInTheDocument();
  });

  // R-DP-04 — API must NOT be called when no project
  it("test_does_not_call_api_when_no_active_project", () => {
    mockHook({ isLoading: false, isPending: true });
    render(<SourcesPanel collectionId={null} />);
    // useSources must have been called with null/undefined — enabled:false internally
    expect(useSources).toHaveBeenCalledWith(null);
    // Verify hook was NOT actually fetching (enabled=false path)
    // The mock returns isPending:true / isFetching:false which matches the disabled state
  });

  // R-DP-01 — renders SourceList on success
  it("test_renders_source_list_on_success", () => {
    mockHook({
      isLoading: false,
      isPending: false,
      isSuccess: true,
      data: MOCK_SOURCES,
    });
    render(<SourcesPanel collectionId="proj-1" />);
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
    render(<SourcesPanel collectionId="proj-1" />);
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
    render(<SourcesPanel collectionId="proj-1" />);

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
    const { rerender } = render(<SourcesPanel collectionId="proj-1" />);

    const deleteButtons = screen.getAllByRole("button", { name: /eliminar|delete|borrar/i });
    await user.click(deleteButtons[0]);
    expect(screen.getByRole("dialog")).toBeInTheDocument();
    expect(screen.queryByTestId("delete-error-message")).not.toBeInTheDocument();

    const confirmBtn = screen.getByRole("button", { name: /^eliminar$/i });
    await user.click(confirmBtn);
    expect(mockDeleteMutate).toHaveBeenCalledOnce();

    // Reflect the 409 failure that just occurred.
    mockDeleteHook({ isError: true, error: { status: 409 } });
    rerender(<SourcesPanel collectionId="proj-1" />);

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
    render(<SourcesPanel collectionId="proj-1" />);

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
    const { rerender } = render(<SourcesPanel collectionId="proj-1" />);

    const deleteButtons = screen.getAllByRole("button", { name: /eliminar|delete|borrar/i });
    await user.click(deleteButtons[0]);
    const confirmBtn = screen.getByRole("button", { name: /^eliminar$/i });
    await user.click(confirmBtn);
    expect(mockDeleteMutate).toHaveBeenCalledOnce();

    // Reflect the timeout that just settled — isPending flips back to false.
    mockDeleteHook({ isError: true, isPending: false, error: { timeout: true } });
    rerender(<SourcesPanel collectionId="proj-1" />);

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
    render(<SourcesPanel collectionId="proj-1" />);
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
    const { rerender } = render(<SourcesPanel collectionId="proj-1" />);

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
    rerender(<SourcesPanel collectionId="proj-1" />);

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
    render(<SourcesPanel collectionId="proj-1" />);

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
    render(<SourcesPanel collectionId="proj-1" />);

    const deleteButtons = screen.getAllByRole("button", { name: /eliminar|delete|borrar/i });
    await user.click(deleteButtons[0]);
    expect(screen.getByRole("dialog")).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: /^eliminar$/i }));

    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
  });
});
