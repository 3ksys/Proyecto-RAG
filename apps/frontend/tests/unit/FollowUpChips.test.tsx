/**
 * FollowUpChips.test.tsx — Strict TDD RED tests (T3-08).
 *
 * Pure molecule:
 *   props: prompts (string[]) + onPick (fn) + layout? ("wrap" | "two-plus-one")
 *   renders clickable chips; clicking a chip calls onPick with that prompt text.
 *
 * Tests:
 *   test_renders_one_chip_per_prompt
 *   test_chip_shows_prompt_text
 *   test_clicking_chip_calls_onPick_with_prompt
 *   test_no_chips_when_prompts_empty
 *   test_multiple_chips_each_call_correct_prompt
 *   test_layout_two_plus_one_splits_first_two_and_rest_into_separate_dom_groupings
 *
 * Fase 5 (WU-6) adds the `layout="two-plus-one"` prop (design.md Decision 3 reuse table):
 * two DOM groupings — first with the leading pair, second with the rest — matching the
 * empty state's chip row (Frame 1000003129 in reference/figma-context.md). This is a
 * STRUCTURAL assertion (which elements share a parent), not a pixel/visual one: jsdom has
 * no layout engine, so the actual on-screen 2-over-1 arrangement it produces via CSS is
 * NOT verified by this or any other test in this suite.
 */

import { describe, it, expect, vi } from "vitest";
import { render, screen, fireEvent } from "@testing-library/react";
import React from "react";

// Import will fail (RED) until FollowUpChips is implemented
import { FollowUpChips } from "@/components/molecules/FollowUpChips";

const SAMPLE_PROMPTS = [
  "¿Cuáles son los requisitos del BRD?",
  "¿Qué tecnologías usa el proyecto?",
  "Resumí los acuerdos del sprint",
];

describe("FollowUpChips — pure molecule", () => {
  it("test_renders_one_chip_per_prompt", () => {
    render(<FollowUpChips prompts={SAMPLE_PROMPTS} onPick={vi.fn()} />);
    const buttons = screen.getAllByRole("button");
    expect(buttons).toHaveLength(SAMPLE_PROMPTS.length);
  });

  it("test_chip_shows_prompt_text", () => {
    render(<FollowUpChips prompts={SAMPLE_PROMPTS} onPick={vi.fn()} />);
    for (const prompt of SAMPLE_PROMPTS) {
      expect(screen.getByText(prompt)).toBeInTheDocument();
    }
  });

  it("test_clicking_chip_calls_onPick_with_prompt", () => {
    const onPick = vi.fn();
    render(<FollowUpChips prompts={SAMPLE_PROMPTS} onPick={onPick} />);
    const firstChip = screen.getByText(SAMPLE_PROMPTS[0]);
    fireEvent.click(firstChip);
    expect(onPick).toHaveBeenCalledOnce();
    expect(onPick).toHaveBeenCalledWith(SAMPLE_PROMPTS[0]);
  });

  it("test_no_chips_when_prompts_empty", () => {
    render(<FollowUpChips prompts={[]} onPick={vi.fn()} />);
    // No buttons when no prompts
    const buttons = screen.queryAllByRole("button");
    expect(buttons).toHaveLength(0);
  });

  it("test_multiple_chips_each_call_correct_prompt", () => {
    const onPick = vi.fn();
    render(<FollowUpChips prompts={SAMPLE_PROMPTS} onPick={onPick} />);

    // Click the second chip
    fireEvent.click(screen.getByText(SAMPLE_PROMPTS[1]));
    expect(onPick).toHaveBeenCalledWith(SAMPLE_PROMPTS[1]);

    // Click the third chip
    fireEvent.click(screen.getByText(SAMPLE_PROMPTS[2]));
    expect(onPick).toHaveBeenCalledWith(SAMPLE_PROMPTS[2]);

    expect(onPick).toHaveBeenCalledTimes(2);
  });

  it("test_layout_two_plus_one_splits_first_two_and_rest_into_separate_dom_groupings", () => {
    render(
      <FollowUpChips
        prompts={SAMPLE_PROMPTS}
        onPick={vi.fn()}
        layout="two-plus-one"
      />
    );

    const chips = SAMPLE_PROMPTS.map((prompt) => screen.getByText(prompt));

    // First two chips share one DOM grouping; the third is in a separate one.
    expect(chips[0].parentElement).toBe(chips[1].parentElement);
    expect(chips[0].parentElement).not.toBe(chips[2].parentElement);
    expect(chips[0].parentElement?.children).toHaveLength(2);
    expect(chips[2].parentElement?.children).toHaveLength(1);
  });

  it("test_default_layout_is_a_single_wrap_grouping_unlike_two_plus_one", () => {
    render(<FollowUpChips prompts={SAMPLE_PROMPTS} onPick={vi.fn()} />);

    const chips = SAMPLE_PROMPTS.map((prompt) => screen.getByText(prompt));
    // Default ("wrap") keeps every chip in the same single grouping.
    expect(chips[0].parentElement).toBe(chips[2].parentElement);
  });
});
