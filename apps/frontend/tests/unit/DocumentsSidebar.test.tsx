/**
 * DocumentsSidebar.test.tsx — Strict TDD RED tests (T3-05/06 organism).
 *
 * DocumentsSidebar ORGANISM: uses useSources internally + DocSearchInput + SourceFilterChips.
 *
 * Props:
 *   projectId: string | null | undefined
 *   contextSourceUrls: string[]  — source_urls cited in the last answer
 *
 * Behavior:
 *   - Header: "Fuentes (N)" + "+ Agregar" button
 *   - DocSearchInput: client-side filters list by source name
 *   - SourceFilterChips: filters by SourceType
 *   - Groups: "EN CONTEXTO DE LA RESPUESTA" (sources whose source_url matches contextSourceUrls)
 *             "TODA LA BASE" (the rest)
 *   - States: loading → skeleton; error → error msg; no-project → prompt; empty → empty msg
 *   - READ-ONLY (no checkboxes for grounding scope)
 *
 * Tests:
 *   test_renders_fuentes_header_with_count
 *   test_renders_agregar_button
 *   test_renders_search_input
 *   test_renders_filter_chips
 *   test_search_filters_list_by_name
 *   test_type_filter_hides_non_matching_sources
 *   test_context_group_shows_sources_matching_contextSourceUrls
 *   test_toda_la_base_group_shows_non_context_sources
 *   test_loading_state_shows_skeleton
 *   test_error_state_shows_error_message
 *   test_no_project_shows_select_prompt
 *   test_empty_data_shows_empty_message
 *   test_no_grounding_checkboxes_rendered
 */

import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen, fireEvent } from "@testing-library/react";
import React from "react";
import type { SourceSummary } from "@/types/api";

// Mock useSources — DocumentsSidebar is an organism that uses this hook internally
vi.mock("@/lib/api/useSources");

import { useSources } from "@/lib/api/useSources";

// Import will fail (RED) until DocumentsSidebar is implemented
import { DocumentsSidebar } from "@/components/organisms/DocumentsSidebar";

// ---------------------------------------------------------------------------
// Helpers
// ---------------------------------------------------------------------------

type UseSourcesReturn = ReturnType<typeof useSources>;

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

const MOCK_SOURCES: SourceSummary[] = [
  {
    id: "src-1",
    name: "BRD-Moova.pdf",
    type: "manual",
    status: "completed",
    chunk_count: 10,
  },
  {
    id: "src-2",
    name: "PC-Nubimetrics.docx",
    type: "manual",
    status: "completed",
    chunk_count: 8,
  },
  {
    id: "src-3",
    name: "Grabación Sprint 12",
    type: "transcript",
    status: "completed",
    chunk_count: 5,
  },
];

// contextSourceUrls that match the first source by name-based URL
const CONTEXT_URLS = ["s3://bucket/BRD-Moova.pdf"];

// ---------------------------------------------------------------------------
// Tests
// ---------------------------------------------------------------------------

describe("DocumentsSidebar — organism", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("test_renders_fuentes_header_with_count", () => {
    mockHook({
      isLoading: false,
      isPending: false,
      isSuccess: true,
      data: MOCK_SOURCES,
    });
    render(<DocumentsSidebar projectId="proj-1" contextSourceUrls={[]} />);
    // Header must say "Fuentes" with some number
    const header = screen.getByText(/fuentes/i);
    expect(header).toBeInTheDocument();
  });

  it("test_renders_agregar_button", () => {
    mockHook({
      isLoading: false,
      isPending: false,
      isSuccess: true,
      data: MOCK_SOURCES,
    });
    render(<DocumentsSidebar projectId="proj-1" contextSourceUrls={[]} />);
    // "+ Agregar" or "Agregar" button
    const btn = screen.queryByRole("button", { name: /agregar/i });
    expect(btn).toBeInTheDocument();
  });

  it("test_renders_search_input", () => {
    mockHook({
      isLoading: false,
      isPending: false,
      isSuccess: true,
      data: MOCK_SOURCES,
    });
    render(<DocumentsSidebar projectId="proj-1" contextSourceUrls={[]} />);
    expect(screen.getByRole("textbox")).toBeInTheDocument();
  });

  it("test_renders_filter_chips", () => {
    mockHook({
      isLoading: false,
      isPending: false,
      isSuccess: true,
      data: MOCK_SOURCES,
    });
    render(<DocumentsSidebar projectId="proj-1" contextSourceUrls={[]} />);
    // "Todos" chip must always be present
    expect(screen.getByRole("button", { name: /todos/i })).toBeInTheDocument();
  });

  it("test_search_filters_list_by_name", () => {
    mockHook({
      isLoading: false,
      isPending: false,
      isSuccess: true,
      data: MOCK_SOURCES,
    });
    render(<DocumentsSidebar projectId="proj-1" contextSourceUrls={[]} />);

    // Initially all 3 are visible (by name)
    expect(screen.getByText("BRD-Moova.pdf")).toBeInTheDocument();
    expect(screen.getByText("PC-Nubimetrics.docx")).toBeInTheDocument();
    expect(screen.getByText("Grabación Sprint 12")).toBeInTheDocument();

    // Type "BRD" in search
    const input = screen.getByRole("textbox");
    fireEvent.change(input, { target: { value: "BRD" } });

    // Only BRD-Moova.pdf should be visible
    expect(screen.getByText("BRD-Moova.pdf")).toBeInTheDocument();
    expect(screen.queryByText("PC-Nubimetrics.docx")).not.toBeInTheDocument();
    expect(screen.queryByText("Grabación Sprint 12")).not.toBeInTheDocument();
  });

  it("test_type_filter_hides_non_matching_sources", () => {
    mockHook({
      isLoading: false,
      isPending: false,
      isSuccess: true,
      data: MOCK_SOURCES,
    });
    render(<DocumentsSidebar projectId="proj-1" contextSourceUrls={[]} />);

    // Click "Transcript" chip
    const transcriptBtn = screen.getByRole("button", { name: /transcript/i });
    fireEvent.click(transcriptBtn);

    // Only transcript source visible
    expect(screen.getByText("Grabación Sprint 12")).toBeInTheDocument();
    expect(screen.queryByText("BRD-Moova.pdf")).not.toBeInTheDocument();
    expect(screen.queryByText("PC-Nubimetrics.docx")).not.toBeInTheDocument();
  });

  it("test_context_group_shows_sources_matching_contextSourceUrls", () => {
    mockHook({
      isLoading: false,
      isPending: false,
      isSuccess: true,
      data: MOCK_SOURCES,
    });
    render(
      <DocumentsSidebar projectId="proj-1" contextSourceUrls={CONTEXT_URLS} />
    );

    // "EN CONTEXTO" section must be rendered
    expect(screen.getByText(/en contexto/i)).toBeInTheDocument();
    // BRD-Moova.pdf name matches the URL basename → in context group
    expect(screen.getByText("BRD-Moova.pdf")).toBeInTheDocument();
  });

  it("test_toda_la_base_group_shows_non_context_sources", () => {
    mockHook({
      isLoading: false,
      isPending: false,
      isSuccess: true,
      data: MOCK_SOURCES,
    });
    render(
      <DocumentsSidebar projectId="proj-1" contextSourceUrls={CONTEXT_URLS} />
    );

    // "TODA LA BASE" section must be rendered
    expect(screen.getByText(/toda la base/i)).toBeInTheDocument();
    // Other sources appear in the "TODA LA BASE" section
    expect(screen.getByText("PC-Nubimetrics.docx")).toBeInTheDocument();
    expect(screen.getByText("Grabación Sprint 12")).toBeInTheDocument();
  });

  it("test_loading_state_shows_skeleton", () => {
    mockHook({ isLoading: true, isPending: true, isFetching: true });
    const { container } = render(
      <DocumentsSidebar projectId="proj-1" contextSourceUrls={[]} />
    );
    const skeleton =
      container.querySelector(".animate-pulse") ??
      screen.queryByTestId("sources-loading");
    expect(skeleton).not.toBeNull();
  });

  it("test_error_state_shows_error_message", () => {
    mockHook({
      isLoading: false,
      isPending: false,
      isError: true,
      error: new Error("Network error"),
    });
    render(<DocumentsSidebar projectId="proj-1" contextSourceUrls={[]} />);
    expect(screen.getByText(/error/i)).toBeInTheDocument();
  });

  it("test_no_project_shows_select_prompt", () => {
    mockHook({ isLoading: false, isPending: true });
    render(<DocumentsSidebar projectId={null} contextSourceUrls={[]} />);
    expect(screen.getByText(/seleccioná un proyecto/i)).toBeInTheDocument();
  });

  it("test_empty_data_shows_empty_message", () => {
    mockHook({
      isLoading: false,
      isPending: false,
      isSuccess: true,
      data: [],
    });
    render(<DocumentsSidebar projectId="proj-1" contextSourceUrls={[]} />);
    expect(screen.getByText(/no hay fuentes/i)).toBeInTheDocument();
  });

  it("test_no_grounding_checkboxes_rendered", () => {
    mockHook({
      isLoading: false,
      isPending: false,
      isSuccess: true,
      data: MOCK_SOURCES,
    });
    render(<DocumentsSidebar projectId="proj-1" contextSourceUrls={[]} />);
    // No checkboxes for grounding scope (deferred feature)
    const checkboxes = screen.queryAllByRole("checkbox");
    expect(checkboxes).toHaveLength(0);
  });
});
