/**
 * useUploadSource.test.ts — Strict TDD (RED first, then GREEN).
 *
 * Tests: POST /collections/{collection_id}/sources/upload via apiClient with a
 * FormData body {name, content_type, file}; no manually-set Content-Type
 * header (client.ts's isFormData branch owns that — Phase 13); propagates
 * ApiError (incl. status) on 413/415/422/403/401.
 *
 * Spec requirement: use-upload-source-mutation-multipart (sources-management)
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
    UPLOAD_TIMEOUT_MS: 180_000,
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

function makeWrapper(queryClient?: QueryClient) {
  const client =
    queryClient ?? new QueryClient({ defaultOptions: { mutations: { retry: false } } });
  return function Wrapper({ children }: { children: ReactNode }) {
    return createElement(QueryClientProvider, { client }, children);
  };
}

function makeFile(): File {
  return new File(["hello world"], "doc.pdf", { type: "application/pdf" });
}

// ---------------------------------------------------------------------------
// Tests
// ---------------------------------------------------------------------------

describe("useUploadSource — HTTP contract", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("test_use_upload_source_posts_formdata_with_name_content_type_and_file", async () => {
    const { apiClient } = await import("@/lib/api/client");
    const mockApiClient = vi.mocked(apiClient);
    mockApiClient.mockResolvedValueOnce({
      source_id: "s-1",
      job_id: "j-1",
      status: "queued",
    });

    const { useUploadSource } = await import("@/lib/api/useUploadSource");
    const { result } = renderHook(() => useUploadSource(), {
      wrapper: makeWrapper(),
    });

    const file = makeFile();
    result.current.mutate({
      collection_id: "proj-1",
      name: "My Doc",
      content_type: "application/pdf",
      file,
    });

    await waitFor(() => expect(result.current.isSuccess).toBe(true));

    expect(mockApiClient).toHaveBeenCalledOnce();
    const [path, options] = mockApiClient.mock.calls[0] as [string, RequestInit];
    expect(path).toBe("/collections/proj-1/sources/upload");
    expect(options.method).toBe("POST");
    expect(options.body).toBeInstanceOf(FormData);

    const body = options.body as FormData;
    expect(body.get("name")).toBe("My Doc");
    expect(body.get("content_type")).toBe("application/pdf");
    expect(body.get("file")).toBe(file);

    expect(result.current.data).toEqual({
      source_id: "s-1",
      job_id: "j-1",
      status: "queued",
    });
  });

  // Scenario: the hook itself never manually sets a Content-Type header —
  // client.ts's FormData branch (Phase 13) is the sole enforcer of the
  // browser-generated multipart boundary.
  it("test_use_upload_source_does_not_manually_set_content_type_header", async () => {
    const { apiClient } = await import("@/lib/api/client");
    const mockApiClient = vi.mocked(apiClient);
    mockApiClient.mockResolvedValueOnce({
      source_id: "s-1",
      job_id: "j-1",
      status: "queued",
    });

    const { useUploadSource } = await import("@/lib/api/useUploadSource");
    const { result } = renderHook(() => useUploadSource(), {
      wrapper: makeWrapper(),
    });

    result.current.mutate({
      collection_id: "proj-1",
      name: "My Doc",
      content_type: "application/pdf",
      file: makeFile(),
    });

    await waitFor(() => expect(result.current.isSuccess).toBe(true));

    const [, options] = mockApiClient.mock.calls[0] as [string, RequestInit];
    const headers = (options.headers as Record<string, string>) ?? {};
    expect(headers["Content-Type"]).toBeUndefined();
  });

  // Scenario: propagates ApiError with status on 413 (oversize)
  it("test_use_upload_source_propagates_api_error_on_413", async () => {
    const { apiClient, ApiError } = await import("@/lib/api/client");
    const mockApiClient = vi.mocked(apiClient);
    const error413 = new ApiError(
      413,
      "File exceeds the configured size limit",
      "about:blank",
      "Payload Too Large"
    );
    mockApiClient.mockRejectedValueOnce(error413);

    const { useUploadSource } = await import("@/lib/api/useUploadSource");
    const onError = vi.fn();
    const { result } = renderHook(() => useUploadSource(), {
      wrapper: makeWrapper(),
    });

    result.current.mutate(
      {
        collection_id: "proj-1",
        name: "My Doc",
        content_type: "application/pdf",
        file: makeFile(),
      },
      { onError }
    );

    await waitFor(() => expect(result.current.isError).toBe(true));

    expect(onError).toHaveBeenCalledOnce();
    const receivedError = onError.mock.calls[0][0] as InstanceType<typeof ApiError>;
    expect(receivedError.status).toBe(413);
  });

  // Scenario: propagates ApiError with status on 415 (unsupported content_type)
  it("test_use_upload_source_propagates_api_error_on_415", async () => {
    const { apiClient, ApiError } = await import("@/lib/api/client");
    const mockApiClient = vi.mocked(apiClient);
    const error415 = new ApiError(415, "Unsupported content_type", "about:blank");
    mockApiClient.mockRejectedValueOnce(error415);

    const { useUploadSource } = await import("@/lib/api/useUploadSource");
    const { result } = renderHook(() => useUploadSource(), {
      wrapper: makeWrapper(),
    });

    result.current.mutate({
      collection_id: "proj-1",
      name: "My Doc",
      content_type: "application/x-weird",
      file: makeFile(),
    });

    await waitFor(() => expect(result.current.isError).toBe(true));
    expect((result.current.error as InstanceType<typeof ApiError>).status).toBe(415);
  });

  // Task 2.4 — a 25 MiB multipart upload must not share a bound with
  // GET /collections (design.md D1/D2): the upload tier reaches apiClient.
  it("test_use_upload_source_passes_upload_timeout_ms_to_api_client", async () => {
    const { apiClient, UPLOAD_TIMEOUT_MS } = await import("@/lib/api/client");
    const mockApiClient = vi.mocked(apiClient);
    mockApiClient.mockResolvedValueOnce({
      source_id: "s-1",
      job_id: "j-1",
      status: "queued",
    });

    const { useUploadSource } = await import("@/lib/api/useUploadSource");
    const { result } = renderHook(() => useUploadSource(), {
      wrapper: makeWrapper(),
    });

    result.current.mutate({
      collection_id: "proj-1",
      name: "My Doc",
      content_type: "application/pdf",
      file: makeFile(),
    });

    await waitFor(() => expect(result.current.isSuccess).toBe(true));

    const [, , timeoutMs] = mockApiClient.mock.calls[0] as [string, RequestInit, number];
    expect(timeoutMs).toBe(UPLOAD_TIMEOUT_MS);
  });

  // SEV-UPLOAD-TIMEOUT-COMMITTAL (review correction) / design.md D5 — on a
  // timeout the outcome is genuinely UNKNOWN (the file, source row and
  // ingestion job may already exist server-side), so a targeted refetch is
  // the honest remedy — the same pattern useDeleteSource already applies
  // (useDeleteSource.ts onError). This is NOT a retry: no second upload is
  // ever issued (asserted by the next test).
  it("test_use_upload_source_invalidates_sources_query_on_ApiTimeoutError", async () => {
    const { apiClient, ApiTimeoutError } = await import("@/lib/api/client");
    vi.mocked(apiClient).mockRejectedValueOnce(new ApiTimeoutError(180_000));

    const queryClient = new QueryClient({
      defaultOptions: { mutations: { retry: false } },
    });
    const invalidateSpy = vi.spyOn(queryClient, "invalidateQueries");

    const { useUploadSource } = await import("@/lib/api/useUploadSource");
    const { result } = renderHook(() => useUploadSource(), {
      wrapper: makeWrapper(queryClient),
    });

    result.current.mutate(
      {
        collection_id: "proj-1",
        name: "My Doc",
        content_type: "application/pdf",
        file: makeFile(),
      },
      { onError: () => {} }
    );

    await waitFor(() => expect(result.current.isError).toBe(true));

    expect(invalidateSpy).toHaveBeenCalledWith(
      expect.objectContaining({ queryKey: ["sources", "proj-1"] })
    );
  });

  // Scenario: a real ApiError (e.g. a confirmed 413/415/422 rejection) does
  // NOT invalidate — the outcome is CONFIRMED, not unknown, so there is
  // nothing to refetch (mirrors useDeleteSource's equivalent guard).
  it("test_use_upload_source_does_not_invalidate_on_a_confirmed_api_error", async () => {
    const { apiClient, ApiError } = await import("@/lib/api/client");
    vi.mocked(apiClient).mockRejectedValueOnce(new ApiError(422, "Invalid request"));

    const queryClient = new QueryClient({
      defaultOptions: { mutations: { retry: false } },
    });
    const invalidateSpy = vi.spyOn(queryClient, "invalidateQueries");

    const { useUploadSource } = await import("@/lib/api/useUploadSource");
    const { result } = renderHook(() => useUploadSource(), {
      wrapper: makeWrapper(queryClient),
    });

    result.current.mutate(
      {
        collection_id: "proj-1",
        name: "My Doc",
        content_type: "application/pdf",
        file: makeFile(),
      },
      { onError: () => {} }
    );

    await waitFor(() => expect(result.current.isError).toBe(true));

    expect(invalidateSpy).not.toHaveBeenCalled();
  });

  // Scenario: does not import lib/auth directly (architectural boundary)
  it("test_use_upload_source_does_not_import_lib_auth", async () => {
    const { readFileSync } = await import("fs");
    const { resolve } = await import("path");
    const hookPath = resolve(process.cwd(), "lib/api/useUploadSource.ts");
    const source = readFileSync(hookPath, "utf-8");
    expect(source).not.toMatch(/from\s+['"].*lib\/auth/);
    expect(source).not.toMatch(/sessionStorage/);
  });

  // ---------------------------------------------------------------------------
  // source-duplicate-detection (task 6.1, D2) — overwrite confirmation carries
  // the target's id as an optional 4th FormData part, read by the router with
  // `form.get(...)` (design.md D7/SEV-001, never `Form(...)`). Omitted
  // entirely for a normal create/suffix resubmit — the backend distinguishes
  // "no confirmation" from "confirmation with an empty value" by the part's
  // ABSENCE, so this hook must never append an empty string.
  // ---------------------------------------------------------------------------

  it("test_use_upload_source_appends_overwrite_source_id_when_present", async () => {
    const { apiClient } = await import("@/lib/api/client");
    const mockApiClient = vi.mocked(apiClient);
    mockApiClient.mockResolvedValueOnce({
      source_id: "src-1",
      job_id: "j-1",
      status: "queued",
    });

    const { useUploadSource } = await import("@/lib/api/useUploadSource");
    const { result } = renderHook(() => useUploadSource(), {
      wrapper: makeWrapper(),
    });

    result.current.mutate({
      collection_id: "proj-1",
      name: "My Doc",
      content_type: "application/pdf",
      file: makeFile(),
      overwrite_source_id: "src-1",
    });

    await waitFor(() => expect(result.current.isSuccess).toBe(true));

    const [, options] = mockApiClient.mock.calls[0] as [string, RequestInit];
    const body = options.body as FormData;
    expect(body.get("overwrite_source_id")).toBe("src-1");
  });

  it("test_use_upload_source_omits_overwrite_source_id_part_when_absent", async () => {
    const { apiClient } = await import("@/lib/api/client");
    const mockApiClient = vi.mocked(apiClient);
    mockApiClient.mockResolvedValueOnce({
      source_id: "src-2",
      job_id: "j-2",
      status: "queued",
    });

    const { useUploadSource } = await import("@/lib/api/useUploadSource");
    const { result } = renderHook(() => useUploadSource(), {
      wrapper: makeWrapper(),
    });

    result.current.mutate({
      collection_id: "proj-1",
      name: "My Doc",
      content_type: "application/pdf",
      file: makeFile(),
    });

    await waitFor(() => expect(result.current.isSuccess).toBe(true));

    const [, options] = mockApiClient.mock.calls[0] as [string, RequestInit];
    const body = options.body as FormData;
    expect(body.has("overwrite_source_id")).toBe(false);
  });

  // Success invalidation (prompt requirement — mirror useDeleteSource): an
  // overwrite reuses the existing source_id and reingests it, so the cached
  // list must reflect reality afterward (e.g. an updated chunk_count or
  // status). A normal create ALSO invalidates — there is no cheap way from
  // this hook alone to tell "was this an overwrite" apart from "was this a
  // create" after the fact other than the variables it was called with, and
  // both leave the cached list stale in exactly the same way.
  it("test_use_upload_source_invalidates_sources_query_on_success", async () => {
    const { apiClient } = await import("@/lib/api/client");
    vi.mocked(apiClient).mockResolvedValueOnce({
      source_id: "src-1",
      job_id: "j-1",
      status: "queued",
    });

    const queryClient = new QueryClient({
      defaultOptions: { mutations: { retry: false } },
    });
    const invalidateSpy = vi.spyOn(queryClient, "invalidateQueries");

    const { useUploadSource } = await import("@/lib/api/useUploadSource");
    const { result } = renderHook(() => useUploadSource(), {
      wrapper: makeWrapper(queryClient),
    });

    result.current.mutate({
      collection_id: "proj-1",
      name: "My Doc",
      content_type: "application/pdf",
      file: makeFile(),
      overwrite_source_id: "src-1",
    });

    await waitFor(() => expect(result.current.isSuccess).toBe(true));

    expect(invalidateSpy).toHaveBeenCalledWith(
      expect.objectContaining({ queryKey: ["sources", "proj-1"] })
    );
  });
});
