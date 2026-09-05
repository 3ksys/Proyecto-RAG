/**
 * ConversationInlineRenameField.tsx — Client molecule: the sidebar row's inline
 * rename field (F.25).
 *
 * The chevron/kebab menu's "Renombrar" item MUST trigger the EXISTING rename
 * flow rather than duplicating it: this field calls useRenameConversation — the
 * SAME hook ConversationTitleClient.tsx's navbar title already uses — and
 * mirrors that component's exact commit/cancel contract
 * (navbar-inline-rename-commits-on-enter-or-blur-cancels-on-escape): Enter or
 * blur commits a non-empty trimmed title; Escape, or an empty/whitespace-only
 * title, cancels the SAME way, issuing no request. It is a separate component
 * (not a shared one) only because it edits a DIFFERENT slot of UI (a sidebar
 * row vs. the navbar title) with no shared store between them — see
 * ConversationTitleClient.tsx's own header for that documented gap. The
 * MUTATION and its commit semantics are reused verbatim; only this local
 * edit-mode UI state is necessarily its own instance.
 *
 * Mounted ONLY while the row is in edit mode (the caller conditionally mounts
 * it) — this is deliberate, not incidental: it keeps useRenameConversation's
 * useQueryClient() call out of the row's default (closed-menu) render path, so
 * every row that is never renamed never requires a QueryClientProvider ancestor
 * (AppSidebarClient.test.tsx's existing suite renders rows without one).
 *
 * `onDone` reports the outcome to the caller so it can apply an optimistic
 * override — mirroring ConversationTitleClient.tsx's own `optimisticTitle`
 * ("Without this ... the navbar shows the new title` would only be true after
 * an async refetch nothing here awaits"), just one level down at the row:
 * `onDone(committedTitle)` on a real commit, `onDone()` (no argument) on cancel.
 *
 * Spec: F.25 conversation chevron/kebab menu — rename capability wiring.
 */

"use client";

import { useState } from "react";
import { useRenameConversation } from "@/lib/api/useRenameConversation";
import { TextField } from "@/components/ui/text-field";

/** Mirrors CONVERSATION_TITLE_MAX_LEN (ConversationTitleClient.tsx,
 *  `conversation_title.py:41`) so a pasted long title can never produce a
 *  request the endpoint itself would reject. */
const CONVERSATION_TITLE_MAX_LEN = 80;

export interface ConversationInlineRenameFieldProps {
  conversationId: string;
  /** Seeds the draft — the row's current (possibly already-optimistic) title. */
  initialTitle: string;
  /** Called with the committed title on a real commit, or with no argument on
   *  cancel (Escape, or an empty/whitespace-only title). */
  onDone: (committedTitle?: string) => void;
}

export function ConversationInlineRenameField({
  conversationId,
  initialTitle,
  onDone,
}: ConversationInlineRenameFieldProps) {
  const [draft, setDraft] = useState(initialTitle);
  // A3: the hook lost its `projectId` and this component MUST NOT reintroduce
  // one. For the titleholder whose authorized set is empty (§5.3) there is no
  // value to pass, and demanding one would put reaching their OWN conversation
  // behind a project they do not have.
  const renameMutation = useRenameConversation();

  function commitOrCancel(rawTitle: string) {
    const trimmed = rawTitle.trim();
    if (trimmed === "") {
      onDone();
      return;
    }
    renameMutation.mutate({ conversationId, title: trimmed });
    onDone(trimmed);
  }

  return (
    <TextField
      autoFocus
      label="Título de la conversación"
      labelHidden
      value={draft}
      maxLength={CONVERSATION_TITLE_MAX_LEN}
      onChange={(event) => setDraft(event.target.value.slice(0, CONVERSATION_TITLE_MAX_LEN))}
      onKeyDown={(event) => {
        if (event.key === "Enter") {
          commitOrCancel(draft);
        } else if (event.key === "Escape") {
          onDone();
        }
      }}
      onBlur={() => commitOrCancel(draft)}
      containerClassName="px-1"
    />
  );
}
