/**
 * switch.test.tsx — Strict TDD (RED first).
 *
 * `components/ui/switch.tsx` is a NEW hand-rolled primitive (ledger D.3) — see that
 * file's own docstring for why no Radix dependency was added.
 */

import { describe, it, expect, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { Switch } from "@/components/ui/switch";

describe("Switch", () => {
  it("test_switch_renders_unchecked_with_aria_checked_false_and_input_fill", () => {
    render(<Switch checked={false} onCheckedChange={vi.fn()} aria-label="Activo" />);

    const control = screen.getByRole("switch", { name: "Activo" });
    expect(control).toHaveAttribute("aria-checked", "false");
    expect(control.className).toContain("bg-input");
  });

  it("test_switch_renders_checked_with_aria_checked_true_and_primary_fill", () => {
    render(<Switch checked onCheckedChange={vi.fn()} aria-label="Activo" />);

    const control = screen.getByRole("switch", { name: "Activo" });
    expect(control).toHaveAttribute("aria-checked", "true");
    expect(control.className).toContain("bg-primary");
  });

  it("test_switch_calls_on_checked_change_with_the_next_state_on_click", async () => {
    const user = userEvent.setup();
    const onCheckedChange = vi.fn();
    render(<Switch checked={false} onCheckedChange={onCheckedChange} aria-label="Activo" />);

    await user.click(screen.getByRole("switch", { name: "Activo" }));

    expect(onCheckedChange).toHaveBeenCalledWith(true);
  });

  it("test_switch_toggling_an_already_checked_switch_calls_with_false", async () => {
    const user = userEvent.setup();
    const onCheckedChange = vi.fn();
    render(<Switch checked onCheckedChange={onCheckedChange} aria-label="Activo" />);

    await user.click(screen.getByRole("switch", { name: "Activo" }));

    expect(onCheckedChange).toHaveBeenCalledWith(false);
  });

  it("test_switch_disabled_never_calls_on_checked_change_and_is_marked_disabled", async () => {
    const user = userEvent.setup();
    const onCheckedChange = vi.fn();
    render(
      <Switch checked={false} onCheckedChange={onCheckedChange} disabled aria-label="Activo" />
    );

    const control = screen.getByRole("switch", { name: "Activo" });
    expect(control).toBeDisabled();
    await user.click(control);

    expect(onCheckedChange).not.toHaveBeenCalled();
  });

  it("test_switch_accepts_and_merges_a_custom_class_name", () => {
    render(
      <Switch
        checked={false}
        onCheckedChange={vi.fn()}
        aria-label="Activo"
        className="custom-marker"
      />
    );

    expect(screen.getByRole("switch", { name: "Activo" }).className).toContain("custom-marker");
  });

  it("test_switch_forwards_data_testid", () => {
    render(
      <Switch
        checked={false}
        onCheckedChange={vi.fn()}
        aria-label="Activo"
        data-testid="my-switch"
      />
    );

    expect(screen.getByTestId("my-switch")).toBeInTheDocument();
  });
});
