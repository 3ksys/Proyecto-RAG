/**
 * ChatPanel.tsx — Connected organism: the core chat UI.
 *
 * Connects useQueryKnowledge hook to the pure presentation components.
 * This is the ONLY organism that reads from the hook — atoms/molecules are pure.
 *
 * Responsibilities:
 *   - Drives ChatComposer (submit -> useQueryKnowledge.mutate)
 *   - Shows the Spinner atom (role="status") in the "Procesando" row while isPending — the
 *     three animate-bounce dots this used to render are gone (Fase 4/WU-5, pulled forward
 *     from Fase 7/WU-7b so removing ChatComposer's own Spinner does not regress to zero
 *     role="status" elements; see design.md Decision 3's precedence rule)
 *   - Renders MessageBubble on success (answer + sources + confidence)
 *   - Shows error toast (role="alert") on ApiError or network failure
 *   - No-context case (confidence=0.0, sources=[]) renders answer + Baja badge (no error)
 *   - null confidence renders answer + Sin dato badge (no error)
 *   - Fase 7 (WU-7b), design.md Decisión 3/4/6/7:
 *     - mounts EmptyQueryState in the empty phase (Fase 5/WU-6's molecule)
 *     - owns ONE SourcesDrawer at the root (`openSourcesForMessageId: number | null`) —
 *       a Sheet is modal, so at most one can be open; every message's "Fundamentado en
 *       N fuentes ›" pill opens the SAME drawer, scoped to that message's own sources
 *     - owns feedback (`feedback: Record<number, "up" | "down">`), passed to each
 *       message via `MessageBubble`'s `actions` prop as `AnswerFeedbackControls`
 *     - user question bubble uses `bg-accent`/`text-accent-foreground` (Decisión 7),
 *       not `bg-nav` — extracted into `UserQuestionBubble` so both render sites (the
 *       history bubble and the "Procesando" row's pending-question echo) share one
 *       definition, not two copies that could drift
 *     - follow-up chips use the captured design copy (`reference/figma-context.md`
 *       `1873:18714`/`18715`/`18716`), not the T3-09 placeholder text
 *     - `onContextChange` is REMOVED (design.md Decisión 3) — the sources drawer
 *       supersedes the old two-pane `DocumentsSidebar` context-highlighting UX this
 *       callback existed to feed. `ChatTwoPaneLayout.tsx` (deleted wholesale in Fase 8,
 *       before anything commits) stops forwarding it; see apply-progress.md.
 *   - Integration-level invariant this phase makes real: `AnswerFeedbackControls`' own
 *     role="status" confirmation (Decisión 7: persists indefinitely once voted) and the
 *     Spinner above (gated on `queryPhase === "processing"`) can now coexist once
 *     feedback is wired here — see `suppressConfirmation` below and
 *     `ChatPanel.test.tsx`'s integration test.
 *
 * Spec: spinner-durante-loading, render-answer-y-sources-como-citaciones,
 *       caso-sin-contexto-renderiza-answer-backend-con-badge-gris-o-rojo,
 *       api-error-rfc7807-dispara-toast, empty-state-renders-icon-copy-and-suggestion-chips,
 *       answer-sources-drawer-opens-without-new-fetch,
 *       source-drawer-card-exposes-rest-and-hover-focus-states,
 *       feedback-icon-controls-have-a-permanent-accessible-description,
 *       feedback-confirmation-is-an-announced-live-region-not-a-tooltip,
 *       user-question-bubble-uses-accent-token-pair
 */

"use client";

import { useState, useRef, useEffect } from "react";
import { useQueryKnowledge } from "@/lib/api/useQueryKnowledge";
import { ChatComposer } from "@/components/organisms/ChatComposer";
import { MessageBubble } from "@/components/molecules/MessageBubble";
import { FollowUpChips } from "@/components/molecules/FollowUpChips";
import { Spinner } from "@/components/atoms/Spinner";
import { EmptyQueryState } from "@/components/molecules/EmptyQueryState";
import { SourcesDrawer } from "@/components/organisms/SourcesDrawer";
import { AnswerFeedbackControls } from "@/components/molecules/AnswerFeedbackControls";
import { deriveQueryPhase } from "@/lib/chat/queryPhase";
import type { QueryResponse } from "@/types/api";

// ---------------------------------------------------------------------------
// Follow-up prompts — captured design copy (reference/figma-context.md,
// `1873:18714`/`18715`/`18716`, "estado respondido"). These are STILL a static,
// hardcoded set (T3-09's original placeholder problem is not solved by this batch —
// nothing here derives follow-ups from the actual conversation); only the TEXT
// changed, from generic T3-09 placeholders to the copy Figma actually captured for
// this exact spot. Deliberately different from `EmptyQueryState`'s own
// SUGGESTION_PROMPTS (Fase 5/WU-6) — Figma captures two distinct sets for the two
// distinct states ("vacío" vs "respondido").
// ---------------------------------------------------------------------------

const FOLLOW_UP_PROMPTS = [
  "¿Cómo se configura la conciliación bancaria en NetSuite?",
  "¿Qué roles tienen acceso a la conciliación bancaria?",
  "¿NetSuite permite conciliación automática con el banco?",
];

/**
 * UserQuestionBubble — the accent-token pill for a user's question (Decisión 7).
 * Extracted so the two render sites (history + the pending-question echo in the
 * "Procesando" row) share ONE definition — verifying either one via
 * `test_user_question_bubble_uses_accent_token_pair_not_nav` verifies both.
 */
function UserQuestionBubble({ children }: { children: React.ReactNode }) {
  return (
    <div className="self-end max-w-xl rounded-2xl bg-accent px-4 py-2 text-sm text-accent-foreground">
      {children}
    </div>
  );
}

// ---------------------------------------------------------------------------
// Types
// ---------------------------------------------------------------------------

interface ChatMessage {
  id: number;
  question: string;
  response: QueryResponse;
}

// ---------------------------------------------------------------------------
// Error message resolution
// ---------------------------------------------------------------------------

function is401(error: Error): boolean {
  const maybeApiErr = error as Error & { status?: unknown };
  return maybeApiErr.status === 401;
}

function resolveErrorMessage(error: Error): string {
  if (error.name === "ApiError") {
    const apiErr = error as Error & { detail?: string; status?: number };
    return apiErr.detail ?? error.message;
  }
  return "Error de conexión. Intentá de nuevo.";
}

// ---------------------------------------------------------------------------
// Component
// ---------------------------------------------------------------------------

interface ChatPanelProps {
  projectId: string;
}

export function ChatPanel({ projectId }: ChatPanelProps) {
  const [history, setHistory] = useState<ChatMessage[]>([]);
  const [pendingQuestion, setPendingQuestion] = useState<string | null>(null);
  const bottomRef = useRef<HTMLDivElement>(null);

  // Fase 7 (WU-7b) — one drawer for every message (design.md Decisión 4), and feedback
  // with the same lifetime as history (design.md Decisión 7).
  const [openSourcesForMessageId, setOpenSourcesForMessageId] = useState<number | null>(
    null
  );
  const [feedback, setFeedback] = useState<Record<number, "up" | "down">>({});

  const { mutate, isPending, error, reset } = useQueryKnowledge({
    onSuccess(data) {
      if (pendingQuestion) {
        setHistory((prev) => [
          ...prev,
          { id: Date.now(), question: pendingQuestion, response: data },
        ]);
        setPendingQuestion(null);
      }
    },
  });

  // Scroll to bottom when history grows or while pending
  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [history, isPending]);

  // Transcript phase — DERIVED, not stored (design.md Decision 3): gates the
  // "Procesando" row so exactly one role="status" exists while isPending, regardless
  // of pendingQuestion, and gates the empty phase's EmptyQueryState below.
  const queryPhase = deriveQueryPhase({
    historyLength: history.length,
    isPending,
  });

  function handleSubmit(question: string) {
    setPendingQuestion(question);
    mutate({ project_id: projectId, question });
  }

  function handleNewChat() {
    setHistory([]);
    setPendingQuestion(null);
    setOpenSourcesForMessageId(null);
    setFeedback({});
    reset();
  }

  function handleVote(messageId: number, vote: "up" | "down") {
    setFeedback((prev) => ({ ...prev, [messageId]: vote }));
  }

  const openMessage = history.find((m) => m.id === openSourcesForMessageId) ?? null;

  return (
    <div className="flex flex-col gap-4">
      {/* Empty phase — EmptyQueryState (Fase 5/WU-6), mounted here (Fase 7/WU-7b) */}
      {queryPhase === "empty" && <EmptyQueryState onSubmit={handleSubmit} />}

      {/* Message history */}
      {history.map((msg, idx) => {
        const isLatest = idx === history.length - 1;
        const sources = msg.response.sources;
        const confidence = msg.response.retrieval_agreement ?? msg.response.confidence;
        return (
          <div key={msg.id} className="flex flex-col gap-2">
            {/* User question — accent token pair (Decisión 7), not bg-nav */}
            <UserQuestionBubble>{msg.question}</UserQuestionBubble>
            {/* Assistant answer */}
            <MessageBubble
              answer={msg.response.answer}
              sources={sources}
              confidence={confidence}
              usage={msg.response.usage}
              onOpenSources={() => setOpenSourcesForMessageId(msg.id)}
              actions={
                <AnswerFeedbackControls
                  confidence={confidence}
                  usage={msg.response.usage ?? null}
                  value={feedback[msg.id] ?? null}
                  onVote={(v) => handleVote(msg.id, v)}
                  // Integration risk this phase makes real (see file header): an
                  // EARLIER message's confirmation must not coexist with the
                  // transcript's processing Spinner below — both are role="status".
                  suppressConfirmation={queryPhase === "processing"}
                />
              }
            />
            {/* Follow-up chips below the latest answer only (T3-09 wiring; captured
                design copy, Fase 7/WU-7b) */}
            {isLatest && !isPending && (
              <FollowUpChips
                prompts={FOLLOW_UP_PROMPTS}
                onPick={handleSubmit}
              />
            )}
          </div>
        );
      })}

      {/* "Procesando" row — gated on the phase ALONE (not on pendingQuestion), so
          test_spinner_visible_when_is_pending_true (which never submits, so
          pendingQuestion === null) still finds exactly one role="status". The pending
          question echo is a separate condition on pendingQuestion, nested inside. */}
      {queryPhase === "processing" && (
        <div className="flex flex-col gap-2">
          {pendingQuestion && <UserQuestionBubble>{pendingQuestion}</UserQuestionBubble>}
          <div className="flex items-center gap-2 rounded-lg bg-card p-4 shadow-sm border border-border">
            <Spinner label="Procesando consulta..." />
            <span className="text-xs text-muted-foreground">Procesando…</span>
          </div>
        </div>
      )}

      {/* Error toast */}
      {error && !isPending && !is401(error) && (
        <div
          role="alert"
          className="rounded-md bg-destructive/10 border border-destructive/30 p-3 text-sm text-destructive"
        >
          {resolveErrorMessage(error)}
        </div>
      )}

      <div ref={bottomRef} />

      {/* Input + send + new-chat, all on the same row */}
      <ChatComposer
        isPending={isPending}
        onSubmit={handleSubmit}
        onNewChat={handleNewChat}
        canClear={history.length > 0}
      />

      {/* ONE drawer for every message (design.md Decisión 4) — cero fetch, reads
          whichever message's sources are already in `history`. */}
      <SourcesDrawer
        sources={openMessage?.response.sources ?? []}
        open={openSourcesForMessageId !== null}
        onOpenChange={(open) => {
          if (!open) setOpenSourcesForMessageId(null);
        }}
      />
    </div>
  );
}
