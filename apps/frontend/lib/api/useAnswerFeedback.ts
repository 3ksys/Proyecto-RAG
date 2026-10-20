/**
 * useAnswerFeedback.ts — persists a vote on an answer with
 * `PUT /conversations/{id}/messages/{mid}/feedback` (answer-feedback,
 * chat-query §use-answer-feedback-persiste-el-voto-desde-lib-api, design.md D6/D9).
 *
 * OPTIMISTIC, AND DERIVED — NEVER STORED. What the thumbs show for a turn is computed
 * on every render by `displayed(messageId, persisted)`:
 *   1. a PUT for that turn still in flight → its value (optimistic);
 *   2. the last PUT failed for that turn → the persisted value (the optimistic vote is
 *      withdrawn, and with it the confirmation);
 *   3. the last PUT succeeded for that turn → what the server answered;
 *   4. otherwise → `turn.feedback`, the persisted vote the detail carried.
 * The in-flight set comes from TanStack's mutation cache (`useMutationState`), so two
 * turns voted at once are both tracked, and `isVoting(messageId)` lets the panel
 * disable THAT turn's thumbs while its PUT travels (two votes of one turn can then
 * never land out of order).
 *
 * Chosen over a confirmed-only display because a vote is a small, idempotent write
 * whose failure is rare and fully reversible; waiting a round-trip to light a thumb
 * would read as a dead control. And chosen over an optimistic `useState` because a
 * state written from a PUT's resolution is exactly the async-after-unmount defect
 * this repo already paid for: here no callback writes component state at all.
 *
 * The ONLY side effect of a resolution is hook-level `onSettled`, which invalidates the
 * conversation detail (plus, on success, patches the cached turn so a reload-free
 * re-render already sees it). Hook-level, never per-call `mutate(vars, {...})`
 * callbacks: a second `mutate` drops the first one's. It runs after unmount too, and
 * only touches the query cache. A failed PUT's toast is read from `error` IN RENDER,
 * so an unmounted panel shows nothing.
 *
 * Body: `{value}` for up / down-without-comment / clear (`value: null`), and
 * `{value: "down", comment}` only for a down vote with a comment — `up` never carries
 * one (the server clears it). `localStorage` is never involved.
 */

import { useCallback } from "react";
import { useMutation, useMutationState, useQueryClient } from "@tanstack/react-query";
import { apiClient } from "@/lib/api/client";
import { conversationTurnsQueryKey } from "@/lib/api/useConversationTurns";
import type {
  AnswerFeedbackRequest,
  AnswerFeedbackResponse,
  AnswerFeedbackValue,
  ConversationDetail,
  TurnFeedback,
} from "@/types/api";

export interface FeedbackVote {
  messageId: string;
  value: AnswerFeedbackValue | null;
  /** Only meaningful with `value: "down"`; ignored otherwise. */
  comment?: string | null;
}

/** The server's limit on a comment (answer-feedback, D6). */
export const FEEDBACK_COMMENT_MAX_CHARS = 1000;

function answerFeedbackMutationKey(conversationId: string | null) {
  return ["answer-feedback", conversationId] as const;
}

function toRequest({ value, comment }: FeedbackVote): AnswerFeedbackRequest {
  return value === "down" && comment ? { value, comment } : { value };
}

function toFeedback(value: AnswerFeedbackValue | null, comment: string | null | undefined): TurnFeedback | null {
  if (value === null) return null;
  return { value, comment: value === "down" ? (comment ?? null) : null };
}

export function useAnswerFeedback(conversationId: string | null) {
  const queryClient = useQueryClient();
  const mutationKey = answerFeedbackMutationKey(conversationId);

  const mutation = useMutation<AnswerFeedbackResponse, Error, FeedbackVote>({
    mutationKey,
    mutationFn: (vote) =>
      apiClient<AnswerFeedbackResponse>(
        `/conversations/${conversationId}/messages/${vote.messageId}/feedback`,
        { method: "PUT", body: JSON.stringify(toRequest(vote)) }
      ),
    onSuccess: (data) => {
      // Patch the cached detail so the turn already carries the persisted vote;
      // the invalidation below then confirms it against the server.
      queryClient.setQueryData<ConversationDetail>(
        conversationTurnsQueryKey(conversationId),
        (current) =>
          current && {
            ...current,
            turns: current.turns.map((turn) =>
              turn.hidden || turn.id !== data.message_id
                ? turn
                : { ...turn, feedback: toFeedback(data.value, data.comment) }
            ),
          }
      );
    },
    onSettled: () => {
      queryClient.invalidateQueries({ queryKey: conversationTurnsQueryKey(conversationId) });
    },
  });

  const inFlight = useMutationState<FeedbackVote>({
    filters: { mutationKey, status: "pending" },
    select: (m) => m.state.variables as FeedbackVote,
  });

  const { mutate, isError, isSuccess, variables, data, error } = mutation;

  const displayed = useCallback(
    (messageId: string, persisted: TurnFeedback | null): TurnFeedback | null => {
      for (let i = inFlight.length - 1; i >= 0; i -= 1) {
        const vote = inFlight[i];
        if (vote.messageId === messageId) return toFeedback(vote.value, vote.comment);
      }
      if (isError && variables?.messageId === messageId) return persisted;
      if (isSuccess && data?.message_id === messageId) return toFeedback(data.value, data.comment);
      return persisted;
    },
    [inFlight, isError, isSuccess, variables, data]
  );

  const isVoting = useCallback(
    (messageId: string) => inFlight.some((vote) => vote.messageId === messageId),
    [inFlight]
  );

  return { vote: mutate, displayed, isVoting, error };
}
