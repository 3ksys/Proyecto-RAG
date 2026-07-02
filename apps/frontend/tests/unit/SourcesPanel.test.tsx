/**
 * SourcesPanel.test.tsx — Strict TDD (RED first, then GREEN via T2-11).
 *
 * Tests for SourcesPanel organism: uses useSources hook internally.
 * Tasks: T2-10 (RED), T2-11 (IMPL makes this GREEN).
 * Spec: R-DP-03, R-DP-04, R-DP-05, R-DP-06
 *
 * Tests:
 *   test_renders_loading_state_when_fetching
 *   test_renders_empty_state_when_no_sources
 *   test_renders_error_state_on_failure
 *   test_renders_no_project_prompt_when_no_active_project
 *   test_does_not_call_api_when_no_active_project
 *   test_renders_source_list_on_success
 */

import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen } from "@testing-library/react";
import React from "react";
import type { SourceSummary } from "@/types/api";

// ---------------------------------------------------------------------------
// Mock useSources — SourcesPanel is an organism that uses this hook internally
// ---------------------------------------------------------------------------

vi.mock("@/lib/api/useSources");

// Import after mock declaration
import { useSources } from "@/lib/api/useSources";

// Import will fail (RED) until SourcesPanel is implemented in T2-11
import { SourcesPanel } from "@/components/organisms/SourcesPanel";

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
  { name: "Meeting Notes Q1", type: "manual", status: "completed", chunk_count: 12 },
  { name: "Drive Folder", type: "google_drive", status: "queued", chunk_count: 0 },
];

// ---------------------------------------------------------------------------
// Tests
// ---------------------------------------------------------------------------

describe("SourcesPanel — organism", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  // R-DP-05 — loading state
  it("test_renders_loading_state_when_fetching", () => {
    mockHook({ isLoading: true, isPending: true, isFetching: true });
    render(<SourcesPanel projectId="proj-1" />);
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
    const { container } = render(<SourcesPanel projectId="proj-1" />);
    // shadcn Skeleton renders divs with animate-pulse class
    const skeletons = container.querySelectorAll(".animate-pulse");
    expect(skeletons.length).toBeGreaterThan(0);
  });

  // R-DP-03 — empty state
  it("test_renders_empty_state_when_no_sources", () => {
    mockHook({ isLoading: false, isPending: false, isSuccess: true, data: [] });
    render(<SourcesPanel projectId="proj-1" />);
    expect(screen.getByText(/no hay fuentes ingresadas/i)).toBeInTheDocument();
  });

  // R-DP-06 — error state
  it("test_renders_error_state_on_failure", () => {
    mockHook({
      isLoading: false,
      isPending: false,
      isError: true,
      error: new Error("Network failure"),
    });
    render(<SourcesPanel projectId="proj-1" />);
    expect(screen.getByText(/error al cargar las fuentes/i)).toBeInTheDocument();
  });

  // R-DP-04 — no project selected
  it("test_renders_no_project_prompt_when_no_active_project", () => {
    // When no projectId, SourcesPanel must show a prompt — NOT call useSources with a real id
    mockHook({ isLoading: false, isPending: true });
    render(<SourcesPanel projectId={null} />);
    expect(screen.getByText(/seleccioná un proyecto/i)).toBeInTheDocument();
  });

  // R-DP-04 — API must NOT be called when no project
  it("test_does_not_call_api_when_no_active_project", () => {
    mockHook({ isLoading: false, isPending: true });
    render(<SourcesPanel projectId={null} />);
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
    render(<SourcesPanel projectId="proj-1" />);
    // Source names should be visible via SourceList
    expect(screen.getByText("Meeting Notes Q1")).toBeInTheDocument();
    expect(screen.getByText("Drive Folder")).toBeInTheDocument();
  });

  // R-DP-01 — read-only: no delete or re-ingest controls
  it("test_no_delete_controls_in_success_state", () => {
    mockHook({
      isLoading: false,
      isPending: false,
      isSuccess: true,
      data: MOCK_SOURCES,
    });
    render(<SourcesPanel projectId="proj-1" />);
    expect(
      screen.queryByRole("button", { name: /eliminar|delete|borrar|reingest|re-ingest/i })
    ).not.toBeInTheDocument();
  });
});
