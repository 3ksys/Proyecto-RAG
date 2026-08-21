/**
 * queryPhase.test.ts — Strict TDD (RED first). Fase 4 (WU-5).
 *
 * `deriveQueryPhase` is a pure function: the transcript's phase (`empty | processing |
 * answered`) is DERIVED from state that already exists (`history.length`, `isPending`),
 * never stored on its own. See design.md Decision 3.
 *
 * Precedence: `processing` wins over `answered` — while a follow-up question is pending,
 * the transcript already has history AND `isPending === true`; the phase must still read
 * as `processing`, not `answered`, so exactly one `Spinner` renders and no stale
 * "answered" UI shows during the second (or later) round-trip.
 */

import { describe, it, expect } from "vitest";
import { deriveQueryPhase } from "@/lib/chat/queryPhase";

describe("deriveQueryPhase", () => {
  it("test_derives_empty_when_no_history_and_not_pending", () => {
    expect(
      deriveQueryPhase({ historyLength: 0, isPending: false })
    ).toBe("empty");
  });

  it("test_derives_processing_when_pending_with_no_history_yet", () => {
    expect(
      deriveQueryPhase({ historyLength: 0, isPending: true })
    ).toBe("processing");
  });

  it("test_derives_answered_when_history_exists_and_not_pending", () => {
    expect(
      deriveQueryPhase({ historyLength: 3, isPending: false })
    ).toBe("answered");
  });

  it("test_processing_wins_over_answered_when_both_history_and_pending_are_true", () => {
    expect(
      deriveQueryPhase({ historyLength: 3, isPending: true })
    ).toBe("processing");
  });

  // figma-conversation-domain, slice b, task 1.3 — history-loading-phase-suppresses-empty-state
  it("test_history_loading_phase_suppresses_empty_state", () => {
    expect(
      deriveQueryPhase({
        historyLength: 0,
        isPending: false,
        isHistoryLoading: true,
      })
    ).toBe("loading");
  });

  it("test_at_most_one_role_status_element_while_pending", () => {
    // Re-verified for "loading": historyLength irrelevant, isPending false,
    // isHistoryLoading true must still resolve to a single-status phase.
    expect(
      deriveQueryPhase({
        historyLength: 0,
        isPending: false,
        isHistoryLoading: true,
      })
    ).toBe("loading");
    expect(
      deriveQueryPhase({
        historyLength: 3,
        isPending: false,
        isHistoryLoading: false,
      })
    ).toBe("answered");
  });
});
