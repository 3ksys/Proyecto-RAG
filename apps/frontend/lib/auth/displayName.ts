/**
 * lib/auth/displayName.ts — shared display-name derivation.
 *
 * Extracted from the inline `getDisplayName` that used to live in `UserMenuClient.tsx`
 * so the topbar (`UserIdentityBlock`, Fase 6) and the home greeting (`GreetingHeader`,
 * Fase 7) don't fork their own copies (design.md Decision 3). `UserMenuClient.tsx` no
 * longer keeps its own copy: task 6.12 rewired it to import this module
 * (`UserMenuClient.tsx:59`).
 *
 * Lote 10 (product decision D2): falling back to the raw `email` rendered the FULL
 * address (e.g. `¡Hola, sbenitez@mobeats.io!` in the greeting) and duplicated it on
 * both lines of the user menu (this same value as the primary line, `claims.email`
 * verbatim as the secondary line). The email fallback now returns only the LOCAL PART
 * (everything before `@`) so the two menu lines are genuinely distinct strings. The
 * `sub` fallback is unchanged (a `sub` carries no `@` to split).
 *
 * Lote 15 (correction, finding F2): the priority chain checks TRUTHINESS
 * (`if (name)`, `if (email)`), not presence (`?? `/`!== undefined`). A present-but-EMPTY
 * `name` or `email` (e.g. an IdP emitting `name: ""` when given/family name is unset)
 * falls through to the next priority instead of rendering an empty string — see
 * `tests/unit/lib/auth/displayName.test.ts` for the pinned empty-string cases.
 */

/**
 * Derive the display label for a user. Priority: name -> email local part -> sub -> "",
 * treating an empty string as absent at every step (not merely `undefined`).
 */
export function getDisplayName(name?: string, email?: string, sub?: string): string {
  if (name) return name;
  if (email) return email.split("@")[0];
  return sub ?? "";
}
