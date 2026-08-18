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
 *   --- T1-14 semantic tokens ---
 *   test_confidence_badge_low_has_data_variant_low
 *   test_confidence_badge_low_has_no_slate_or_gray_class
 *   test_confidence_badge_uses_semantic_token_classes_not_hardcoded_colors
 *   --- T2-13 shadcn Badge primitive wrapping ---
 *   test_confidence_badge_wraps_shadcn_badge_has_border_class
 *   test_confidence_badge_wraps_shadcn_badge_has_transition_colors_class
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
    // data-variant drives styling (semantic tokens) — no longer check bg-green-100
    expect(container.querySelector("[data-variant='high']")).not.toBeNull();
  });

  it("test_confidence_badge_mid_shows_media_yellow", () => {
    const { container } = render(<ConfidenceBadge confidence={0.55} />);
    expect(screen.getByText(/Media/i)).toBeInTheDocument();
    expect(container.querySelector("[data-variant='medium']")).not.toBeNull();
  });

  it("test_confidence_badge_low_shows_baja_red", () => {
    const { container } = render(<ConfidenceBadge confidence={0.25} />);
    expect(screen.getByText(/Baja/i)).toBeInTheDocument();
    expect(container.querySelector("[data-variant='low']")).not.toBeNull();
  });

  it("test_confidence_badge_zero_is_baja_not_sin_dato", () => {
    const { container } = render(<ConfidenceBadge confidence={0.0} />);
    // Must show "Baja" (not "Sin dato")
    expect(screen.getByText(/Baja/i)).toBeInTheDocument();
    expect(screen.queryByText(/Sin dato/i)).not.toBeInTheDocument();
    // data-variant must be "low", not "none"
    expect(container.querySelector("[data-variant='low']")).not.toBeNull();
    expect(container.querySelector("[data-variant='none']")).toBeNull();
    // Must NOT use gray or slate classes (those are for null/no-data only)
    const badge = container.querySelector("[data-variant='low']") as HTMLElement;
    expect(badge?.className).not.toMatch(/gray/);
    expect(badge?.className).not.toMatch(/slate/);
  });

  it("test_confidence_badge_null_shows_sin_dato_gray", () => {
    const { container } = render(<ConfidenceBadge confidence={null} />);
    expect(screen.getByText(/Sin dato/i)).toBeInTheDocument();
    // null uses muted/neutral styling (not a semantic signal)
    expect(container.querySelector("[data-variant='none']")).not.toBeNull();
  });

  it("test_confidence_badge_renders_without_any_provider", () => {
    // Must render without any store/QueryClient provider
    expect(() => render(<ConfidenceBadge confidence={0.7} />)).not.toThrow();
    expect(screen.getByText(/Alta/i)).toBeInTheDocument();
  });

  // --- T1-14: Semantic token tests (RED until impl uses token utilities) ---

  it("test_confidence_badge_low_has_data_variant_low", () => {
    const { container } = render(<ConfidenceBadge confidence={0.1} />);
    const badge = container.querySelector("[data-testid='confidence-badge']") as HTMLElement;
    expect(badge).not.toBeNull();
    expect(badge?.getAttribute("data-variant")).toBe("low");
  });

  it("test_confidence_badge_low_has_no_slate_or_gray_class", () => {
    const { container } = render(<ConfidenceBadge confidence={0.1} />);
    const badge = container.querySelector("[data-testid='confidence-badge']") as HTMLElement;
    // low/"Baja" must use danger token, NEVER gray/slate
    expect(badge?.className).not.toMatch(/slate/);
    expect(badge?.className).not.toMatch(/gray/);
  });

  // --- T2-13: shadcn Badge primitive wrapping (RED until ConfidenceBadge wraps Badge) ---

  it("test_confidence_badge_wraps_shadcn_badge_has_border_class", () => {
    // shadcn Badge cva base always includes 'border' — current plain span does not
    const { container } = render(<ConfidenceBadge confidence={0.82} />);
    const badge = container.querySelector("[data-testid='confidence-badge']") as HTMLElement;
    expect(badge?.className).toMatch(/\bborder\b/);
  });

  it("test_confidence_badge_wraps_shadcn_badge_has_transition_colors_class", () => {
    // shadcn Badge cva base includes 'transition-colors' — current plain span does not
    const { container } = render(<ConfidenceBadge confidence={0.5} />);
    const badge = container.querySelector("[data-testid='confidence-badge']") as HTMLElement;
    expect(badge?.className).toMatch(/transition-colors/);
  });

  // --- tabular-aggregation-guard D4/spec confidence-badge-mapea-float-a-color-y-label:
  // label wording names retrieval/search agreement, NOT answer-quality "confianza" ---

  it("test_confidence_badge_label_wording_names_search_agreement_not_confianza", () => {
    const { container: highC } = render(<ConfidenceBadge confidence={0.82} />);
    const highBadge = highC.querySelector("[data-testid='confidence-badge']") as HTMLElement;
    const midC = render(<ConfidenceBadge confidence={0.55} />).container;
    const midBadge = midC.querySelector("[data-testid='confidence-badge']") as HTMLElement;
    const lowC = render(<ConfidenceBadge confidence={0.25} />).container;
    const lowBadge = lowC.querySelector("[data-testid='confidence-badge']") as HTMLElement;

    // Must NOT read as an answer-quality assessment ("Alta/Media/Baja confianza").
    expect(highBadge?.textContent).not.toMatch(/confianza/i);
    expect(midBadge?.textContent).not.toMatch(/confianza/i);
    expect(lowBadge?.textContent).not.toMatch(/confianza/i);

    // Must name retrieval/search agreement instead.
    expect(highBadge?.textContent).toMatch(/concordancia|coincidencia|acuerdo/i);
    expect(midBadge?.textContent).toMatch(/concordancia|coincidencia|acuerdo/i);
    expect(lowBadge?.textContent).toMatch(/concordancia|coincidencia|acuerdo/i);
  });

  it("test_confidence_badge_thresholds_variant_and_testid_unchanged_after_relabel", () => {
    // Thresholds, data-variant, data-testid, and the 0.0/null branches stay unchanged.
    const { container: highC } = render(<ConfidenceBadge confidence={0.7} />);
    expect(highC.querySelector("[data-variant='high']")).not.toBeNull();

    const { container: midC } = render(<ConfidenceBadge confidence={0.4} />);
    expect(midC.querySelector("[data-variant='medium']")).not.toBeNull();

    const { container: lowC } = render(<ConfidenceBadge confidence={0.39} />);
    expect(lowC.querySelector("[data-variant='low']")).not.toBeNull();

    const { container: zeroC } = render(<ConfidenceBadge confidence={0.0} />);
    expect(zeroC.querySelector("[data-variant='low']")).not.toBeNull();
    expect(zeroC.querySelector("[data-variant='none']")).toBeNull();

    const { container: nullC } = render(<ConfidenceBadge confidence={null} />);
    expect(nullC.querySelector("[data-variant='none']")).not.toBeNull();
    expect(screen.getAllByTestId("confidence-badge").length).toBeGreaterThan(0);
  });

  it("test_confidence_badge_uses_semantic_token_classes_not_hardcoded_colors", () => {
    // After restyle: classes should reference semantic tokens (bg-danger, bg-success, etc.)
    // NOT hardcoded Tailwind palette classes like bg-green-100, bg-yellow-100, bg-red-100
    const { container: highContainer } = render(<ConfidenceBadge confidence={0.82} />);
    const highBadge = highContainer.querySelector("[data-variant='high']") as HTMLElement;
    expect(highBadge?.className).not.toMatch(/bg-green-\d+/);
    expect(highBadge?.className).not.toMatch(/text-green-\d+/);

    const { container: midContainer } = render(<ConfidenceBadge confidence={0.55} />);
    const midBadge = midContainer.querySelector("[data-variant='medium']") as HTMLElement;
    expect(midBadge?.className).not.toMatch(/bg-yellow-\d+/);
    expect(midBadge?.className).not.toMatch(/text-yellow-\d+/);

    const { container: lowContainer } = render(<ConfidenceBadge confidence={0.1} />);
    const lowBadge = lowContainer.querySelector("[data-variant='low']") as HTMLElement;
    expect(lowBadge?.className).not.toMatch(/bg-red-\d+/);
    expect(lowBadge?.className).not.toMatch(/text-red-\d+/);
  });
});
