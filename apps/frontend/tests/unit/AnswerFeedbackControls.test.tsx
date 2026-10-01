/**
 * AnswerFeedbackControls.test.tsx — Strict TDD RED tests (Fase 3 / WU-4).
 *
 * Pure, controlled molecule: `{ confidence, usage, value, onVote }`. Renders
 * thumb-up / thumb-down (`IconTooltipButton`, permanent `aria-label` +
 * `Plain Tooltip`) and an info (ⓘ) control whose tooltip re-presents
 * `ConfidenceBadge` + `UsageBadge` verbatim (design.md Decision 6) — no new
 * data, no fetch. Copy verbatim from `reference/figma-context.md`:
 *   thumb up   -> "Marcar como útil"           (1873:18807)
 *   thumb down -> "Marcar como no relevante"   (1873:18811)
 * The ⓘ accessible name is the interim "Confianza y consumo" (design.md
 * Decision 6) — the spec only requires it to be non-empty, since the actual
 * captured string for `1873:18809` is a duplicate of the fragmento tooltip
 * (Open Assumption / Supuesto C, not resolved by this batch).
 *
 * Feedback is visual-only in this batch (design.md Decision 7): `onVote` is
 * the only side effect of a click. No HTTP client is ever invoked.
 *
 * Spec requirements:
 *   feedback-icon-controls-have-a-permanent-accessible-description
 *   feedback-confirmation-is-an-announced-live-region-not-a-tooltip
 *
 * Tests:
 *   test_thumb_controls_have_accessible_name_when_tooltip_closed
 *   test_info_control_has_a_non_empty_accessible_name_when_tooltip_closed
 *   test_thumb_up_focus_shows_visual_tooltip_with_captured_copy
 *   test_plain_tooltip_closes_on_escape
 *   test_info_tooltip_content_matches_confidence_and_usage_badge_data_no_fetch
 *   test_thumb_click_shows_role_status_confirmation_with_captured_copy
 *   test_thumb_click_makes_no_network_request
 *
 * Plus one invariant test (design.md establishes EXACTLY ONE `role="status"`
 * per phase — `ChatPanel.test.tsx:118`'s `getByRole("status")` throws on
 * multiple matches; the processing Spinner (Fase 7, out of this WU's scope)
 * and this confirmation must never both be live at once):
 *   test_at_most_one_role_status_element_regardless_of_which_thumb_was_voted
 *
 * Fase 7 (WU-7b) additive prop — `suppressConfirmation?` (real defect this batch
 * found and fixed, not anticipated by `tasks.md`'s literal wording): once `ChatPanel`
 * wires BOTH this molecule AND the transcript's processing Spinner, the invariant
 * above (at most one `role="status"`) is no longer guaranteed by construction. An
 * EARLIER message's persisted "Gracias..." confirmation (Decisión 7: it never
 * auto-dismisses) and a NEW question's processing Spinner (gated only on
 * `queryPhase === "processing"`) can legitimately coexist once feedback is wired into
 * `ChatPanel` — they live in unrelated parts of the tree and nothing previously
 * prevented it. `ChatPanel` passes `suppressConfirmation={queryPhase === "processing"}`
 * for every message so the confirmation hides itself for that one window; the
 * thumbs/info controls stay interactive. See `ChatPanel.test.tsx`'s integration test
 * for the end-to-end proof.
 *   test_suppress_confirmation_hides_role_status_even_when_voted
 */

import * as React from "react";
import { describe, it, expect, vi, afterEach } from "vitest";
import { render, screen, cleanup } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

import { AnswerFeedbackControls } from "@/components/molecules/AnswerFeedbackControls";
import type { QueryUsage } from "@/types/api";

const USAGE: QueryUsage = {
  input_tokens: 2854,
  output_tokens: 490,
  total_tokens: 3344,
  cost_usd: 0.0053,
  model: "us.anthropic.claude-haiku-4-5-20251001-v1:0",
};

/** Controlled-component harness — mirrors how ChatPanel (Fase 7) will own `value`. */
function Harness({
  confidence = 0.99,
  usage = USAGE,
  suppressConfirmation,
}: {
  confidence?: number | null;
  usage?: QueryUsage | null;
  suppressConfirmation?: boolean;
}) {
  const [value, setValue] = React.useState<"up" | "down" | null>(null);
  return (
    <AnswerFeedbackControls
      confidence={confidence}
      usage={usage}
      value={value}
      onVote={setValue}
      suppressConfirmation={suppressConfirmation}
    />
  );
}

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
});

describe("AnswerFeedbackControls — pure molecule", () => {
  it("test_thumb_controls_have_accessible_name_when_tooltip_closed", () => {
    render(<Harness />);

    expect(
      screen.getByRole("button", { name: "Marcar como útil" })
    ).toBeInTheDocument();
    expect(
      screen.getByRole("button", { name: "Marcar como no relevante" })
    ).toBeInTheDocument();
    expect(screen.queryByRole("tooltip")).not.toBeInTheDocument();
  });

  it("test_info_control_has_a_non_empty_accessible_name_when_tooltip_closed", () => {
    render(<Harness />);

    const buttons = screen.getAllByRole("button");
    // thumb-up, thumb-down, info — in that order (see AnswerFeedbackControls).
    const infoButton = buttons[2];
    expect(infoButton.getAttribute("aria-label")).toBeTruthy();
    expect(screen.queryByRole("tooltip")).not.toBeInTheDocument();
  });

  it("test_thumb_up_focus_shows_visual_tooltip_with_captured_copy", async () => {
    const user = userEvent.setup();
    render(<Harness />);

    await user.tab();

    expect(await screen.findByRole("tooltip")).toHaveTextContent(
      "Marcar como útil"
    );
  });

  it("test_plain_tooltip_closes_on_escape", async () => {
    const user = userEvent.setup();
    render(<Harness />);

    await user.tab();
    expect(await screen.findByRole("tooltip")).toBeInTheDocument();

    await user.keyboard("{Escape}");

    expect(screen.queryByRole("tooltip")).not.toBeInTheDocument();
  });

  it("test_info_tooltip_content_matches_confidence_and_usage_badge_data_no_fetch", async () => {
    const fetchSpy = vi.spyOn(globalThis, "fetch");
    const user = userEvent.setup();
    render(<Harness confidence={0.99} usage={USAGE} />);

    await user.tab(); // thumb up
    await user.tab(); // thumb down
    await user.tab(); // info

    const tooltip = await screen.findByRole("tooltip");
    expect(tooltip).toHaveTextContent(/0\.99/);
    expect(tooltip).toHaveTextContent(/3344 tokens/);
    expect(tooltip).toHaveTextContent(/entrada 2854/);
    expect(tooltip).toHaveTextContent(/salida 490/);
    expect(tooltip).toHaveTextContent(/0\.0053/);
    expect(tooltip).toHaveTextContent(USAGE.model as string);
    expect(fetchSpy).not.toHaveBeenCalled();
  });

  it("test_thumb_click_shows_role_status_confirmation_with_captured_copy", async () => {
    const user = userEvent.setup();
    render(<Harness />);

    await user.click(
      screen.getByRole("button", { name: "Marcar como útil" })
    );

    expect(screen.getByRole("status")).toHaveTextContent(
      "Gracias, tu feedback nos ayuda a mejorar las respuestas"
    );
  });

  it("test_thumb_click_makes_no_network_request", async () => {
    const fetchSpy = vi.spyOn(globalThis, "fetch");
    const user = userEvent.setup();
    render(<Harness />);

    await user.click(
      screen.getByRole("button", { name: "Marcar como no relevante" })
    );

    expect(fetchSpy).not.toHaveBeenCalled();
  });

  it("test_at_most_one_role_status_element_regardless_of_which_thumb_was_voted", async () => {
    const user = userEvent.setup();
    render(<Harness />);

    await user.click(
      screen.getByRole("button", { name: "Marcar como útil" })
    );
    expect(screen.getAllByRole("status")).toHaveLength(1);

    // Changing the vote (up -> down) MUST NOT stack a second confirmation —
    // `value` is a single "up" | "down" | null union, never both at once.
    await user.click(
      screen.getByRole("button", { name: "Marcar como no relevante" })
    );
    expect(screen.getAllByRole("status")).toHaveLength(1);
  });

  it("test_suppress_confirmation_hides_role_status_even_when_voted", async () => {
    const user = userEvent.setup();
    render(<Harness suppressConfirmation />);

    await user.click(
      screen.getByRole("button", { name: "Marcar como útil" })
    );

    // The confirmation is suppressed, but the thumb itself stays interactive/pressed.
    expect(screen.queryByRole("status")).not.toBeInTheDocument();
    expect(
      screen.getByRole("button", { name: "Marcar como útil" })
    ).toHaveAttribute("aria-pressed", "true");
  });

  it("test_suppress_confirmation_omitted_or_false_keeps_existing_behaviour", async () => {
    const user = userEvent.setup();
    render(<Harness suppressConfirmation={false} />);

    await user.click(
      screen.getByRole("button", { name: "Marcar como útil" })
    );
    expect(screen.getByRole("status")).toBeInTheDocument();
  });

  // rebrand-tekiio-ui, chat-query §chat-contrato-visual-del-rebrand: "Los controles de
  // feedback MUST ser íconos de 20 separados 16".
  it("test_feedback_controls_are_20px_icons_16_apart", () => {
    render(
      <AnswerFeedbackControls confidence={0.8} usage={null} value={null} onVote={vi.fn()} />
    );
    const row = screen.getByTestId("feedback-row");
    expect(row).toHaveClass("gap-4");
    const icons = row.querySelectorAll("svg");
    expect(icons).toHaveLength(3);
    icons.forEach((icon) => expect(icon).toHaveClass("h-5", "w-5"));
  });
});
