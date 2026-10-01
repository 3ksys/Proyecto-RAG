/**
 * ConversationTitleClient.tsx — Client organism: the navbar's conversation title.
 *
 * figma-conversation-chrome, slice a, unit 9 (navbar-conversation-title-renders-in-
 * left-slot, conversation-title-fallback-renders-verbatim-english-declared-deviation).
 * Composed into `AppTopBar.leftSlot` by `AppTopBarClient` on conversation routes
 * (`pathname.startsWith("/chat")`; the sidebar no longer has a gate of its own on
 * that prefix since chat-shell-unificado).
 *
 * Which conversation is "active" mirrors `AppSidebarClient.tsx`'s own derivation
 * (apply-progress.md, slice 2, design decision 2): a `/chat/{id}` pathname segment
 * names it explicitly (looked up in the `useConversations` list — the same list the
 * sidebar already fetches, so no extra request); bare `/chat` (no segment, no
 * `?new=1`) resumes the latest conversation via `useLatestConversation`, mirroring
 * `ChatPanel.tsx`'s own resume-latest default (D2); `/chat?new=1` with no id segment
 * renders nothing — there is no conversation to rename until the first answer
 * creates one.
 *
 * GAP CLOSED by `chat-url-canonicalization` — no logic change here. This component
 * used to carry a KNOWN GAP: `ChatPanel` adopted a server-assigned conversation id
 * internally while the URL stayed at `?new=1`, and this component is a navbar sibling
 * of the panel (not a descendant, no shared store), so it could not see that adoption
 * and rendered nothing on a tab that demonstrably had a conversation. The gap needed
 * "a shared mechanism (store or route change)" that belonged to the route, not here —
 * and the route change is exactly what `new-chat-url-is-canonicalized-after-first-
 * answer` now performs. Once the tab becomes `/chat/{id}`, `isFreshComposer` is
 * `false` and `idFromPath` names the conversation, so the ORDINARY `/chat/{id}` branch
 * below renders the title: covered by the composition of
 * `test_navbar_renders_active_conversation_title_in_left_slot` (pathname -> title) and
 * `test_new_param_url_is_canonicalized_after_first_answer` (answer -> pathname).
 *
 * One transient remains, and it is not the old gap: the title appears only once the
 * `["conversations"]` list refetch triggered by
 * `conversation-mutations-invalidate-sidebar-list-query` lands, so there is a brief
 * window where the lookup misses and this renders nothing. Previously it rendered
 * nothing FOREVER on such a tab.
 *
 * ASSUMPTION FLAG (ok to revisit, cheap to change): the activation trigger — click,
 * or Enter/Space while focused, on the title text itself — is not shown in any Figma
 * frame. The proposal omits the chevron that would plausibly have carried this
 * affordance (D1) without designing a replacement rename entry point, so this is an
 * inference from the spec's prose, not a verified affordance. It is isolated to
 * `enterEditMode` and the single trigger element that calls it below, so swapping the
 * trigger later (e.g. to a restored chevron, or a context menu) costs one small,
 * local edit.
 *
 * Unit 10 (navbar-inline-rename-commits-on-enter-or-blur-cancels-on-escape): Enter
 * or blur commits via `useRenameConversation`; Escape, or an empty/whitespace-only
 * title, cancels the SAME way — reverts to `tipo=solo nombre` with the pre-edit
 * title, no request. The committed title is shown immediately (an `optimisticTitle`
 * override), independent of the invalidation-driven refetch
 * (conversation-mutations-invalidate-sidebar-list-query) that keeps the sidebar in
 * sync in the background — see that override's own comment below for why it is
 * needed even though the mutation already invalidates the same query this component
 * reads.
 *
 * Spec requirement: navbar-conversation-title-renders-in-left-slot,
 * conversation-title-fallback-renders-verbatim-english-declared-deviation,
 * navbar-inline-rename-commits-on-enter-or-blur-cancels-on-escape
 */

"use client";

import { useState } from "react";
import { usePathname, useSearchParams } from "next/navigation";
import { useConversations } from "@/lib/api/useConversations";
import { useLatestConversation } from "@/lib/api/useLatestConversation";
import { useRenameConversation } from "@/lib/api/useRenameConversation";
import { TextField } from "@/components/ui/text-field";

/** Mirrors CONVERSATION_TITLE_MAX_LEN (`conversation_title.py:41`) so a pasted long
 *  title can never produce a request the endpoint itself would reject. */
const CONVERSATION_TITLE_MAX_LEN = 80;

/**
 * Reads the conversation id out of a `/chat/{id}` pathname — identical shape to
 * `AppSidebarClient.tsx`'s `conversationIdFromPathname`. Kept as a local copy rather
 * than a shared import: the two call sites read the SAME pathname convention for
 * different reasons (row selection vs. title lookup) and neither depends on the
 * other's signature.
 */
function conversationIdFromPathname(pathname: string): string | null {
  const match = pathname.match(/^\/chat\/([^/]+)$/);
  return match ? match[1] : null;
}

export function ConversationTitleClient() {
  const pathname = usePathname();
  const searchParams = useSearchParams();
  // A3: THE ACTIVE PROJECT IS NOT READ HERE AT ALL ANY MORE. Its only reader
  // was `useRenameConversation(activeProjectId ?? "")`, and both halves of
  // that expression were the defect: the hook no longer takes a project, and
  // the `?? ""` was an admission that there is no honest value to pass for a
  // caller who has none. Renaming what is yours cannot depend on a project.

  const idFromPath = conversationIdFromPathname(pathname);
  const isFreshComposer = idFromPath === null && searchParams.get("new") === "1";

  // PR3c: both hooks lost their `projectId` — the history is the person's, not a
  // collection's (see `useConversations.ts`). This component reads the SAME cache
  // entry the sidebar already populates, so the lookup below costs no extra
  // request; which conversation is active is still decided by the route, in the
  // derivation right underneath.
  const conversationsQuery = useConversations();
  const latestQuery = useLatestConversation();

  const conversation =
    idFromPath !== null
      ? conversationsQuery.data?.find((c) => c.id === idFromPath) ?? null
      : isFreshComposer
        ? null
        : latestQuery.data ?? null;

  const [isEditing, setIsEditing] = useState(false);
  const [draft, setDraft] = useState("");
  // Optimistic override (unit 10): `conversationsQuery`/`latestQuery` reflect
  // whatever the list/latest query last fetched, which — in every test, and for a
  // brief real-world window before the invalidation-driven refetch resolves — is
  // still the PRE-rename title. Without this, "Enter commits ... and the navbar
  // shows the new title" would only be true after an async refetch nothing here
  // awaits. Cleared whenever a DIFFERENT conversation becomes active, so it cannot
  // mask a real future title for the wrong conversation.
  const [optimisticTitle, setOptimisticTitle] = useState<{
    conversationId: string;
    title: string;
  } | null>(null);

  // A3: `useRenameConversation()` takes no project. The `?? ""` this replaces was
  // already the tell — there was no honest value for a user with no active
  // project, and an empty string is not one. The navbar MUST NOT need an active
  // project to rename what is the caller's own.
  const renameMutation = useRenameConversation();

  if (!conversation) return null;

  const displayTitle =
    optimisticTitle && optimisticTitle.conversationId === conversation.id
      ? optimisticTitle.title
      : conversation.title;

  function enterEditMode() {
    setDraft(displayTitle);
    setIsEditing(true);
  }

  function cancelEdit() {
    setIsEditing(false);
  }

  function commitOrCancel(rawTitle: string) {
    const trimmed = rawTitle.trim();
    if (trimmed === "") {
      cancelEdit();
      return;
    }
    setOptimisticTitle({ conversationId: conversation!.id, title: trimmed });
    renameMutation.mutate({ conversationId: conversation!.id, title: trimmed });
    setIsEditing(false);
  }

  if (isEditing) {
    return (
      <TextField
        autoFocus
        label="Título de la conversación"
        labelHidden
        value={draft}
        maxLength={CONVERSATION_TITLE_MAX_LEN}
        onChange={(event) =>
          setDraft(event.target.value.slice(0, CONVERSATION_TITLE_MAX_LEN))
        }
        onKeyDown={(event) => {
          if (event.key === "Enter") {
            commitOrCancel(draft);
          } else if (event.key === "Escape") {
            cancelEdit();
          }
        }}
        onBlur={() => commitOrCancel(draft)}
        containerClassName="max-w-xs"
      />
    );
  }

  return (
    <button
      type="button"
      onClick={enterEditMode}
      onKeyDown={(event) => {
        if (event.key === "Enter" || event.key === " ") {
          event.preventDefault();
          enterEditMode();
        }
      }}
      aria-label={`Renombrar conversación: ${displayTitle}`}
      className="max-w-xs truncate text-left text-sm font-medium text-foreground"
    >
      {displayTitle}
    </button>
  );
}
