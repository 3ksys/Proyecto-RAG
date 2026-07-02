/**
 * SourceList.test.tsx — Strict TDD (RED first, then GREEN via T2-11).
 *
 * Tests for SourceList pure molecule: props-only, no hooks, no store.
 * Tasks: T2-10 (RED), T2-11 (IMPL makes this GREEN).
 * Spec: R-DP-01, R-DP-02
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
 *   test_no_delete_button
 *   test_no_edit_button
 */

import { describe, it, expect } from "vitest";
import { render, screen } from "@testing-library/react";
import type { SourceSummary } from "@/types/api";

// Import will fail (RED) until SourceList is implemented in T2-11
import { SourceList } from "@/components/molecules/SourceList";

const MOCK_SOURCES: SourceSummary[] = [
  { name: "Meeting Notes Q1", type: "manual", status: "completed", chunk_count: 12 },
  { name: "Drive Folder", type: "google_drive", status: "failed", chunk_count: 3 },
  { name: "Video Transcript", type: "video", status: "queued", chunk_count: 0 },
  { name: "Open Project WP", type: "openproject", status: "processing", chunk_count: 7 },
  { name: "Pending Audio", type: "transcript", status: "pending_transcription", chunk_count: 0 },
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
    render(<SourceList sources={MOCK_SOURCES} />);
    // Read-only panel: NO delete controls (R-DP-01)
    expect(screen.queryByRole("button", { name: /eliminar|delete|borrar/i })).not.toBeInTheDocument();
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
