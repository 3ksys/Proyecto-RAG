/**
 * FollowUpChips.test.tsx — Strict TDD RED tests (T3-08).
 *
 * Pure molecule:
 *   props: prompts (string[]) + onPick (fn) + layout? ("wrap" | "centered")
 *   renders clickable chips; clicking a chip calls onPick with that prompt text.
 *
 * Tests:
 *   test_renders_one_chip_per_prompt
 *   test_chip_shows_prompt_text
 *   test_clicking_chip_calls_onPick_with_prompt
 *   test_no_chips_when_prompts_empty
 *   test_multiple_chips_each_call_correct_prompt
 *   test_centered_layout_keeps_every_chip_in_one_centered_wrapping_group
 *   test_follow_up_chips_use_the_suggestion_chip_style
 *
 * rebrand-tekiio-ui retires `layout="two-plus-one"` (its only consumer, the empty state,
 * now wraps all three chips in ONE centered group — support-agent-answer-experience
 * §empty-state-renders-icon-copy-and-suggestion-chips) and replaces it with "centered".
 * History of the retired layout, kept for the reader:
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

  it("test_centered_layout_keeps_every_chip_in_one_centered_wrapping_group", () => {
    render(<FollowUpChips prompts={SAMPLE_PROMPTS} onPick={vi.fn()} layout="centered" />);

    const chips = SAMPLE_PROMPTS.map((prompt) => screen.getByText(prompt));
    const group = chips[0].parentElement;
    expect(chips[1].parentElement).toBe(group);
    expect(chips[2].parentElement).toBe(group);
    expect(group).toHaveClass("flex-wrap", "justify-center");
  });

  it("test_default_layout_is_a_single_wrap_grouping_not_centered", () => {
    render(<FollowUpChips prompts={SAMPLE_PROMPTS} onPick={vi.fn()} />);

    const chips = SAMPLE_PROMPTS.map((prompt) => screen.getByText(prompt));
    // Default ("wrap") keeps every chip in the same single grouping, left-aligned under
    // the answer it follows.
    expect(chips[0].parentElement).toBe(chips[2].parentElement);
    expect(chips[0].parentElement).toHaveClass("flex-wrap");
    expect(chips[0].parentElement).not.toHaveClass("justify-center");
  });

  // chat-query §chat-contrato-visual-del-rebrand: the follow-ups MUST use the same chip
  // style as the empty state's suggestions (one Chip, both layouts).
  it("test_follow_up_chips_use_the_suggestion_chip_style", () => {
    render(<FollowUpChips prompts={SAMPLE_PROMPTS} onPick={vi.fn()} />);
    for (const prompt of SAMPLE_PROMPTS) {
      expect(screen.getByRole("button", { name: prompt })).toHaveClass(
        "bg-secondary",
        "text-on-secondary-container",
        "h-8",
        "rounded-[20px]"
      );
    }
  });
});
