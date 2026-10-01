/**
 * scopeSelection.ts — the pure rule behind the chat's "Área de consulta" selector
 * (rebrand-tekiio-ui, unit B7).
 *
 * Both chat routes (`chat/page.tsx`, `chat/[conversationId]/page.tsx`) call it, so the
 * rule exists once and the pages only execute the navigation it returns.
 *
 * WHY AN EXISTING CONVERSATION NEVER RE-SCOPES. A conversation persists ONE
 * `(scope_kind, area_id)` pair and `/query` authorizes and retrieves with the scope of
 * the REQUEST, without comparing it to the persisted one
 * (`apps/backend/src/mobeats_kb/api/routers/query.py`). A follow-up sent with another
 * scope would answer from another area under a row that says otherwise — the "lying
 * row" ADR-040 rejects. So a different choice there opens a NEW chat through the same
 * URL contract as the home cards, and leaves the current conversation untouched.
 *
 * Spec: chat-query §selector-area-de-consulta-en-una-consulta-nueva,
 *       §selector-area-de-consulta-en-una-conversacion-existente
 */

export type ChatScope =
  | { scopeKind: "general"; areaId: null }
  | { scopeKind: "area"; areaId: string };

/** The selector's `Todas` option: scope General, no area. */
export const GENERAL_SCOPE: ChatScope = { scopeKind: "general", areaId: null };

export function isSameScope(a: ChatScope, b: ChatScope): boolean {
  return a.scopeKind === b.scopeKind && a.areaId === b.areaId;
}

/** The home cards' URL contract: `/chat?new=1&scope=general` or `...&scope=area&area_id=`. */
export function newChatHref(scope: ChatScope): string {
  return scope.scopeKind === "area"
    ? `/chat?new=1&scope=area&area_id=${encodeURIComponent(scope.areaId)}`
    : "/chat?new=1&scope=general";
}

/**
 * The same `?new=1` URL with only `scope`/`area_id` replaced, so every other parameter
 * (`new=1`, `attach_project_id`) survives and the URL stays the single source of the
 * preselected scope.
 */
function rewriteNewChatScopeHref(current: URLSearchParams, scope: ChatScope): string {
  const next = new URLSearchParams(current);
  next.set("new", "1");
  next.set("scope", scope.scopeKind);
  if (scope.scopeKind === "area") {
    next.set("area_id", scope.areaId);
  } else {
    next.delete("area_id");
  }
  return `/chat?${next.toString()}`;
}

export interface ScopeSelectionContext {
  /** The route is `/chat?new=1`. */
  isDetachedNewChat: boolean;
  /** The panel already holds a conversation (resumed, routed, or just adopted). */
  hasConversation: boolean;
}

export type ScopeNavigation =
  | { kind: "none" }
  | { kind: "replace"; href: string }
  | { kind: "push"; href: string };

export function resolveScopeSelection(
  current: ChatScope,
  next: ChatScope,
  ctx: ScopeSelectionContext,
  searchParams: URLSearchParams
): ScopeNavigation {
  if (isSameScope(current, next)) return { kind: "none" };
  if (ctx.isDetachedNewChat && !ctx.hasConversation) {
    // Nothing was asked yet: re-scoping the blank chat IS the user's intent.
    return { kind: "replace", href: rewriteNewChatScopeHref(searchParams, next) };
  }
  // Push, not replace: Back returns to the conversation the user left.
  return { kind: "push", href: newChatHref(next) };
}

/**
 * Disabled while a query is in flight, while the conversation's own scope is still
 * unknown (showing `Todas` then would be a guess), and on a `?new=1` tab that already
 * adopted its conversation: it is about to canonicalize to `/chat/{id}`, and a URL
 * rewrite in that window would be overwritten by the canonical replace — the choice
 * silently lost. On `/chat/{id}` the selector is enabled again.
 */
export function isScopeSelectorDisabled(state: {
  isPending: boolean;
  isScopeResolved: boolean;
  isDetachedNewChat: boolean;
  hasConversation: boolean;
}): boolean {
  return (
    state.isPending ||
    !state.isScopeResolved ||
    (state.isDetachedNewChat && state.hasConversation)
  );
}
