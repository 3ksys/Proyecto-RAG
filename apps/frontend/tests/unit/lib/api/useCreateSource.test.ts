/**
 * useCreateSource.test.ts — Strict TDD (RED first, then GREEN).
 *
 * Tests: POST /collections/{collection_id}/sources via apiClient;
 * propagates ApiError on 422; does NOT import lib/auth directly.
 *
 * Spec requirement: use-create-source-mutation-http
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

// ---------------------------------------------------------------------------
// Scenario: useCreateSource llama a POST /collections/{collection_id}/sources
// _Verificación vitest:_ test_use_create_source_posts_to_correct_endpoint_with_body
// ---------------------------------------------------------------------------

describe("useCreateSource — HTTP contract", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("test_use_create_source_posts_to_correct_endpoint_with_body", async () => {
    const { apiClient } = await import("@/lib/api/client");
    const mockApiClient = vi.mocked(apiClient);
    mockApiClient.mockResolvedValueOnce({
      source_id: "s-1",
      job_id: "j-1",
      status: "queued",
    });

    const { useCreateSource } = await import("@/lib/api/useCreateSource");
    const { result } = renderHook(() => useCreateSource(), {
      wrapper: makeWrapper(),
    });

    result.current.mutate({
      collection_id: "proj-1",
      name: "Mi fuente",
      config: {
        type: "manual",
        filename: "doc.pdf",
        content_type: "application/pdf",
      },
    });

    await waitFor(() => expect(result.current.isSuccess).toBe(true));

    expect(mockApiClient).toHaveBeenCalledOnce();
    expect(mockApiClient).toHaveBeenCalledWith(
      "/collections/proj-1/sources",
      expect.objectContaining({
        method: "POST",
        body: JSON.stringify({
          name: "Mi fuente",
          config: {
            type: "manual",
            filename: "doc.pdf",
            content_type: "application/pdf",
          },
        }),
      })
    );

    expect(result.current.data).toEqual({
      source_id: "s-1",
      job_id: "j-1",
      status: "queued",
    });
  });

  // Scenario: useCreateSource propaga ApiError cuando el backend responde 422
  // _Verificación vitest:_ test_use_create_source_propagates_api_error_on_422
  it("test_use_create_source_propagates_api_error_on_422", async () => {
    const { apiClient, ApiError } = await import("@/lib/api/client");
    const mockApiClient = vi.mocked(apiClient);
    const error422 = new ApiError(422, "field required", "about:blank", "Unprocessable Entity");
    mockApiClient.mockRejectedValueOnce(error422);

    const { useCreateSource } = await import("@/lib/api/useCreateSource");
    const onError = vi.fn();
    const { result } = renderHook(() => useCreateSource(), {
      wrapper: makeWrapper(),
    });

    result.current.mutate(
      {
        collection_id: "proj-1",
        name: "Mi fuente",
        config: { type: "google_drive", folder_id: "abc" },
      },
      { onError }
    );

    await waitFor(() => expect(result.current.isError).toBe(true));

    expect(onError).toHaveBeenCalledOnce();
    const receivedError = onError.mock.calls[0][0] as InstanceType<typeof ApiError>;
    expect(receivedError.status).toBe(422);
    expect(receivedError.detail).toBe("field required");
  });

  // Scenario: useCreateSource no importa lib/auth directamente
  // _Verificación vitest:_ test_use_create_source_does_not_import_lib_auth
  it("test_use_create_source_does_not_import_lib_auth", async () => {
    // Static analysis: the hook file must not import lib/auth/ or sessionStorage
    const { readFileSync } = await import("fs");
    const { resolve } = await import("path");
    const hookPath = resolve(
      process.cwd(),
      "lib/api/useCreateSource.ts"
    );
    const source = readFileSync(hookPath, "utf-8");
    expect(source).not.toMatch(/from\s+['"].*lib\/auth/);
    expect(source).not.toMatch(/sessionStorage/);
  });
});
