/**
 * FeedbackConfirmation.test.tsx — Strict TDD RED tests (Fase 3 / WU-4).
 *
 * `1873:18815` ("toast feedback") is NOT a toast/snackbar despite the frame
 * name, and it is NOT a `Plain Tooltip` either even though its inner instance
 * is called "Rich Tooltip": it fires AFTER the thumb click (not on
 * hover/focus of the thumb) and MUST stay visible regardless of focus — a
 * `role="status"` live region, not a Radix tooltip. Visual: `bg-accent` /
 * `text-accent-foreground` (existing tokens, zero new dependency).
 *
 * Spec requirement: feedback-confirmation-is-an-announced-live-region-not-a-tooltip
 * Design: design.md Decision 7
 *
 * Tests:
 *   test_renders_role_status_with_the_captured_copy
 *   test_feedback_confirmation_persists_after_blur_unlike_a_tooltip
 */

import { describe, it, expect } from "vitest";
import { render, screen } from "@testing-library/react";

import { FeedbackConfirmation } from "@/components/molecules/FeedbackConfirmation";

describe("FeedbackConfirmation — pure molecule", () => {
  it("test_renders_role_status_with_the_captured_copy", () => {
    render(<FeedbackConfirmation />);

    expect(screen.getByRole("status")).toHaveTextContent(
      "Gracias, tu feedback nos ayuda a mejorar las respuestas"
    );
  });

  it("test_feedback_confirmation_persists_after_blur_unlike_a_tooltip", () => {
    render(
      <>
        <button type="button">otro control</button>
        <FeedbackConfirmation />
      </>
    );
    const otherControl = screen.getByRole("button", { name: "otro control" });

    // A Radix Plain Tooltip closes its trigger's tooltip on blur
    // (TooltipTrigger's onBlur calls context.onClose — verified in
    // tooltip.test.tsx). FeedbackConfirmation is not wired to ANY
    // focus/blur event of any control: it stays mounted as long as its
    // parent (AnswerFeedbackControls/ChatPanel) keeps rendering it.
    otherControl.focus();
    expect(otherControl).toHaveFocus();
    otherControl.blur();

    expect(screen.getByRole("status")).toBeInTheDocument();
  });
});
