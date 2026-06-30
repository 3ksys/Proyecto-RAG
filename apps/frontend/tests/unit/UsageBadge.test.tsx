/**
 * UsageBadge.test.tsx — Strict TDD (RED first)
 *
 * Spec: usage-badge-muestra-tokens-y-costo + frontera-arquitectonica-componentes-puros
 * Tests:
 *   test_usage_badge_shows_tokens_and_cost
 *   test_usage_badge_null_renders_nothing
 *   test_usage_badge_renders_without_any_provider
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
});
