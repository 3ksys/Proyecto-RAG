/**
 * EmptyQueryState.test.tsx — Strict TDD (RED first). Fase 5 (WU-6).
 *
 * `EmptyQueryState` is a pure molecule: icon chip + two copy lines + 3 suggestion chips
 * (reusing `FollowUpChips` with `layout="two-plus-one"`), rendered when `ChatPanel` has no
 * history and no pending question (Figma `1873:18619`).
 *
 * Honest test scoping: jsdom has no layout engine, so the actual on-screen 2-over-1
 * arrangement and absolute Figma geometry (Frame 7 44×44 at x=760,y=263.5; Frame
 * 1000003096 453×53; Frame 1000003129 1190×76) are NOT automatable and are NOT asserted
 * here — see `FollowUpChips.test.tsx` for the one structural (non-visual) DOM-grouping
 * assertion that IS real. What this suite asserts is real and observable: the icon chip,
 * both copy lines, and the three suggestion chips (verbatim copy, correct accessible
 * names) render; clicking a chip submits it as the question.
 *
 * Spec: empty-state-renders-icon-copy-and-suggestion-chips
 *
 * Tests:
 *   test_empty_state_renders_icon_copy_and_three_suggestion_chips_in_one_wrapping_group
 *     (replaces ..._two_over_one: rebrand-tekiio-ui moved the chips into ONE wrapping,
 *     centered group)
 *   test_suggestion_chips_use_secondary_container_pair
 *   test_clicking_suggestion_chip_submits_it_as_the_question
 */

import { describe, it, expect, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import React from "react";

import { EmptyQueryState } from "@/components/molecules/EmptyQueryState";

const COPY_LINE_1 = "Escribí tu consulta para empezar";
const COPY_LINE_2 =
  "Preguntá lo que quieras sobre la información a la que tenés acceso.";

const SUGGESTION_PROMPTS = [
  "¿Tenemos algo armado sobre conciliación bancaria?",
  "¿Qué documentación tenemos del proyecto Ripio?",
  "¿Cuál es el proceso de onboarding de un nuevo cliente?",
];

describe("EmptyQueryState", () => {
  // Scenario: el estado vacío muestra ícono, copy y 3 chips en un grupo que envuelve
  // _Verificación vitest:_ test_empty_state_renders_icon_copy_and_three_suggestion_chips_in_one_wrapping_group
  it("test_empty_state_renders_icon_copy_and_three_suggestion_chips_in_one_wrapping_group", () => {
    render(<EmptyQueryState onSubmit={vi.fn()} />);

    // Icon chip (manage_search): 44px tile on On Secondary, radius 12.
    const icon = screen.getByTestId("empty-state-icon");
    expect(icon).toHaveClass("h-11", "w-11", "rounded-xl", "bg-accent-foreground");
    expect(icon.className).not.toMatch(/rounded-full/);

    // Both copy lines, verbatim; the first in title-lg (display family via the scale).
    expect(screen.getByText(COPY_LINE_1)).toHaveClass("text-title-lg");
    expect(screen.getByText(COPY_LINE_2)).toHaveClass("text-label-lg");

    // Exactly 3 suggestion chips, verbatim copy as their accessible name.
    const chips = SUGGESTION_PROMPTS.map((prompt) =>
      screen.getByRole("button", { name: prompt })
    );
    expect(chips).toHaveLength(3);

    // ONE DOM group (structural fact, not a visual/pixel assertion — jsdom has no layout):
    // all three chips share a parent, and that parent wraps and centers its lines.
    const group = chips[0].parentElement;
    expect(chips[1].parentElement).toBe(group);
    expect(chips[2].parentElement).toBe(group);
    expect(group).toHaveClass("flex-wrap", "justify-center");
  });

  // Scenario: los chips usan el par Secondary Container
  it("test_suggestion_chips_use_secondary_container_pair", () => {
    render(<EmptyQueryState onSubmit={vi.fn()} />);
    for (const prompt of SUGGESTION_PROMPTS) {
      const chip = screen.getByRole("button", { name: prompt });
      expect(chip).toHaveClass(
        "bg-secondary",
        "text-on-secondary-container",
        "h-8",
        "rounded-[20px]",
        "text-title-md"
      );
      // The retired look: a translucent Primary outline chip.
      expect(chip.className).not.toMatch(/\bbg-primary\/|\btext-primary\b/);
    }
  });

  // Scenario: click en un chip de sugerencia envía la pregunta
  // _Verificación vitest:_ test_clicking_suggestion_chip_submits_it_as_the_question
  it("test_clicking_suggestion_chip_submits_it_as_the_question", async () => {
    const user = userEvent.setup();
    const onSubmit = vi.fn();
    render(<EmptyQueryState onSubmit={onSubmit} />);

    await user.click(
      screen.getByRole("button", { name: SUGGESTION_PROMPTS[0] })
    );

    expect(onSubmit).toHaveBeenCalledOnce();
    expect(onSubmit).toHaveBeenCalledWith(SUGGESTION_PROMPTS[0]);
  });
});
