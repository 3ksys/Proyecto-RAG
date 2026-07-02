/**
 * UsageBadge.test.tsx — Strict TDD (RED first)
 *
 * Spec: usage-badge-muestra-tokens-y-costo + frontera-arquitectonica-componentes-puros
 * Tests:
 *   test_usage_badge_shows_tokens_and_cost
 *   test_usage_badge_null_renders_nothing
 *   test_usage_badge_renders_without_any_provider
 *   --- T1-16: teal token restyle ---
 *   test_usage_badge_has_data_testid
 *   test_usage_badge_no_blue_50_class
 *   test_usage_badge_no_blue_700_class
 *   test_usage_badge_uses_primary_teal_token
 *   --- T2-13: shadcn Badge primitive wrapping ---
 *   test_usage_badge_wraps_shadcn_badge_has_border_class
 *   test_usage_badge_wraps_shadcn_badge_has_transition_colors_class
 */

import { describe, it, expect } from "vitest";
import { render, screen } from "@testing-library/react";
import { UsageBadge } from "@/components/atoms/UsageBadge";

const USAGE = {
  input_tokens: 2000,
  output_tokens: 500,
  total_tokens: 2500,
  cost_usd: 0.0135,
  model: "us.anthropic.claude-sonnet-4-6",
};

describe("UsageBadge", () => {
  it("test_usage_badge_shows_tokens_cost_breakdown_and_model_inline", () => {
    render(<UsageBadge usage={USAGE} />);
    const badge = screen.getByTestId("usage-badge");
    expect(badge).toBeInTheDocument();
    expect(badge).toHaveTextContent(/2500/);
    expect(badge).toHaveTextContent(/tokens/);
    expect(badge).toHaveTextContent(/0\.0135/);
    // entrada/salida + modelo ahora INLINE (antes vivían en el tooltip).
    expect(badge).toHaveTextContent(/entrada 2000/);
    expect(badge).toHaveTextContent(/salida 500/);
    expect(badge).toHaveTextContent(/us\.anthropic\.claude-sonnet-4-6/);
    // ya no se usa el tooltip title: la info está visible.
    expect(badge).not.toHaveAttribute("title");
  });

  it("test_usage_badge_without_model_omits_it", () => {
    render(<UsageBadge usage={{ ...USAGE, model: null }} />);
    const badge = screen.getByTestId("usage-badge");
    expect(badge).toHaveTextContent(/entrada 2000/);
    expect(badge).toHaveTextContent(/salida 500/);
    expect(badge).not.toHaveTextContent(/claude-sonnet/);
  });

  it("test_usage_badge_null_renders_nothing", () => {
    render(<UsageBadge usage={null} />);
    expect(screen.queryByTestId("usage-badge")).toBeNull();
  });

  it("test_usage_badge_renders_without_any_provider", () => {
    // Must render without any store/QueryClient provider
    expect(() => render(<UsageBadge usage={USAGE} />)).not.toThrow();
    expect(screen.getByTestId("usage-badge")).toBeInTheDocument();
  });

  // --- T1-16: Teal token restyle (no hardcoded blue classes) ---

  it("test_usage_badge_has_data_testid", () => {
    render(<UsageBadge usage={USAGE} />);
    expect(screen.getByTestId("usage-badge")).toBeInTheDocument();
  });

  it("test_usage_badge_no_blue_50_class", () => {
    const { container } = render(<UsageBadge usage={USAGE} />);
    const badge = container.querySelector("[data-testid='usage-badge']") as HTMLElement;
    expect(badge?.className).not.toMatch(/bg-blue-50/);
    expect(badge?.className).not.toMatch(/blue-50/);
  });

  it("test_usage_badge_no_blue_700_class", () => {
    const { container } = render(<UsageBadge usage={USAGE} />);
    const badge = container.querySelector("[data-testid='usage-badge']") as HTMLElement;
    expect(badge?.className).not.toMatch(/text-blue-700/);
    expect(badge?.className).not.toMatch(/blue-700/);
  });

  it("test_usage_badge_uses_primary_teal_token", () => {
    // After T1-17 restyle: badge uses bg-primary/10 text-primary (teal)
    const { container } = render(<UsageBadge usage={USAGE} />);
    const badge = container.querySelector("[data-testid='usage-badge']") as HTMLElement;
    // Tailwind JIT generates exact class names like "bg-primary\/10" or "text-primary"
    expect(badge?.className).toMatch(/primary/);
  });

  // --- T2-13: shadcn Badge primitive wrapping (RED until UsageBadge wraps Badge) ---

  it("test_usage_badge_wraps_shadcn_badge_has_border_class", () => {
    // shadcn Badge cva base always includes 'border' — current plain span does not
    const { container } = render(<UsageBadge usage={USAGE} />);
    const badge = container.querySelector("[data-testid='usage-badge']") as HTMLElement;
    expect(badge?.className).toMatch(/\bborder\b/);
  });

  it("test_usage_badge_wraps_shadcn_badge_has_transition_colors_class", () => {
    // shadcn Badge cva base includes 'transition-colors' — current plain span does not
    const { container } = render(<UsageBadge usage={USAGE} />);
    const badge = container.querySelector("[data-testid='usage-badge']") as HTMLElement;
    expect(badge?.className).toMatch(/transition-colors/);
  });
});
