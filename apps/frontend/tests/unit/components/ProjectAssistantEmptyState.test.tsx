/**
 * ProjectAssistantEmptyState.test.tsx — Strict TDD (RED first).
 *
 * figma-migration-ledger.json, batch B ("Asistente de Proyecto"), item B.1 ("tus
 * consultas - empty / project picker", frame `909:22129`/`932:22321`), sub-batch
 * B-ii-a.
 *
 * Honest test scoping (same philosophy as `tests/unit/EmptyQueryState.test.tsx`):
 * jsdom has no layout engine, so the actual centered/wrapped on-screen arrangement is
 * NOT automatable and NOT asserted here. What IS real and observable: the icon chip,
 * both copy lines (verbatim Spanish), and the three suggestion chips (verbatim copy,
 * correct accessible names) render; clicking a chip submits ITS OWN text as the
 * question (not a hardcoded string — triangulated against a second, different chip).
 *
 * Tests:
 *   test_empty_state_renders_icon_title_subtitle_and_three_suggestion_chips
 *   test_clicking_first_suggestion_chip_submits_its_own_text
 *   test_clicking_a_different_suggestion_chip_submits_that_different_text
 */

import { describe, it, expect, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import React from "react";

import { ProjectAssistantEmptyState } from "@/components/molecules/ProjectAssistantEmptyState";

const TITLE = "Elegí un proyecto para empezar";
const SUBTITLE =
  "Consultá el estado, equipo y avance de cualquier proyecto asignado.";

const SUGGESTION_PROMPTS = [
  "¿Qué configuraciones se definieron para la localización de Uruguay?",
  "¿Cuándo se aprobó el checklist de este proyecto?",
  "¿Qué dice el contrato sobre el alcance de Solo Localización?",
];

describe("ProjectAssistantEmptyState", () => {
  it("test_empty_state_renders_icon_title_subtitle_and_three_suggestion_chips", () => {
    render(<ProjectAssistantEmptyState onSubmit={vi.fn()} />);

    expect(
      screen.getByTestId("project-assistant-empty-icon")
    ).toBeInTheDocument();

    expect(screen.getByText(TITLE)).toBeInTheDocument();
    expect(screen.getByText(SUBTITLE)).toBeInTheDocument();

    const chips = SUGGESTION_PROMPTS.map((prompt) =>
      screen.getByRole("button", { name: prompt })
    );
    expect(chips).toHaveLength(3);
  });

  it("test_clicking_first_suggestion_chip_submits_its_own_text", async () => {
    const user = userEvent.setup();
    const onSubmit = vi.fn();
    render(<ProjectAssistantEmptyState onSubmit={onSubmit} />);

    await user.click(
      screen.getByRole("button", { name: SUGGESTION_PROMPTS[0] })
    );

    expect(onSubmit).toHaveBeenCalledOnce();
    expect(onSubmit).toHaveBeenCalledWith(SUGGESTION_PROMPTS[0]);
  });

  it("test_clicking_a_different_suggestion_chip_submits_that_different_text", async () => {
    // Triangulation: a hardcoded onSubmit(SUGGESTION_PROMPTS[0]) would pass the test
    // above but fail this one — proves the handler forwards the CLICKED chip's own
    // text, not a fixed string.
    const user = userEvent.setup();
    const onSubmit = vi.fn();
    render(<ProjectAssistantEmptyState onSubmit={onSubmit} />);

    await user.click(
      screen.getByRole("button", { name: SUGGESTION_PROMPTS[2] })
    );

    expect(onSubmit).toHaveBeenCalledOnce();
    expect(onSubmit).toHaveBeenCalledWith(SUGGESTION_PROMPTS[2]);
  });
});
