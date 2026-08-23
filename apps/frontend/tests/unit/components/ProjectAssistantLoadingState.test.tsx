/**
 * ProjectAssistantLoadingState.test.tsx — Strict TDD (RED first).
 *
 * figma-migration-ledger.json, batch B ("Asistente de Proyecto"), item B.2 ("tus
 * consultas - loading", frame `916:22428`/`916:22452`), sub-batch B-ii-a.
 *
 * Honest test scoping: jsdom has no layout engine, so the actual right-aligned /
 * bottom-anchored on-screen arrangement is NOT automatable and NOT asserted here (see
 * `EmptyQueryState.test.tsx`'s header for the same precedent). What IS real and
 * observable: the submitted question renders verbatim inside the bubble, and exactly
 * one accessible loading indicator (`role="status"`) with the verbatim
 * "Procesando..." label renders alongside it — triangulated with a second, different
 * question to prove the bubble echoes the prop, not a fixed string.
 *
 * Tests:
 *   test_loading_state_renders_the_submitted_question_and_procesando_indicator
 *   test_loading_state_renders_a_different_submitted_question (triangulation)
 */

import { describe, it, expect } from "vitest";
import { render, screen } from "@testing-library/react";
import React from "react";

import { ProjectAssistantLoadingState } from "@/components/molecules/ProjectAssistantLoadingState";

describe("ProjectAssistantLoadingState", () => {
  it("test_loading_state_renders_the_submitted_question_and_procesando_indicator", () => {
    render(
      <ProjectAssistantLoadingState question="¿Cuándo se aprobó el checklist de este proyecto?" />
    );

    expect(
      screen.getByText("¿Cuándo se aprobó el checklist de este proyecto?")
    ).toBeInTheDocument();

    // Verbatim copy, three ASCII periods (per the design brief, not the "…" glyph the
    // general chat's own "Procesando" row uses elsewhere).
    expect(screen.getByText("Procesando...")).toBeInTheDocument();

    // Exactly one accessible loading indicator — the Spinner atom.
    expect(screen.getAllByRole("status")).toHaveLength(1);
  });

  it("test_loading_state_renders_a_different_submitted_question", () => {
    // Triangulation: a hardcoded bubble text would pass the test above but fail this
    // one — proves the bubble echoes the `question` prop, not a fixed string.
    render(
      <ProjectAssistantLoadingState question="¿Qué dice el contrato sobre el alcance de Solo Localización?" />
    );

    expect(
      screen.getByText(
        "¿Qué dice el contrato sobre el alcance de Solo Localización?"
      )
    ).toBeInTheDocument();
    expect(
      screen.queryByText("¿Cuándo se aprobó el checklist de este proyecto?")
    ).not.toBeInTheDocument();
  });

  it("test_question_bubble_uses_the_apps_accent_pair_not_the_frames_secondary_container", () => {
    // Pins a DECLARED DEVIATION, so it must be executable rather than only a comment.
    //
    // The Figma frame specifies Secondary Container (#c7e1f1) for this bubble, but
    // `user-question-bubble-uses-accent-token-pair` mandates bg-accent/
    // text-accent-foreground (#9fcbf2/#09293b) for the user question bubble in
    // ChatPanel. Same element, same job, two modules, two different hexes -- almost
    // certainly a Figma slip rather than intentional per-module theming. The app's
    // pair wins so the bubble does not change colour as the user switches modules.
    //
    // Without this test the decision lives only in a docstring, and the next person
    // reading the frame reverts it in good faith. If a designer confirms the
    // per-module difference IS intentional, delete this test and the deviation note
    // together -- not one without the other.
    render(<ProjectAssistantLoadingState question="Cual es el estado del proyecto?" />);

    const bubble = screen.getByText("Cual es el estado del proyecto?");

    expect(bubble.className).toContain("bg-accent");
    expect(bubble.className).toContain("text-accent-foreground");
    expect(bubble.className).not.toContain("bg-secondary");
  });
});
