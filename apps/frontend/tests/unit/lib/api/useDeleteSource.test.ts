/**
 * useDeleteSource.test.ts — Strict TDD (RED first, then GREEN).
 *
 * Tests: DELETE /collections/{collection_id}/sources/{source_id} via apiClient;
 * invalidates ["sources", collection_id] on success ONLY, never on error; the
 * thrown error surfaces the real HTTP status (409 lock-timeout vs. a real
 * purge failure are NOT flattened to the same generic message — design.md
 * D13/CF-2).
 *
 * Spec requirement: delete-affordance-gated-by-delete-tier (sources-management),
 * delete-source-action-delete-tier (api-endpoints)
 */

import { describe, it, expect, vi, beforeEach } from "vitest";
import { renderHook, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { createElement } from "react";
import type { ReactNode } from "react";

// ---------------------------------------------------------------------------
// Mock lib/api/client.ts — MUST NOT let real fetch run
// ---------------------------------------------------------------------------

vi.mock("@/lib/api/client", () => {
  class ApiTimeoutError extends Error {
    readonly timeout = true as const;
    timeoutMs: number;
    constructor(timeoutMs: number) {
      super(`Request timed out after ${timeoutMs}ms`);
      this.name = "ApiTimeoutError";
      this.timeoutMs = timeoutMs;
    }
  }
  return {
    apiClient: vi.fn(),
    DELETE_TIMEOUT_MS: 30_000,
    ApiError: class ApiError extends Error {
      status: number;
      detail: string;
      type: string;
      title?: string;
      constructor(status: number, detail: string, type = "about:blank", title?: string) {
        super(`HTTP ${status}: ${detail}`);
        this.name = "ApiError";
        this.status = status;
        this.detail = detail;
        this.type = type;
        this.title = title;
      }
    },
    ApiTimeoutError,
    isTimeoutError: (e: unknown): e is InstanceType<typeof ApiTimeoutError> =>
      e instanceof ApiTimeoutError,
  };
});

// ---------------------------------------------------------------------------
// Helpers
// ---------------------------------------------------------------------------

function makeWrapper(queryClient: QueryClient) {
  return function Wrapper({ children }: { children: ReactNode }) {
    return createElement(QueryClientProvider, { client: queryClient }, children);
  };
}

// ---------------------------------------------------------------------------
// Tests
// ---------------------------------------------------------------------------

describe("useDeleteSource — HTTP contract", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("test_use_delete_source_calls_delete_on_correct_path", async () => {
    const { apiClient } = await import("@/lib/api/client");
    const mockApiClient = vi.mocked(apiClient);
    mockApiClient.mockResolvedValueOnce(undefined);

    const queryClient = new QueryClient({
      defaultOptions: { mutations: { retry: false } },
    });

    const { useDeleteSource } = await import("@/lib/api/useDeleteSource");
    const { result } = renderHook(() => useDeleteSource(), {
      wrapper: makeWrapper(queryClient),
    });

    result.current.mutate({ collection_id: "proj-1", source_id: "src-1" });

    await waitFor(() => expect(result.current.isSuccess).toBe(true));

    expect(mockApiClient).toHaveBeenCalledWith(
      "/collections/proj-1/sources/src-1",
      expect.objectContaining({ method: "DELETE" }),
      expect.any(Number)
    );
  });

  it("test_use_delete_source_invalidates_sources_query_on_success", async () => {
    const { apiClient } = await import("@/lib/api/client");
    vi.mocked(apiClient).mockResolvedValueOnce(undefined);

    const queryClient = new QueryClient({
      defaultOptions: { mutations: { retry: false } },
    });
    const invalidateSpy = vi.spyOn(queryClient, "invalidateQueries");

    const { useDeleteSource } = await import("@/lib/api/useDeleteSource");
    const { result } = renderHook(() => useDeleteSource(), {
      wrapper: makeWrapper(queryClient),
    });

    result.current.mutate({ collection_id: "proj-1", source_id: "src-1" });

    await waitFor(() => expect(result.current.isSuccess).toBe(true));

    expect(invalidateSpy).toHaveBeenCalledWith(
      expect.objectContaining({ queryKey: ["sources", "proj-1"] })
    );
  });

  // Scenario: on error, the sources list is NOT invalidated (design.md D13 —
  // keep the row visible, retry is bound to the same id).
  it("test_use_delete_source_does_not_invalidate_on_error", async () => {
    const { apiClient, ApiError } = await import("@/lib/api/client");
    const error500 = new ApiError(500, "Purge failed");
    vi.mocked(apiClient).mockRejectedValueOnce(error500);

    const queryClient = new QueryClient({
      defaultOptions: { mutations: { retry: false } },
    });
    const invalidateSpy = vi.spyOn(queryClient, "invalidateQueries");

    const { useDeleteSource } = await import("@/lib/api/useDeleteSource");
    const { result } = renderHook(() => useDeleteSource(), {
      wrapper: makeWrapper(queryClient),
    });

    result.current.mutate(
      { collection_id: "proj-1", source_id: "src-1" },
      { onError: () => {} }
    );

    await waitFor(() => expect(result.current.isError).toBe(true));

    expect(invalidateSpy).not.toHaveBeenCalled();
  });

  // Scenario: a 409 (concurrent ingest holds the row lock) is distinguishable
  // from a 500 (real purge failure) via the thrown error's status — the hook
  // MUST NOT flatten both into one generic message (design.md CF-2/D13).
  it("test_use_delete_source_surfaces_409_lock_timeout_status_distinct_from_500", async () => {
    const { apiClient, ApiError } = await import("@/lib/api/client");
    const mockApiClient = vi.mocked(apiClient);

    const queryClient = new QueryClient({
      defaultOptions: { mutations: { retry: false } },
    });

    const { useDeleteSource } = await import("@/lib/api/useDeleteSource");

    // First: 409 lock-timeout
    mockApiClient.mockRejectedValueOnce(
      new ApiError(409, "Timed out waiting for a concurrent ingest job's row lock")
    );
    const { result: r409 } = renderHook(() => useDeleteSource(), {
      wrapper: makeWrapper(queryClient),
    });
    r409.current.mutate(
      { collection_id: "proj-1", source_id: "src-1" },
      { onError: () => {} }
    );
    await waitFor(() => expect(r409.current.isError).toBe(true));
    expect((r409.current.error as InstanceType<typeof ApiError>).status).toBe(409);

    // Second: 500 real purge failure
    mockApiClient.mockRejectedValueOnce(new ApiError(500, "Purge failed"));
    const { result: r500 } = renderHook(() => useDeleteSource(), {
      wrapper: makeWrapper(queryClient),
    });
    r500.current.mutate(
      { collection_id: "proj-1", source_id: "src-2" },
      { onError: () => {} }
    );
    await waitFor(() => expect(r500.current.isError).toBe(true));
    expect((r500.current.error as InstanceType<typeof ApiError>).status).toBe(500);
  });

  // Scenario: does not import lib/auth directly (architectural boundary)
  it("test_use_delete_source_does_not_import_lib_auth", async () => {
    const { readFileSync } = await import("fs");
    const { resolve } = await import("path");
    const hookPath = resolve(process.cwd(), "lib/api/useDeleteSource.ts");
    const source = readFileSync(hookPath, "utf-8");
    expect(source).not.toMatch(/from\s+['"].*lib\/auth/);
    expect(source).not.toMatch(/sessionStorage/);
  });

  // Task 2.3 — the DELETE call must be bound by DELETE_TIMEOUT_MS, not the
  // generic default (a 25 MiB upload and GET /collections cannot share a bound —
  // design.md D1 — and neither can a fanned-out DELETE).
  it("test_use_delete_source_passes_delete_timeout_ms_to_api_client", async () => {
    const { apiClient, DELETE_TIMEOUT_MS } = await import("@/lib/api/client");
    vi.mocked(apiClient).mockResolvedValueOnce(undefined);

    const queryClient = new QueryClient({
      defaultOptions: { mutations: { retry: false } },
    });

    const { useDeleteSource } = await import("@/lib/api/useDeleteSource");
    const { result } = renderHook(() => useDeleteSource(), {
      wrapper: makeWrapper(queryClient),
    });

    result.current.mutate({ collection_id: "proj-1", source_id: "src-1" });

    await waitFor(() => expect(result.current.isSuccess).toBe(true));

    expect(apiClient).toHaveBeenCalledWith(
      "/collections/proj-1/sources/src-1",
      expect.objectContaining({ method: "DELETE" }),
      DELETE_TIMEOUT_MS
    );
  });

  // Task 2.3 / D5 — on a timeout the outcome is genuinely UNKNOWN (the
  // transaction may have already committed server-side), so a targeted
  // refetch is the honest remedy. This is NOT a retry: no second DELETE is
  // ever issued (U2 — asserted by the next test).
  it("test_use_delete_source_invalidates_sources_query_on_ApiTimeoutError", async () => {
    const { apiClient, ApiTimeoutError } = await import("@/lib/api/client");
    vi.mocked(apiClient).mockRejectedValueOnce(new ApiTimeoutError(30_000));

    const queryClient = new QueryClient({
      defaultOptions: { mutations: { retry: false } },
    });
    const invalidateSpy = vi.spyOn(queryClient, "invalidateQueries");

    const { useDeleteSource } = await import("@/lib/api/useDeleteSource");
    const { result } = renderHook(() => useDeleteSource(), {
      wrapper: makeWrapper(queryClient),
    });

    result.current.mutate(
      { collection_id: "proj-1", source_id: "src-1" },
      { onError: () => {} }
    );

    await waitFor(() => expect(result.current.isError).toBe(true));

    expect(invalidateSpy).toHaveBeenCalledWith(
      expect.objectContaining({ queryKey: ["sources", "proj-1"] })
    );
  });

  // U2 — an aborted/timed-out DELETE is NEVER auto-retried. The endpoint is
  // idempotent server-side, but auto-retrying an irreversible action whose
  // outcome the user cannot observe is the wrong default; the person decides.
  it("test_use_delete_source_issues_exactly_one_delete_after_a_timeout", async () => {
    const { apiClient, ApiTimeoutError } = await import("@/lib/api/client");
    const mockApiClient = vi.mocked(apiClient);
    mockApiClient.mockRejectedValueOnce(new ApiTimeoutError(30_000));

    const queryClient = new QueryClient({
      defaultOptions: { mutations: { retry: false } },
    });

    const { useDeleteSource } = await import("@/lib/api/useDeleteSource");
    const { result } = renderHook(() => useDeleteSource(), {
      wrapper: makeWrapper(queryClient),
    });

    result.current.mutate(
      { collection_id: "proj-1", source_id: "src-1" },
      { onError: () => {} }
    );

    await waitFor(() => expect(result.current.isError).toBe(true));

    expect(mockApiClient).toHaveBeenCalledTimes(1);
  });
});
