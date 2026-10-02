/**
 * scopeSelection.ts — the URL ENTRY of a new chat and the trigger rule of the chat's
 * "Área de consulta" selector (rebrand-tekiio-ui, unit B7; reduced by
 * consulta-multi-area-coleccion, B4b).
 *
 * `ChatScope` is the entry a URL can carry — General or ONE whole area — and nothing
 * more: the home cards build it (`newChatHref`) and `/chat?new=1` reads it back as the
 * initial selection (`fromEntryScope`, `lib/chat/querySelection.ts`). A multi-area
 * selection is NEVER written to the URL (P9); it lives in `chatQueryDraftStore`.
 *
 * RETIRED (consulta-multi-area-coleccion, design.md D12): `resolveScopeSelection`, the
 * navigation a selector change used to trigger — rewriting a blank chat's URL, or
 * pushing a new chat from an existing conversation. A selection change now only edits
 * the in-memory draft, and an existing conversation's selector is read-only (P5): its
 * scope cannot change, so there is nothing to navigate to.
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
 * Disabled while the conversation's own scope is still unknown (showing `Todas` then
 * would be a guess), and — for an EDITABLE selector only — while a query is in flight:
 * the first question's selection must not change under it.
 *
 * A read-only selector (an existing conversation, or a `?new=1` tab that already
 * adopted its id) stays openable: nothing in it can be toggled, so neither a pending
 * follow-up nor the coming canonicalization has anything to protect.
 */
export function isScopeSelectorDisabled(state: {
  isPending: boolean;
  isScopeResolved: boolean;
  readOnly: boolean;
}): boolean {
  return !state.isScopeResolved || (!state.readOnly && state.isPending);
}
