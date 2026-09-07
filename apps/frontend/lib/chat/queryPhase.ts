/**
 * queryPhase.ts — pure derivation of the transcript's query phase.
 *
 * Fase 4 (WU-5). The phase is DERIVED, never stored: `ChatPanel` already tracks
 * `history.length` and `isPending` (via `useQueryKnowledge`), so a phase state variable
 * would be a second source of truth for the same fact. See design.md Decision 3.
 *
 * `processing` wins over `answered` — while a follow-up question is pending, history is
 * already non-empty AND `isPending === true`; the phase must still read `processing` so
 * exactly one `role="status"` Spinner renders (never a stale "answered" state).
 *
 * Spec: spinner-durante-loading (invariant: at most one role="status" while isPending).
 */

export type QueryPhase = "empty" | "loading" | "processing" | "answered" | "error";

export interface DeriveQueryPhaseInput {
  historyLength: number;
  isPending: boolean;
  /**
   * True while the initial server-loaded history fetch is in flight
   * (figma-conversation-domain, slice b — history-loading-phase-suppresses-
   * empty-state). Optional so pre-existing callers that don't yet load
   * history from the server keep working unchanged.
   */
  isHistoryLoading?: boolean;
  /**
   * True when that SAME history/scope fetch has settled into an error (RESI-001).
   * A failure is a THIRD state, not a degenerate "empty": before this field
   * existed, `isHistoryLoading` flipping `false` on a FAILED request looked
   * identical to it flipping `false` on an EMPTY one, and both fell through to
   * "empty" — a phase that enables the composer and mounts `EmptyQueryState`'s
   * suggestion chips, which call `onSubmit` directly. Optional, defaulting to
   * falsy, so pre-existing callers keep their current behavior unchanged.
   *
   * Only wins when there is NO history yet (`historyLength === 0`) — a
   * REFETCH failing after an earlier successful load must not hide history
   * TanStack already delivered.
   */
  isHistoryError?: boolean;
}

export function deriveQueryPhase({
  historyLength,
  isPending,
  isHistoryLoading,
  isHistoryError,
}: DeriveQueryPhaseInput): QueryPhase {
  if (isHistoryLoading && !isPending) return "loading";
  if (isPending) return "processing";
  if (historyLength > 0) return "answered";
  if (isHistoryError) return "error";
  return "empty";
}
