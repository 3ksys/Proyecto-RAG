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
 *   test_chat_composer_does_not_render_new_chat_button
 *
 * Fase 4 (WU-5): adopts `TextField` (spec chat-composer-adopts-textfield-primitive),
 * disables submit while the question is empty (spec
 * composer-submit-disabled-while-question-is-empty).
 *
 * figma-conversation-chrome, slice a, unit 1 (chat-composer-drops-new-chat-button):
 * the "＋ Nuevo chat" control and its transitional deviation requirement are RETIRED
 * this slice — the sidebar's "Nueva consulta" action (unit 6/7,
 * sidebar-agente-de-soporte-variant-renders-conversation-list) is its replacement.
 * `test_chat_composer_does_not_render_new_chat_button` replaces the two tests that used
 * to pin the button's presence and its deviation comment.
 */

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

  // rebrand-tekiio-ui — chat-query §chat-contrato-visual-del-rebrand.
  // Scenario: el botón Enviar deshabilitado usa la state layer, no opacidad del botón entero
  it("test_disabled_send_button_uses_on_surface_state_layer", () => {
    render(<ChatComposer isPending={false} onSubmit={vi.fn()} />);
    const btn = screen.getByRole("button", { name: /enviar/i });
    expect(btn).toBeDisabled();
    expect(btn).toHaveTextContent("Enviar");
    // On Surface state layer at 10% as the fill, content at 38%; 102x48, radius 12.
    expect(btn).toHaveClass("bg-foreground/10", "text-foreground/38", "h-12", "w-[102px]", "rounded-xl");
    expect(btn).not.toHaveClass("bg-accent");
    // NOT the whole button faded: that would also fade the state layer itself.
    expect(btn.className).not.toMatch(/opacity-/);
  });

  it("test_enabled_send_button_uses_the_secondary_pair", async () => {
    const user = userEvent.setup();
    render(<ChatComposer isPending={false} onSubmit={vi.fn()} />);
    await user.type(screen.getByRole("textbox", { name: /pregunta/i }), "una pregunta");
    const btn = screen.getByRole("button", { name: /enviar/i });
    expect(btn).not.toBeDisabled();
    expect(btn).toHaveClass("bg-accent", "text-accent-foreground", "rounded-xl", "text-label-lg");
    expect(btn).not.toHaveClass("bg-foreground/10");
    expect(btn.className).not.toMatch(/\bbg-cta\b/);
  });

  it("test_composer_field_is_outlined_50_high_radius_4_with_placeholder_at_50", () => {
    render(<ChatComposer isPending={false} onSubmit={vi.fn()} />);
    const input = screen.getByRole("textbox", { name: /pregunta/i });
    expect(input).toHaveClass("h-[50px]", "rounded-sm", "border-input", "placeholder:text-foreground/50");
    // The primitive's own 28px radius must be REPLACED, not left next to the override.
    expect(input).not.toHaveClass("rounded-m3-xl");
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

  // Spec: chat-composer-drops-new-chat-button (ADDED, figma-conversation-chrome
  // slice a, unit 1). Retires the two tests that used to pin the button's presence
  // and its deviation comment (new-chat-button-detaches-conversation-transitional-
  // deviation, REMOVED this same slice — the sidebar's "Nueva consulta" control is
  // its replacement, sidebar-agente-de-soporte-variant-renders-conversation-list).
  //
  // GREEN note: `onNewChat`/`canClear` were passed explicitly for the RED run against
  // the pre-deletion component (the exact props that used to render the button), which
  // proved this assertion genuinely failed rather than passing vacuously by omission.
  // They are removed here now that ChatComposerProps no longer declares them.
  // _Verificación vitest:_ test_chat_composer_does_not_render_new_chat_button
  it("test_chat_composer_does_not_render_new_chat_button", () => {
    render(<ChatComposer isPending={false} onSubmit={vi.fn()} />);

    expect(screen.queryByText("＋ Nuevo chat")).not.toBeInTheDocument();
    expect(
      screen.queryByRole("button", { name: /nuevo chat/i })
    ).not.toBeInTheDocument();
  });

  it("does not render a Spinner inside the submit button while pending — it moved to ChatPanel's transcript", () => {
    render(<ChatComposer isPending={true} onSubmit={vi.fn()} />);

    // Spec spinner-durante-loading: at most one role="status" in the DOM while pending;
    // ChatComposer no longer owns one — ChatPanel's "Procesando" row does.
    expect(screen.queryByRole("status")).not.toBeInTheDocument();
  });
});
