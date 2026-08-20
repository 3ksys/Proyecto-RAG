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

export type QueryPhase = "empty" | "processing" | "answered";

export interface DeriveQueryPhaseInput {
  historyLength: number;
  isPending: boolean;
}

export function deriveQueryPhase({
  historyLength,
  isPending,
}: DeriveQueryPhaseInput): QueryPhase {
  if (isPending) return "processing";
  if (historyLength > 0) return "answered";
  return "empty";
}
