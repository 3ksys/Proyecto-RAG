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
 *   - FollowUpChips below the latest answer (T3-09)
 *   - onContextChange callback for parent to receive the latest source_urls (T3-07)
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
import { FollowUpChips } from "@/components/molecules/FollowUpChips";
import type { QueryResponse } from "@/types/api";

// ---------------------------------------------------------------------------
// Static follow-up prompts (T3-09)
// ---------------------------------------------------------------------------

const FOLLOW_UP_PROMPTS = [
  "¿Podés ampliar esta respuesta con más detalle?",
  "¿Cuáles son los próximos pasos recomendados?",
  "¿Hay algún riesgo o consideración importante que mencionar?",
];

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
  /**
   * Optional callback called after each successful answer.
   * Receives the source_urls from the latest answer — used by the parent
   * two-pane layout to update the DocumentsSidebar context grouping (T3-07).
   */
  onContextChange?: (sourceUrls: string[]) => void;
}

export function ChatPanel({ projectId, onContextChange }: ChatPanelProps) {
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
        // Notify parent of the new context source URLs (T3-07)
        onContextChange?.(data.sources.map((s) => s.source_url));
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
      {/* Message history */}
      {history.map((msg, idx) => {
        const isLatest = idx === history.length - 1;
        return (
          <div key={msg.id} className="flex flex-col gap-2">
            {/* User question */}
            <div className="self-end max-w-xl rounded-2xl bg-nav px-4 py-2 text-sm text-nav-foreground">
              {msg.question}
            </div>
            {/* Assistant answer */}
            <MessageBubble
              answer={msg.response.answer}
              sources={msg.response.sources}
              confidence={msg.response.retrieval_agreement ?? msg.response.confidence}
              usage={msg.response.usage}
            />
            {/* Follow-up chips below the latest answer only (T3-09) */}
            {isLatest && !isPending && (
              <FollowUpChips
                prompts={FOLLOW_UP_PROMPTS}
                onPick={handleSubmit}
              />
            )}
          </div>
        );
      })}

      {/* Pending question bubble while waiting */}
      {isPending && pendingQuestion && (
        <div className="flex flex-col gap-2">
          <div className="self-end max-w-xl rounded-2xl bg-nav px-4 py-2 text-sm text-nav-foreground">
            {pendingQuestion}
          </div>
          <div className="flex items-center gap-2 rounded-lg bg-card p-4 shadow-sm border border-border">
            <div className="flex gap-1">
              <span className="h-2 w-2 animate-bounce rounded-full bg-muted-foreground [animation-delay:0ms]" />
              <span className="h-2 w-2 animate-bounce rounded-full bg-muted-foreground [animation-delay:150ms]" />
              <span className="h-2 w-2 animate-bounce rounded-full bg-muted-foreground [animation-delay:300ms]" />
            </div>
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
    </div>
  );
}
