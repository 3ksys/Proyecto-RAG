/**
 * ConfidenceBadge.test.tsx — Strict TDD (RED first)
 *
 * Spec: confidence-badge-mapea-float-a-color-y-label + frontera-arquitectonica-componentes-puros
 * Tests:
 *   test_confidence_badge_high_shows_alta_green
 *   test_confidence_badge_mid_shows_media_yellow
 *   test_confidence_badge_low_shows_baja_red
 *   test_confidence_badge_zero_is_baja_not_sin_dato
 *   test_confidence_badge_null_shows_sin_dato_gray
 *   test_confidence_badge_renders_without_any_provider
 */

import { describe, it, expect } from "vitest";
import { render, screen } from "@testing-library/react";
import { ConfidenceBadge } from "@/components/atoms/ConfidenceBadge";

describe("ConfidenceBadge", () => {
  it("test_confidence_badge_high_shows_alta_green", () => {
    const { container } = render(<ConfidenceBadge confidence={0.82} />);
    expect(screen.getByText(/Alta/i)).toBeInTheDocument();
    // Value visible per PRD §5.3
    expect(screen.getByText(/0\.82/)).toBeInTheDocument();
    // Green indicator — data-variant or bg-green class
    const badge = container.firstChild as HTMLElement;
    const hasGreen =
      badge?.getAttribute("data-variant") === "high" ||
      badge?.className?.includes("green") ||
      container.querySelector("[data-variant='high']") !== null ||
      container.querySelector("[class*='green']") !== null;
    expect(hasGreen).toBe(true);
  });

  it("test_confidence_badge_mid_shows_media_yellow", () => {
    const { container } = render(<ConfidenceBadge confidence={0.55} />);
    expect(screen.getByText(/Media/i)).toBeInTheDocument();
    const hasYellow =
      container.querySelector("[data-variant='medium']") !== null ||
      container.querySelector("[class*='yellow']") !== null ||
      container.querySelector("[class*='amber']") !== null;
    expect(hasYellow).toBe(true);
  });

  it("test_confidence_badge_low_shows_baja_red", () => {
    const { container } = render(<ConfidenceBadge confidence={0.25} />);
    expect(screen.getByText(/Baja/i)).toBeInTheDocument();
    const hasRed =
      container.querySelector("[data-variant='low']") !== null ||
      container.querySelector("[class*='red']") !== null;
    expect(hasRed).toBe(true);
  });

  it("test_confidence_badge_zero_is_baja_not_sin_dato", () => {
    const { container } = render(<ConfidenceBadge confidence={0.0} />);
    // Must show "Baja" (not "Sin dato")
    expect(screen.getByText(/Baja/i)).toBeInTheDocument();
    expect(screen.queryByText(/Sin dato/i)).not.toBeInTheDocument();
    // Must be red (not gray)
    const hasRed =
      container.querySelector("[data-variant='low']") !== null ||
      container.querySelector("[class*='red']") !== null;
    expect(hasRed).toBe(true);
    const hasGray =
      container.querySelector("[data-variant='none']") !== null ||
      container.querySelector("[class*='gray']") !== null ||
      container.querySelector("[class*='slate']") !== null;
    expect(hasGray).toBe(false);
  });

  it("test_confidence_badge_null_shows_sin_dato_gray", () => {
    const { container } = render(<ConfidenceBadge confidence={null} />);
    expect(screen.getByText(/Sin dato/i)).toBeInTheDocument();
    const hasGray =
      container.querySelector("[data-variant='none']") !== null ||
      container.querySelector("[class*='gray']") !== null ||
      container.querySelector("[class*='slate']") !== null;
    expect(hasGray).toBe(true);
  });

  it("test_confidence_badge_renders_without_any_provider", () => {
    // Must render without any store/QueryClient provider
    expect(() => render(<ConfidenceBadge confidence={0.7} />)).not.toThrow();
    expect(screen.getByText(/Alta/i)).toBeInTheDocument();
  });
});
