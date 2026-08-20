/**
 * IconTooltipButton.test.tsx — Strict TDD RED tests (Fase 2 / WU-3).
 *
 * Pure molecule: {description, icon, onClick, pressed?, className?}.
 *
 * The accessible NAME and the tooltip DESCRIPTION are two separate mechanisms
 * (design.md Decision 5): `aria-label={description}` on the trigger button
 * gives it a permanent accessible name, independent of whether the Radix
 * tooltip is mounted. Radix only wires `aria-describedby` while `open` is
 * true (verified against the installed package) — relying on that alone would
 * leave a 20x20 icon-only control nameless to a screen reader whenever the
 * tooltip is closed, which is most of the time. `TooltipProvider` is mounted
 * INSIDE this component (own subtree), not hoisted to `(app)/layout.tsx`.
 *
 * Tests:
 *   test_button_has_an_accessible_name_from_description_with_no_external_provider
 *   test_accessible_name_exists_before_any_focus_or_hover
 *   test_clicking_the_button_calls_onClick
 *   test_pressed_true_sets_aria_pressed_true
 *   test_pressed_omitted_does_not_render_aria_pressed_at_all
 *   test_keyboard_focus_shows_the_visual_tooltip_with_the_same_copy
 *   test_escape_closes_the_visual_tooltip_without_removing_the_accessible_name
 */

import { describe, it, expect, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { ThumbsUp } from "lucide-react";

import { IconTooltipButton } from "@/components/molecules/IconTooltipButton";

const DESCRIPTION = "Marcar como útil";

describe("IconTooltipButton — pure molecule", () => {
  it("test_button_has_an_accessible_name_from_description_with_no_external_provider", () => {
    render(
      <IconTooltipButton description={DESCRIPTION} icon={<ThumbsUp aria-hidden />} />
    );
    expect(
      screen.getByRole("button", { name: DESCRIPTION })
    ).toBeInTheDocument();
  });

  it("test_accessible_name_exists_before_any_focus_or_hover", () => {
    render(
      <IconTooltipButton description={DESCRIPTION} icon={<ThumbsUp aria-hidden />} />
    );
    const button = screen.getByRole("button", { name: DESCRIPTION });
    expect(button).toHaveAccessibleName(DESCRIPTION);
    expect(screen.queryByRole("tooltip")).not.toBeInTheDocument();
  });

  it("test_clicking_the_button_calls_onClick", async () => {
    const user = userEvent.setup();
    const onClick = vi.fn();
    render(
      <IconTooltipButton
        description={DESCRIPTION}
        icon={<ThumbsUp aria-hidden />}
        onClick={onClick}
      />
    );

    await user.click(screen.getByRole("button", { name: DESCRIPTION }));

    expect(onClick).toHaveBeenCalledOnce();
  });

  it("test_pressed_true_sets_aria_pressed_true", () => {
    render(
      <IconTooltipButton
        description={DESCRIPTION}
        icon={<ThumbsUp aria-hidden />}
        pressed
      />
    );
    expect(screen.getByRole("button", { name: DESCRIPTION })).toHaveAttribute(
      "aria-pressed",
      "true"
    );
  });

  it("test_pressed_omitted_does_not_render_aria_pressed_at_all", () => {
    render(
      <IconTooltipButton description={DESCRIPTION} icon={<ThumbsUp aria-hidden />} />
    );
    expect(
      screen.getByRole("button", { name: DESCRIPTION })
    ).not.toHaveAttribute("aria-pressed");
  });

  it("test_keyboard_focus_shows_the_visual_tooltip_with_the_same_copy", async () => {
    const user = userEvent.setup();
    render(
      <IconTooltipButton description={DESCRIPTION} icon={<ThumbsUp aria-hidden />} />
    );

    await user.tab();

    expect(await screen.findByRole("tooltip")).toHaveTextContent(DESCRIPTION);
  });

  it("test_escape_closes_the_visual_tooltip_without_removing_the_accessible_name", async () => {
    const user = userEvent.setup();
    render(
      <IconTooltipButton description={DESCRIPTION} icon={<ThumbsUp aria-hidden />} />
    );

    await user.tab();
    expect(await screen.findByRole("tooltip")).toBeInTheDocument();

    await user.keyboard("{Escape}");

    expect(screen.queryByRole("tooltip")).not.toBeInTheDocument();
    expect(
      screen.getByRole("button", { name: DESCRIPTION })
    ).toBeInTheDocument();
  });
});
