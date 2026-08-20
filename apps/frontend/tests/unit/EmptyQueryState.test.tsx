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
 *   test_empty_state_renders_icon_copy_and_three_suggestion_chips_two_over_one
 *   test_clicking_suggestion_chip_submits_it_as_the_question
 */

import { describe, it, expect, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import React from "react";

import { EmptyQueryState } from "@/components/molecules/EmptyQueryState";

const COPY_LINE_1 = "Escribí tu consulta para empezar.";
const COPY_LINE_2 =
  "Preguntá lo que quieras sobre la documentación oficial de NetSuite.";

const SUGGESTION_PROMPTS = [
  "¿Cómo configuro una nota de crédito en NetSuite?",
  "¿Qué pasos sigo para dar de alta un nuevo usuario?",
  "¿NetSuite tiene una función de conciliación bancaria?",
];

describe("EmptyQueryState", () => {
  // Scenario: el estado vacío muestra ícono, copy y 3 chips en 2 filas
  // _Verificación vitest:_ test_empty_state_renders_icon_copy_and_three_suggestion_chips_two_over_one
  it("test_empty_state_renders_icon_copy_and_three_suggestion_chips_two_over_one", () => {
    render(<EmptyQueryState onSubmit={vi.fn()} />);

    // Icon chip (Frame 7, manage_search) — decorative, but the chip itself is real markup.
    expect(screen.getByTestId("empty-state-icon")).toBeInTheDocument();

    // Both copy lines, verbatim.
    expect(screen.getByText(COPY_LINE_1)).toBeInTheDocument();
    expect(screen.getByText(COPY_LINE_2)).toBeInTheDocument();

    // Exactly 3 suggestion chips, verbatim copy as their accessible name.
    const chips = SUGGESTION_PROMPTS.map((prompt) =>
      screen.getByRole("button", { name: prompt })
    );
    expect(chips).toHaveLength(3);

    // Two DOM groupings (structural fact, not a visual/pixel assertion — see file header
    // and FollowUpChips.test.tsx): the first two chips share a parent, the third does not.
    expect(chips[0].parentElement).toBe(chips[1].parentElement);
    expect(chips[0].parentElement).not.toBe(chips[2].parentElement);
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
