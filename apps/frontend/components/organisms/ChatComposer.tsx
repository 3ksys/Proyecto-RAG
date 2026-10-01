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
 * figma-conversation-chrome, slice a, unit 1 (chat-composer-drops-new-chat-button): the
 * "＋ Nuevo chat" control (and the `onNewChat`/`canClear` props that fed it) is REMOVED.
 * It is not a like-for-like relocation: the equivalent product action is now
 * "+ Nueva consulta" in the sidebar (sidebar-agente-de-soporte-variant-renders-
 * conversation-list, `frontend-app-shell`), reached via `/chat?new=1`. The detach
 * semantics the old button used to trigger (`conversation_id: null` on the next
 * `/query`) move to that route intent (conversation-route-intent-resolves-panel-state,
 * shipped in a later slice) — this component no longer owns any part of that flow.
 *
 * Spec: spinner-durante-loading, chat-composer-adopts-textfield-primitive,
 *       composer-submit-disabled-while-question-is-empty,
 *       chat-composer-drops-new-chat-button
 */

"use client";

import { useState } from "react";
import { TextField } from "@/components/ui/text-field";
import { cn } from "@/lib/utils";

interface ChatComposerProps {
  isPending: boolean;
  disabled?: boolean;
  onSubmit: (question: string) => void;
}

/**
 * ChatComposer — question input + submit button.
 * Submit is disabled while isPending, when disabled prop is true, or while the (trimmed)
 * question is empty.
 */
export function ChatComposer({ isPending, disabled = false, onSubmit }: ChatComposerProps) {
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
      className="flex items-center gap-4"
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
        className="h-[50px] rounded-sm border-input placeholder:text-foreground/50"
      />

      <button
        type="submit"
        disabled={isSubmitDisabled}
        // chat-query §chat-contrato-visual-del-rebrand: 102x48, radius 12. Enabled is the
        // Secondary pair; disabled paints the On Surface state layer at 10% with the content
        // at 38% — NOT `opacity-50` on the whole button, which would fade the layer too.
        className={cn(
          "inline-flex h-12 w-[102px] shrink-0 items-center justify-center rounded-xl text-label-lg",
          "focus:outline-none focus:ring-2 focus:ring-ring",
          isSubmitDisabled
            ? "cursor-not-allowed bg-foreground/10 text-foreground/38"
            : "bg-accent text-accent-foreground hover:bg-accent/90"
        )}
        aria-label="Enviar"
      >
        Enviar
      </button>
    </form>
  );
}
