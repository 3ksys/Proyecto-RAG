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

import { useQueryKnowledge } from "@/lib/api/useQueryKnowledge";
import { ChatComposer } from "@/components/organisms/ChatComposer";
import { MessageBubble } from "@/components/molecules/MessageBubble";

// ---------------------------------------------------------------------------
// Error message resolution
// ---------------------------------------------------------------------------

/**
 * Returns true when the error is a 401 — the interceptor in lib/api/client.ts
 * already handles this (clear + silentRenew). We duck-type the `.status` field
 * without importing client.ts to keep the architectural boundary clean.
 */
function is401(error: Error): boolean {
  const maybeApiErr = error as Error & { status?: unknown };
  return maybeApiErr.status === 401;
}

function resolveErrorMessage(error: Error): string {
  // ApiError from the backend (RFC 7807)
  if (error.name === "ApiError") {
    const apiErr = error as Error & { detail?: string; status?: number };
    return apiErr.detail ?? error.message;
  }
  // Network failure (TypeError: Failed to fetch, etc.)
  return "Error de conexión. Intentá de nuevo.";
}

// ---------------------------------------------------------------------------
// Component
// ---------------------------------------------------------------------------

interface ChatPanelProps {
  /** The active project_id scoping the query. */
  projectId: string;
}

/**
 * ChatPanel — connected organism.
 * Reads from useQueryKnowledge hook. All presentation delegated to pure components.
 */
export function ChatPanel({ projectId }: ChatPanelProps) {
  const { mutate, isPending, isSuccess, data, error } = useQueryKnowledge();

  function handleSubmit(question: string) {
    mutate({ project_id: projectId, question });
  }

  return (
    <div className="flex flex-col gap-4">
      {/* Error toast — RFC 7807 or network failure.
          401 is suppressed here: the interceptor in lib/api/client.ts already
          clears the session and triggers silentRenew — no toast needed. */}
      {error && !isPending && !is401(error) && (
        <div
          role="alert"
          className="rounded-md bg-red-50 border border-red-200 p-3 text-sm text-red-700"
        >
          {resolveErrorMessage(error)}
        </div>
      )}

      {/* Response message */}
      {isSuccess && data && (
        <MessageBubble
          answer={data.answer}
          sources={data.sources}
          confidence={data.confidence}
        />
      )}

      {/* Input area */}
      <ChatComposer
        isPending={isPending}
        onSubmit={handleSubmit}
      />
    </div>
  );
}
