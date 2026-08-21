/**
 * ChatComposer.test.tsx — Strict TDD
 *
 * Tests:
 *   test_typing_and_submit_calls_onSubmit_with_trimmed_value_and_clears_input
 *   test_submit_empty_or_whitespace_is_noop
 *   test_submit_is_disabled_while_isPending
 *   test_disabled_prop_disables_submit
 *   test_chat_composer_question_input_renders_via_textfield_primitive
 *   test_submit_control_is_disabled_when_question_is_empty
 *   test_submit_control_is_enabled_once_question_has_content
 *   test_new_chat_button_deviation_is_documented_with_todo_2b
 *
 * Fase 4 (WU-5): adopts `TextField` (spec chat-composer-adopts-textfield-primitive),
 * disables submit while the question is empty (spec
 * composer-submit-disabled-while-question-is-empty), and documents "＋ Nuevo chat" as a
 * transitional deviation (spec new-chat-button-retained-as-documented-transitional-deviation).
 */

import { readFileSync } from "fs";
import { resolve } from "path";
import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import React from "react";

import { ChatComposer } from "@/components/organisms/ChatComposer";

describe("ChatComposer", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("test_typing_and_submit_calls_onSubmit_with_trimmed_value_and_clears_input", async () => {
    const user = userEvent.setup();
    const onSubmit = vi.fn();

    render(<ChatComposer isPending={false} onSubmit={onSubmit} />);

    const input = screen.getByRole("textbox", { name: /pregunta/i });

    // Type a question with surrounding whitespace
    await user.type(input, "  ¿qué es un acorde?  ");
    const submitBtn = screen.getByRole("button", { name: /enviar/i });
    await user.click(submitBtn);

    // onSubmit called once with the TRIMMED value
    expect(onSubmit).toHaveBeenCalledOnce();
    expect(onSubmit).toHaveBeenCalledWith("¿qué es un acorde?");

    // Input must be cleared after submit
    expect(input).toHaveValue("");
  });

  it("test_submit_empty_input_is_noop", async () => {
    const user = userEvent.setup();
    const onSubmit = vi.fn();

    render(<ChatComposer isPending={false} onSubmit={onSubmit} />);

    const submitBtn = screen.getByRole("button", { name: /enviar/i });
    await user.click(submitBtn);

    // onSubmit must NOT be called when input is empty
    expect(onSubmit).not.toHaveBeenCalled();
  });

  it("test_submit_whitespace_only_is_noop", async () => {
    const user = userEvent.setup();
    const onSubmit = vi.fn();

    render(<ChatComposer isPending={false} onSubmit={onSubmit} />);

    const input = screen.getByRole("textbox", { name: /pregunta/i });
    await user.type(input, "   ");
    const submitBtn = screen.getByRole("button", { name: /enviar/i });
    await user.click(submitBtn);

    // Whitespace-only must be treated as empty — onSubmit NOT called
    expect(onSubmit).not.toHaveBeenCalled();
  });

  it("test_submit_control_is_disabled_while_isPending", () => {
    const onSubmit = vi.fn();
    render(<ChatComposer isPending={true} onSubmit={onSubmit} />);

    const submitBtn = screen.getByRole("button", { name: /enviar/i });
    expect(submitBtn).toBeDisabled();
  });

  it("test_submit_control_is_enabled_when_not_pending", async () => {
    const user = userEvent.setup();
    const onSubmit = vi.fn();
    render(<ChatComposer isPending={false} onSubmit={onSubmit} />);

    // A composer with an empty question is ALSO disabled now (spec
    // composer-submit-disabled-while-question-is-empty) — type non-empty content first so
    // this test isolates the `isPending` condition it was written to cover.
    const input = screen.getByRole("textbox", { name: /pregunta/i });
    await user.type(input, "una pregunta");

    const submitBtn = screen.getByRole("button", { name: /enviar/i });
    expect(submitBtn).not.toBeDisabled();
  });

  it("test_disabled_prop_prevents_submit", async () => {
    const user = userEvent.setup();
    const onSubmit = vi.fn();

    render(<ChatComposer isPending={false} disabled={true} onSubmit={onSubmit} />);

    const input = screen.getByRole("textbox", { name: /pregunta/i });
    await user.type(input, "question here");
    const submitBtn = screen.getByRole("button", { name: /enviar/i });

    // Button should be disabled when disabled=true
    expect(submitBtn).toBeDisabled();
    await user.click(submitBtn);
    expect(onSubmit).not.toHaveBeenCalled();
  });

  // Scenario: el input del composer se produce vía TextField
  // _Verificación vitest:_ test_chat_composer_question_input_renders_via_textfield_primitive
  it("test_chat_composer_question_input_renders_via_textfield_primitive", () => {
    render(<ChatComposer isPending={false} onSubmit={vi.fn()} />);

    const input = screen.getByRole("textbox", {
      name: /pregunta/i,
    }) as HTMLInputElement;
    // TextField's label carries the accessible name via htmlFor — a hand-rolled
    // aria-label-only <input> would not produce a <label for="..."> association.
    const label = input.labels?.[0];
    expect(label).toBeDefined();
    expect(label?.textContent).toBe("Pregunta");
  });

  // Scenario: el envío está deshabilitado con la pregunta vacía o solo espacios
  // _Verificación vitest:_ test_submit_control_is_disabled_when_question_is_empty
  it("test_submit_control_is_disabled_when_question_is_empty", () => {
    render(<ChatComposer isPending={false} onSubmit={vi.fn()} />);

    const submitBtn = screen.getByRole("button", { name: /enviar/i });
    expect(submitBtn).toBeDisabled();
  });

  it("test_submit_control_is_disabled_when_question_is_only_whitespace", async () => {
    const user = userEvent.setup();
    render(<ChatComposer isPending={false} onSubmit={vi.fn()} />);

    const input = screen.getByRole("textbox", { name: /pregunta/i });
    await user.type(input, "   ");

    const submitBtn = screen.getByRole("button", { name: /enviar/i });
    expect(submitBtn).toBeDisabled();
  });

  // Scenario: el envío se habilita al escribir contenido no vacío
  // _Verificación vitest:_ test_submit_control_is_enabled_once_question_has_content
  it("test_submit_control_is_enabled_once_question_has_content", async () => {
    const user = userEvent.setup();
    render(<ChatComposer isPending={false} onSubmit={vi.fn()} />);

    const input = screen.getByRole("textbox", { name: /pregunta/i });
    const submitBtn = screen.getByRole("button", { name: /enviar/i });
    expect(submitBtn).toBeDisabled();

    await user.type(input, "a");
    expect(submitBtn).not.toBeDisabled();
  });

  // Spec: new-chat-button-detaches-conversation-transitional-deviation
  // (renamed from new-chat-button-retained-as-documented-transitional-deviation)
  // _Verificación vitest:_ test_new_chat_button_placement_deviation_reanchored_to_slice_a
  it("test_new_chat_button_placement_deviation_reanchored_to_slice_a", () => {
    const source = readFileSync(
      resolve(__dirname, "..", "..", "components", "organisms", "ChatComposer.tsx"),
      "utf-8"
    );

    // The TODO(#2b) item closed with this slice (handleNewChat now detaches the
    // conversation instead of only clearing local state) — it MUST NOT remain.
    expect(source).not.toMatch(/TODO\(#2b\)/);
    // The placement deviation (button stays in the composer, not a sidebar) is
    // re-declared with an explicit pointer to slice (a) as its replacement.
    expect(source).toMatch(/slice \(a\)/);
  });

  it("does not render a Spinner inside the submit button while pending — it moved to ChatPanel's transcript", () => {
    render(<ChatComposer isPending={true} onSubmit={vi.fn()} />);

    // Spec spinner-durante-loading: at most one role="status" in the DOM while pending;
    // ChatComposer no longer owns one — ChatPanel's "Procesando" row does.
    expect(screen.queryByRole("status")).not.toBeInTheDocument();
  });
});
