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

  // -------------------------------------------------------------------------
  // RESI-001 — a failed history/scope fetch is a THIRD state, distinct from both
  // "still resolving" (loading) and "resolved to nothing" (empty). Before this,
  // `isHistoryLoading` flipping false on a FAILED fetch (not just a successful
  // one) fell through to "empty" — indistinguishable from a genuinely new
  // conversation, and `ChatPanel` reads `resolvedConversationRow` as `undefined`
  // in both cases, defaulting `effectiveScopeKind` to "general" with no signal.
  // -------------------------------------------------------------------------

  it("test_derives_error_when_history_fetch_failed_and_no_history_yet", () => {
    expect(
      deriveQueryPhase({
        historyLength: 0,
        isPending: false,
        isHistoryLoading: false,
        isHistoryError: true,
      })
    ).toBe("error");
  });

  it("test_answered_wins_over_error_when_history_already_has_content", () => {
    // A REFETCH failing after an earlier successful load must not hide
    // history TanStack already delivered — only the "nothing resolved yet"
    // case becomes "error".
    expect(
      deriveQueryPhase({
        historyLength: 3,
        isPending: false,
        isHistoryLoading: false,
        isHistoryError: true,
      })
    ).toBe("answered");
  });

  it("test_loading_wins_over_error_when_both_are_true", () => {
    expect(
      deriveQueryPhase({
        historyLength: 0,
        isPending: false,
        isHistoryLoading: true,
        isHistoryError: true,
      })
    ).toBe("loading");
  });

  it("test_processing_wins_over_error_when_pending_is_true", () => {
    expect(
      deriveQueryPhase({
        historyLength: 0,
        isPending: true,
        isHistoryLoading: false,
        isHistoryError: true,
      })
    ).toBe("processing");
  });

  it("test_error_defaults_to_falsy_for_pre_existing_callers", () => {
    // No pre-existing caller passes `isHistoryError` — it must default to a
    // no-op, same guarantee `isHistoryLoading` already had when it was added.
    expect(
      deriveQueryPhase({ historyLength: 0, isPending: false })
    ).toBe("empty");
  });
});
