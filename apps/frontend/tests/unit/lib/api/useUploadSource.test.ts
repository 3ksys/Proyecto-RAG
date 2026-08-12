/**
 * useUploadSource.test.ts — Strict TDD (RED first, then GREEN).
 *
 * Tests: POST /projects/{project_id}/sources/upload via apiClient with a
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

vi.mock("@/lib/api/client", () => ({
  apiClient: vi.fn(),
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
}));

// ---------------------------------------------------------------------------
// Helpers
// ---------------------------------------------------------------------------

function makeWrapper() {
  const queryClient = new QueryClient({
    defaultOptions: { mutations: { retry: false } },
  });
  return function Wrapper({ children }: { children: ReactNode }) {
    return createElement(QueryClientProvider, { client: queryClient }, children);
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
      project_id: "proj-1",
      name: "My Doc",
      content_type: "application/pdf",
      file,
    });

    await waitFor(() => expect(result.current.isSuccess).toBe(true));

    expect(mockApiClient).toHaveBeenCalledOnce();
    const [path, options] = mockApiClient.mock.calls[0] as [string, RequestInit];
    expect(path).toBe("/projects/proj-1/sources/upload");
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
      project_id: "proj-1",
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
        project_id: "proj-1",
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
      project_id: "proj-1",
      name: "My Doc",
      content_type: "application/x-weird",
      file: makeFile(),
    });

    await waitFor(() => expect(result.current.isError).toBe(true));
    expect((result.current.error as InstanceType<typeof ApiError>).status).toBe(415);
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
});
