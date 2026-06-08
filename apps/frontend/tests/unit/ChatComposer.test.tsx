/**
 * ChatComposer.test.tsx — Strict TDD
 *
 * Tests:
 *   test_typing_and_submit_calls_onSubmit_with_trimmed_value_and_clears_input
 *   test_submit_empty_or_whitespace_is_noop
 *   test_submit_is_disabled_while_isPending
 *   test_disabled_prop_disables_submit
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

  it("test_submit_control_is_disabled_while_isPending", () => {
    const onSubmit = vi.fn();
    render(<ChatComposer isPending={true} onSubmit={onSubmit} />);

    const submitBtn = screen.getByRole("button", { name: /enviar/i });
    expect(submitBtn).toBeDisabled();
  });

  it("test_submit_control_is_enabled_when_not_pending", () => {
    const onSubmit = vi.fn();
    render(<ChatComposer isPending={false} onSubmit={onSubmit} />);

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
});
