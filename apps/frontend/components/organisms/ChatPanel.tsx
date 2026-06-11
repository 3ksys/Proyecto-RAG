/**
 * ChatPanel.tsx — Connected organism: the core chat UI.
 *
 * Connects useQueryKnowledge hook to the pure presentation components.
 * This is the ONLY organism that reads from the hook — atoms/molecules are pure.
 *
 * Responsibilities:
 *   - Drives ChatComposer (submit -> useQueryKnowledge.mutate)
 *   - Shows Spinner while isPending
 *   - Renders MessageBubble on success (answer + sources + confidence)
 *   - Shows error toast (role="alert") on ApiError or network failure
 *   - No-context case (confidence=0.0, sources=[]) renders answer + Baja badge (no error)
 *   - null confidence renders answer + Sin dato badge (no error)
 *
 * Spec: spinner-durante-loading, render-answer-y-sources-como-citaciones,
 *       caso-sin-contexto-renderiza-answer-backend-con-badge-gris-o-rojo,
 *       api-error-rfc7807-dispara-toast
 */

"use client";

import { useState, useRef, useEffect } from "react";
import { useQueryKnowledge } from "@/lib/api/useQueryKnowledge";
import { ChatComposer } from "@/components/organisms/ChatComposer";
import { MessageBubble } from "@/components/molecules/MessageBubble";
import type { QueryResponse } from "@/types/api";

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

  function handleSubmit(question: string) {
    setPendingQuestion(question);
    mutate({ project_id: projectId, question });
  }

  function handleNewChat() {
    setHistory([]);
    setPendingQuestion(null);
    reset();
  }

  return (
    <div className="flex flex-col gap-4">
      {/* New-chat / clear: only when there is something to clear */}
      {(history.length > 0 || isPending) && (
        <div className="flex justify-end">
          <button
            type="button"
            onClick={handleNewChat}
            disabled={isPending}
            className="inline-flex items-center gap-1 rounded-md border border-gray-300 px-3 py-1 text-xs font-medium text-gray-600 hover:bg-gray-50 disabled:opacity-50 disabled:cursor-not-allowed"
            aria-label="Nuevo chat"
          >
            ＋ Nuevo chat
          </button>
        </div>
      )}

      {/* Message history */}
      {history.map((msg) => (
        <div key={msg.id} className="flex flex-col gap-2">
          {/* User question */}
          <div className="self-end max-w-xl rounded-2xl bg-blue-600 px-4 py-2 text-sm text-white">
            {msg.question}
          </div>
          {/* Assistant answer */}
          <MessageBubble
            answer={msg.response.answer}
            sources={msg.response.sources}
            confidence={msg.response.confidence}
          />
        </div>
      ))}

      {/* Pending question bubble while waiting */}
      {isPending && pendingQuestion && (
        <div className="flex flex-col gap-2">
          <div className="self-end max-w-xl rounded-2xl bg-blue-600 px-4 py-2 text-sm text-white">
            {pendingQuestion}
          </div>
          <div className="flex items-center gap-2 rounded-lg bg-white p-4 shadow-sm border border-gray-100">
            <div className="flex gap-1">
              <span className="h-2 w-2 animate-bounce rounded-full bg-gray-400 [animation-delay:0ms]" />
              <span className="h-2 w-2 animate-bounce rounded-full bg-gray-400 [animation-delay:150ms]" />
              <span className="h-2 w-2 animate-bounce rounded-full bg-gray-400 [animation-delay:300ms]" />
            </div>
            <span className="text-xs text-gray-400">Procesando…</span>
          </div>
        </div>
      )}

      {/* Error toast */}
      {error && !isPending && !is401(error) && (
        <div
          role="alert"
          className="rounded-md bg-red-50 border border-red-200 p-3 text-sm text-red-700"
        >
          {resolveErrorMessage(error)}
        </div>
      )}

      <div ref={bottomRef} />

      {/* Input */}
      <ChatComposer isPending={isPending} onSubmit={handleSubmit} />
    </div>
  );
}
