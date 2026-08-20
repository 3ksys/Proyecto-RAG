/**
 * tooltip.test.tsx — Strict TDD RED tests (Fase 2 / WU-3).
 *
 * Radix wrapper (`components/ui/tooltip.tsx`), same shape as `hover-card.tsx`/
 * `sheet.tsx`. Verified against the INSTALLED `@radix-ui/react-tooltip` package
 * (not assumed): keyboard focus on the trigger opens the content immediately
 * (no hover delay — `onFocus` calls `context.onOpen()` unconditionally unless a
 * pointer-down is in progress), and `Escape` dismisses it via the trigger's
 * `DismissableLayer` (`onDismiss: onClose`), same mechanism already exercised by
 * `DeleteConfirmDialog.test.tsx`/`DuplicateNameDialog.test.tsx` for
 * `@radix-ui/react-dialog`. Tests assert observable behaviour only — no Radix
 * internals (design.md Decision 5).
 *
 * Tests:
 *   test_tooltip_content_not_in_dom_before_any_interaction
 *   test_keyboard_focus_on_trigger_opens_the_tooltip_content
 *   test_escape_closes_an_open_tooltip
 */

import { describe, it, expect } from "vitest";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

import {
  Tooltip,
  TooltipContent,
  TooltipProvider,
  TooltipTrigger,
} from "@/components/ui/tooltip";

function Harness() {
  return (
    <TooltipProvider>
      <Tooltip>
        <TooltipTrigger>Trigger</TooltipTrigger>
        <TooltipContent>Tooltip text</TooltipContent>
      </Tooltip>
    </TooltipProvider>
  );
}

describe("tooltip primitive (Radix @radix-ui/react-tooltip)", () => {
  it("test_tooltip_content_not_in_dom_before_any_interaction", () => {
    render(<Harness />);
    expect(screen.queryByRole("tooltip")).not.toBeInTheDocument();
  });

  it("test_keyboard_focus_on_trigger_opens_the_tooltip_content", async () => {
    const user = userEvent.setup();
    render(<Harness />);

    await user.tab();

    expect(await screen.findByRole("tooltip")).toHaveTextContent(
      "Tooltip text"
    );
  });

  it("test_escape_closes_an_open_tooltip", async () => {
    const user = userEvent.setup();
    render(<Harness />);

    await user.tab();
    expect(await screen.findByRole("tooltip")).toBeInTheDocument();

    await user.keyboard("{Escape}");

    expect(screen.queryByRole("tooltip")).not.toBeInTheDocument();
  });
});
