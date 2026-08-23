/**
 * ProjectAssistantAnsweredState.test.tsx — Strict TDD (RED first).
 *
 * figma-migration-ledger.json, batch B ("Asistente de Proyecto"), item B.3 ("tus
 * consultas - answered", full-page frame `916:22612`; answer-block sub-frame
 * `922:12598`) plus item B.5 ("fragmento tooltip", frame `1506:25737`), sub-batch
 * B-ii-b. Item B.4 (sources drawer, frame `922:12697`) is verified against the
 * already-built `SourcesDrawer.tsx`/`SourceGroupList.tsx` and reused unmodified — this
 * component only exposes the `onOpenSources` callback the drawer's caller wires.
 *
 * Honest test scoping (same philosophy as the sibling B.1/B.2 test files): jsdom has
 * no layout engine, so the actual on-screen arrangement is NOT automatable and NOT
 * asserted here. What IS real and observable: the submitted question renders verbatim,
 * the three answer paragraphs render verbatim, the sources button carries the correct
 * accessible name and calls `onOpenSources`, the count badge's tooltip shows the
 * verbatim fragment copy on focus, and the feedback row is genuinely wired to `onVote`
 * (not just present) — triangulated against a second, different question to prove the
 * bubble echoes the prop, not a fixed string.
 *
 * Tests:
 *   test_renders_the_submitted_question_and_the_three_answer_paragraphs_verbatim
 *   test_renders_a_different_submitted_question (triangulation)
 *   test_sources_button_has_the_fundamentado_label_and_calls_on_open_sources
 *   test_count_badge_shows_the_fragment_tooltip_on_focus
 *   test_feedback_thumb_up_click_forwards_the_vote_to_on_vote
 */

import { describe, it, expect, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import React from "react";

import { ProjectAssistantAnsweredState } from "@/components/molecules/ProjectAssistantAnsweredState";

const ANSWER_PARAGRAPHS = [
  "El proyecto Ripio se encuentra en la etapa de Cuestionario en curso. El checklist fue aprobado el 15 de julio y el cuestionario fue habilitado ese mismo día para las localizaciones de Uruguay y Argentina.",
  "Uruguay tiene un avance del 78% y se encuentra en curso. Argentina tiene un avance del 45% y también está en curso. Ninguna de las dos localizaciones fue enviada todavía para revisión.",
  "El equipo asignado a Uruguay es Lucía Fernández como consultora y Martín Fernández como líder de proyecto. Para Argentina, el consultor asignado es Nicolás Herrera.",
];

describe("ProjectAssistantAnsweredState", () => {
  it("test_renders_the_submitted_question_and_the_three_answer_paragraphs_verbatim", () => {
    render(
      <ProjectAssistantAnsweredState
        question="¿Cómo está el proyecto Ripio?"
        feedbackValue={null}
        onVote={vi.fn()}
        onOpenSources={vi.fn()}
      />
    );

    expect(
      screen.getByText("¿Cómo está el proyecto Ripio?")
    ).toBeInTheDocument();

    for (const paragraph of ANSWER_PARAGRAPHS) {
      expect(screen.getByText(paragraph)).toBeInTheDocument();
    }
  });

  it("test_renders_a_different_submitted_question", () => {
    // Triangulation: a hardcoded bubble text would pass the test above but fail this
    // one — proves the bubble echoes the `question` prop, not a fixed string.
    render(
      <ProjectAssistantAnsweredState
        question="¿Qué avance tiene Argentina?"
        feedbackValue={null}
        onVote={vi.fn()}
        onOpenSources={vi.fn()}
      />
    );

    expect(screen.getByText("¿Qué avance tiene Argentina?")).toBeInTheDocument();
    expect(
      screen.queryByText("¿Cómo está el proyecto Ripio?")
    ).not.toBeInTheDocument();
  });

  it("test_sources_button_has_the_fundamentado_label_and_calls_on_open_sources", async () => {
    const user = userEvent.setup();
    const onOpenSources = vi.fn();
    render(
      <ProjectAssistantAnsweredState
        question="q"
        feedbackValue={null}
        onVote={vi.fn()}
        onOpenSources={onOpenSources}
      />
    );

    const button = screen.getByRole("button", {
      name: "Fundamentado en 1 fuente",
    });
    await user.click(button);

    expect(onOpenSources).toHaveBeenCalledOnce();
  });

  it("test_count_badge_shows_the_fragment_tooltip_on_focus", async () => {
    const user = userEvent.setup();
    render(
      <ProjectAssistantAnsweredState
        question="q"
        feedbackValue={null}
        onVote={vi.fn()}
        onOpenSources={vi.fn()}
      />
    );

    // The badge is the first focusable control in this component (see file header's
    // OPEN ASSUMPTION note on why the tooltip attaches here rather than to the button).
    await user.tab();

    expect(await screen.findByRole("tooltip")).toHaveTextContent(
      "Fragmento utilizado para generar esta respuesta"
    );
  });

  it("test_feedback_thumb_up_click_forwards_the_vote_to_on_vote", async () => {
    const user = userEvent.setup();
    const onVote = vi.fn();
    render(
      <ProjectAssistantAnsweredState
        question="q"
        feedbackValue={null}
        onVote={onVote}
        onOpenSources={vi.fn()}
      />
    );

    await user.click(screen.getByRole("button", { name: "Marcar como útil" }));

    expect(onVote).toHaveBeenCalledWith("up");
  });
});
