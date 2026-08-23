/**
 * ProjectAssistantPanel.test.tsx — Strict TDD (RED first).
 *
 * figma-migration-ledger.json, batch B ("Asistente de Proyecto"), sub-batches B-ii-a
 * and B-ii-b. `ProjectAssistantPanel` is a MOCK organism (explicit instruction: no
 * data fetching, no mutations) composing `ProjectAssistantEmptyState` (B.1),
 * `ProjectAssistantLoadingState` (B.2), `ProjectAssistantAnsweredState` (B.3, plus the
 * B.4 sources-drawer wiring and the B.5 fragment tooltip it owns internally), a
 * generic error block, and the already-shipped `ChatComposer` — switching between them
 * via local `phase` state only, never a real hook.
 *
 * `initialPhase`/`initialQuestion` exist so every variant (including "error" and
 * "answered", neither of which this mock can reach on its own today — there is no
 * fetch to fail, and no timer/hook simulates a completed answer) has a render test,
 * per the explicit-variant requirement. `ProjectAssistantPanel` also owns the
 * `SourcesDrawer`'s `open` state and the feedback row's `value`, mirroring how
 * `ChatPanel` owns the equivalent state for the general chat flow (B-ii-b).
 *
 * Tests:
 *   test_default_phase_renders_the_empty_state_and_an_enabled_composer
 *   test_clicking_a_suggestion_chip_switches_to_the_loading_state_with_that_question
 *   test_submitting_the_composer_also_switches_to_the_loading_state
 *   test_initial_phase_error_renders_a_generic_alert
 *   test_initial_phase_answered_renders_the_answer_block_with_the_initial_question
 *   test_clicking_the_sources_button_in_answered_phase_opens_the_sources_drawer
 */

import { describe, it, expect } from "vitest";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import React from "react";

import { ProjectAssistantPanel } from "@/components/organisms/ProjectAssistantPanel";

describe("ProjectAssistantPanel", () => {
  it("test_default_phase_renders_the_empty_state_and_an_enabled_composer", () => {
    render(<ProjectAssistantPanel />);

    expect(
      screen.getByText("Elegí un proyecto para empezar")
    ).toBeInTheDocument();

    const submit = screen.getByRole("button", { name: "Enviar" });
    // Composer submit is disabled only while empty/pending — with no text typed yet
    // it is disabled for that reason, but the field itself must be enabled (not
    // `isPending`) while idle.
    expect(screen.getByRole("textbox")).not.toBeDisabled();
    expect(submit).toBeDisabled();
  });

  it("test_clicking_a_suggestion_chip_switches_to_the_loading_state_with_that_question", async () => {
    const user = userEvent.setup();
    render(<ProjectAssistantPanel />);

    const question = "¿Cuándo se aprobó el checklist de este proyecto?";
    await user.click(screen.getByRole("button", { name: question }));

    // Loading UI: the question bubble + the Procesando indicator.
    expect(screen.getByText(question)).toBeInTheDocument();
    expect(screen.getByText("Procesando...")).toBeInTheDocument();
    // The empty state's own title is gone — this is a phase SWITCH, not an addition.
    expect(
      screen.queryByText("Elegí un proyecto para empezar")
    ).not.toBeInTheDocument();
    // The composer reflects the pending phase (mirrors ChatPanel's own isPending wiring).
    expect(screen.getByRole("textbox")).toBeDisabled();
  });

  it("test_submitting_the_composer_also_switches_to_the_loading_state", async () => {
    // Triangulation: the phase switch must be reachable from BOTH entry points
    // (chip click and composer submit), not hardcoded to only one of them.
    const user = userEvent.setup();
    render(<ProjectAssistantPanel />);

    await user.type(
      screen.getByRole("textbox"),
      "¿Qué dice el contrato sobre el alcance de Solo Localización?"
    );
    await user.click(screen.getByRole("button", { name: "Enviar" }));

    expect(
      screen.getByText(
        "¿Qué dice el contrato sobre el alcance de Solo Localización?"
      )
    ).toBeInTheDocument();
    expect(screen.getByText("Procesando...")).toBeInTheDocument();
  });

  it("test_initial_phase_error_renders_a_generic_alert", () => {
    render(<ProjectAssistantPanel initialPhase="error" />);

    expect(screen.getByRole("alert")).toBeInTheDocument();
    expect(
      screen.queryByText("Elegí un proyecto para empezar")
    ).not.toBeInTheDocument();
  });

  it("test_initial_phase_answered_renders_the_answer_block_with_the_initial_question", () => {
    render(
      <ProjectAssistantPanel
        initialPhase="answered"
        initialQuestion="¿Cómo está el proyecto Ripio?"
      />
    );

    expect(
      screen.getByText("¿Cómo está el proyecto Ripio?")
    ).toBeInTheDocument();
    expect(
      screen.getByRole("button", { name: "Fundamentado en 1 fuente" })
    ).toBeInTheDocument();
    // Phase switch, not an addition — the empty state's own title is gone.
    expect(
      screen.queryByText("Elegí un proyecto para empezar")
    ).not.toBeInTheDocument();
  });

  it("test_clicking_the_sources_button_in_answered_phase_opens_the_sources_drawer", async () => {
    const user = userEvent.setup();
    render(<ProjectAssistantPanel initialPhase="answered" />);

    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();

    await user.click(
      screen.getByRole("button", { name: "Fundamentado en 1 fuente" })
    );

    const dialog = await screen.findByRole("dialog");
    expect(dialog).toBeInTheDocument();
    expect(screen.getByText("Fuentes")).toBeInTheDocument();
  });
});
