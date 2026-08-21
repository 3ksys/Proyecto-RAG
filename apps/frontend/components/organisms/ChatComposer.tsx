/**
 * ChatComposer.tsx — Connected organism for the question input area.
 *
 * Renders the question field (via the shared `TextField` primitive, D5) and the submit
 * button. Pure-ish: receives isPending and onSubmit as props (ChatPanel connects it to the
 * hook). This keeps the atom/molecule/organism hierarchy clean and makes ChatComposer
 * testable.
 *
 * The `Spinner` that used to live inside the submit button moved to `ChatPanel`'s
 * "Procesando" row in the transcript (Fase 4/WU-5, pulled forward from what tasks.md
 * assigns to Fase 7/WU-7b) — removing it here without a home elsewhere would leave zero
 * `role="status"` elements while `isPending`. See design.md Decision 3 for the invariant:
 * exactly one `role="status"` per phase.
 *
 * The composer's own phase (`idle | typing | disabled`) is derived locally, not stored —
 * design.md Decision 3: it is state that already exists (`question` length, `isPending`,
 * `disabled`), not a parallel source of truth.
 *
 * Spec: spinner-durante-loading, chat-composer-adopts-textfield-primitive,
 *       composer-submit-disabled-while-question-is-empty,
 *       new-chat-button-detaches-conversation-transitional-deviation
 *       (renamed from new-chat-button-retained-as-documented-transitional-deviation,
 *       figma-conversation-domain slice b)
 */

"use client";

import { useState } from "react";
import { TextField } from "@/components/ui/text-field";
import { cn } from "@/lib/utils";

interface ChatComposerProps {
  isPending: boolean;
  disabled?: boolean;
  onSubmit: (question: string) => void;
  /** Optional "new chat" action rendered inline with the input + send button. */
  onNewChat?: () => void;
  /** Whether there is a conversation to clear (enables the "new chat" button). */
  canClear?: boolean;
}

/**
 * ChatComposer — question input + submit button (+ optional "new chat").
 * Submit is disabled while isPending, when disabled prop is true, or while the (trimmed)
 * question is empty.
 */
export function ChatComposer({
  isPending,
  disabled = false,
  onSubmit,
  onNewChat,
  canClear = false,
}: ChatComposerProps) {
  const [question, setQuestion] = useState("");

  const isDisabled = isPending || disabled;
  const trimmedQuestion = question.trim();
  // Composer phase (local, derived — design.md Decision 3). Not exported: this composer
  // has no other consumer, unlike the transcript's `deriveQueryPhase` (lib/chat/queryPhase.ts).
  const composerPhase: "idle" | "typing" | "disabled" = isDisabled
    ? "disabled"
    : trimmedQuestion.length > 0
      ? "typing"
      : "idle";
  const isSubmitDisabled = composerPhase !== "typing";

  function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    if (!trimmedQuestion || isDisabled) return;
    onSubmit(trimmedQuestion);
    setQuestion("");
  }

  return (
    <form
      onSubmit={handleSubmit}
      className="flex items-center gap-2"
      aria-label="Formulario de pregunta"
    >
      <TextField
        label="Pregunta"
        labelHidden
        value={question}
        onChange={(e) => setQuestion(e.target.value)}
        placeholder="Escribí tu pregunta..."
        disabled={isDisabled}
        containerClassName="flex-1"
      />

      <button
        type="submit"
        disabled={isSubmitDisabled}
        className={cn(
          "inline-flex items-center gap-2 rounded-md bg-cta px-4 py-2 text-sm font-medium text-cta-foreground",
          "hover:bg-cta-hover focus:outline-none focus:ring-2 focus:ring-ring",
          "disabled:opacity-50 disabled:cursor-not-allowed"
        )}
        aria-label="Enviar"
      >
        Enviar
      </button>

      {/* "＋ Nuevo chat" placement deviation, documented (the earlier deferred-item
          marker for this closed with this slice): Figma's composer (1873:18633) only
          models `Text field` + `Button`; the equivalent "+ Nueva consulta" action's
          PLACEMENT replacement lives in the sidebar, which ships in slice (a) — see
          new-chat-button-detaches-conversation-transitional-deviation. This button's
          SEMANTICS changed in this slice: `onNewChat` (ChatPanel's handleNewChat) now
          detaches the active conversation instead of only clearing local state; only
          its location stays here until slice (a) lands. */}
      {onNewChat ? (
        <button
          type="button"
          onClick={onNewChat}
          disabled={isPending || !canClear}
          className={cn(
            "inline-flex items-center gap-1 rounded-md border border-input px-3 py-2 text-sm font-medium text-foreground",
            "hover:bg-muted focus:outline-none focus:ring-2 focus:ring-ring",
            "disabled:opacity-50 disabled:cursor-not-allowed"
          )}
          aria-label="Nuevo chat"
        >
          ＋ Nuevo chat
        </button>
      ) : null}
    </form>
  );
}
