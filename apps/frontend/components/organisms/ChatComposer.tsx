/**
 * ChatComposer.tsx — Connected organism for the question input area.
 *
 * Renders the text input and submit button.
 * Pure-ish: receives isPending and onSubmit as props (ChatPanel connects it to the hook).
 * This keeps the atom/molecule/organism hierarchy clean and makes ChatComposer testable.
 *
 * Spec: spinner-durante-loading
 */

"use client";

import { useState } from "react";
import { Spinner } from "@/components/atoms/Spinner";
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
 * Submit is disabled while isPending or when disabled prop is true.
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

  function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    const trimmed = question.trim();
    if (!trimmed || isDisabled) return;
    onSubmit(trimmed);
    setQuestion("");
  }

  return (
    <form
      onSubmit={handleSubmit}
      className="flex items-center gap-2"
      aria-label="Formulario de pregunta"
    >
      <input
        type="text"
        value={question}
        onChange={(e) => setQuestion(e.target.value)}
        placeholder="Escribí tu pregunta..."
        disabled={isDisabled}
        className={cn(
          "flex-1 rounded-md border border-input bg-background px-3 py-2 text-sm",
          "focus:outline-none focus:ring-2 focus:ring-ring",
          "disabled:opacity-50 disabled:cursor-not-allowed"
        )}
        aria-label="Pregunta"
      />

      <button
        type="submit"
        disabled={isDisabled}
        className={cn(
          "inline-flex items-center gap-2 rounded-md bg-cta px-4 py-2 text-sm font-medium text-cta-foreground",
          "hover:bg-cta-hover focus:outline-none focus:ring-2 focus:ring-ring",
          "disabled:opacity-50 disabled:cursor-not-allowed"
        )}
        aria-label="Enviar"
      >
        {isPending ? <Spinner label="Procesando consulta..." /> : null}
        Enviar
      </button>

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
