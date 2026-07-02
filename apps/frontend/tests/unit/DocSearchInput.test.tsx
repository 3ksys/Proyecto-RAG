/**
 * DocSearchInput.test.tsx — Strict TDD RED tests (T3-05).
 *
 * Pure molecule: controlled text input, onChange handler.
 *
 * Tests:
 *   test_renders_input_with_placeholder
 *   test_calls_onChange_on_user_input
 *   test_reflects_value_prop
 *   test_controlled_empty_string_renders_empty_input
 */

import { describe, it, expect, vi } from "vitest";
import { render, screen, fireEvent } from "@testing-library/react";
import React from "react";

// Import will fail (RED) until DocSearchInput is implemented
import { DocSearchInput } from "@/components/molecules/DocSearchInput";

describe("DocSearchInput — pure molecule", () => {
  it("test_renders_input_with_placeholder", () => {
    render(<DocSearchInput value="" onChange={vi.fn()} />);
    const input = screen.getByRole("textbox");
    expect(input).toBeInTheDocument();
    // Should have a placeholder related to searching
    expect(input).toHaveAttribute("placeholder");
    const placeholder = input.getAttribute("placeholder") ?? "";
    expect(placeholder.length).toBeGreaterThan(0);
  });

  it("test_calls_onChange_on_user_input", () => {
    const onChange = vi.fn();
    render(<DocSearchInput value="" onChange={onChange} />);
    const input = screen.getByRole("textbox");
    fireEvent.change(input, { target: { value: "BRD" } });
    expect(onChange).toHaveBeenCalledOnce();
    expect(onChange).toHaveBeenCalledWith("BRD");
  });

  it("test_reflects_value_prop", () => {
    render(<DocSearchInput value="hello" onChange={vi.fn()} />);
    const input = screen.getByRole("textbox") as HTMLInputElement;
    expect(input.value).toBe("hello");
  });

  it("test_controlled_empty_string_renders_empty_input", () => {
    render(<DocSearchInput value="" onChange={vi.fn()} />);
    const input = screen.getByRole("textbox") as HTMLInputElement;
    expect(input.value).toBe("");
  });
});
