/**
 * useSupportedFormats.test.ts — Strict TDD (RED first, then GREEN).
 *
 * Tests: GET /collections/{collection_id}/sources/formats via apiClient;
 * mirrors useSources/useCollections pattern; exposes {formats, max_bytes}.
 *
 * Spec requirement: use-supported-formats-query (sources-management)
 */

import { describe, it, expect, vi, beforeEach } from "vitest";
import { renderHook, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { createElement } from "react";
import type { ReactNode } from "react";
import type { SupportedFormatsResponse } from "@/types/api";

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
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
  return function Wrapper({ children }: { children: ReactNode }) {
    return createElement(QueryClientProvider, { client: queryClient }, children);
  };
}

const MOCK_FORMATS: SupportedFormatsResponse = {
  formats: [
    {
      content_type: "application/pdf",
      label: "PDF Document",
      extensions: [".pdf"],
      max_bytes: 26_214_400,
    },
    {
      content_type:
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
      label: "Word Document (DOCX)",
      extensions: [".docx"],
      max_bytes: 26_214_400,
    },
    {
      content_type: "text/plain",
      label: "Plain Text",
      extensions: [".txt"],
      max_bytes: 26_214_400,
    },
  ],
  max_bytes: 26_214_400,
};

// ---------------------------------------------------------------------------
// Tests
// ---------------------------------------------------------------------------

describe("useSupportedFormats — HTTP contract", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  // Scenario: returns {formats, max_bytes} on success
  it("test_use_supported_formats_returns_formats_and_max_bytes_on_success", async () => {
    const { apiClient } = await import("@/lib/api/client");
    vi.mocked(apiClient).mockResolvedValueOnce(MOCK_FORMATS);

    const { useSupportedFormats } = await import("@/lib/api/useSupportedFormats");
    const { result } = renderHook(() => useSupportedFormats("proj-1"), {
      wrapper: makeWrapper(),
    });

    await waitFor(() => expect(result.current.isSuccess).toBe(true));

    expect(result.current.data).toEqual(MOCK_FORMATS);
    expect(apiClient).toHaveBeenCalledWith("/collections/proj-1/sources/formats");
  });

  // Scenario: never hardcodes a MIME list — options come only from the hook's
  // resolved data (spec: zero hardcoded MIME types in frontend source).
  it("test_use_supported_formats_options_come_only_from_response_data", async () => {
    const { apiClient } = await import("@/lib/api/client");
    vi.mocked(apiClient).mockResolvedValueOnce(MOCK_FORMATS);

    const { useSupportedFormats } = await import("@/lib/api/useSupportedFormats");
    const { result } = renderHook(() => useSupportedFormats("proj-1"), {
      wrapper: makeWrapper(),
    });

    await waitFor(() => expect(result.current.isSuccess).toBe(true));

    expect(result.current.data?.formats).toHaveLength(3);
    expect(result.current.data?.formats.map((f) => f.content_type)).toEqual(
      MOCK_FORMATS.formats.map((f) => f.content_type)
    );
  });

  // Scenario: disabled (enabled:false) when collectionId is null — no HTTP call
  it("test_use_supported_formats_disabled_when_no_project_id", async () => {
    const { apiClient } = await import("@/lib/api/client");

    const { useSupportedFormats } = await import("@/lib/api/useSupportedFormats");
    const { result } = renderHook(() => useSupportedFormats(null), {
      wrapper: makeWrapper(),
    });

    await new Promise((r) => setTimeout(r, 50));

    expect(result.current.isPending).toBe(true);
    expect(result.current.isFetching).toBe(false);
    expect(apiClient).not.toHaveBeenCalled();
  });

  // Scenario: propagates error when apiClient rejects
  it("test_use_supported_formats_propagates_error_on_failure", async () => {
    const { apiClient, ApiError } = await import("@/lib/api/client");
    const error401 = new ApiError(401, "Unauthorized");
    vi.mocked(apiClient).mockRejectedValueOnce(error401);

    const { useSupportedFormats } = await import("@/lib/api/useSupportedFormats");
    const { result } = renderHook(() => useSupportedFormats("proj-1"), {
      wrapper: makeWrapper(),
    });

    await waitFor(() => expect(result.current.isError).toBe(true));

    expect(result.current.error).toBeDefined();
  });

  // Scenario: does not import lib/auth directly (architectural boundary)
  it("test_use_supported_formats_does_not_import_lib_auth", async () => {
    const { readFileSync } = await import("fs");
    const { resolve } = await import("path");
    const hookPath = resolve(process.cwd(), "lib/api/useSupportedFormats.ts");
    const source = readFileSync(hookPath, "utf-8");
    expect(source).not.toMatch(/from\s+['"].*lib\/auth/);
    expect(source).not.toMatch(/sessionStorage/);
  });
});
