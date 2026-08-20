/**
 * lib/auth/displayName.ts — shared display-name derivation.
 *
 * Extracted from the inline `getDisplayName` in `UserMenuClient.tsx` so the topbar
 * (`UserIdentityBlock`, Fase 6) and the home greeting (`GreetingHeader`, Fase 7) don't
 * fork their own copies (design.md Decision 3). `UserMenuClient.tsx` keeps its own inline
 * implementation until task 6.12 rewires it to import this one — this batch only creates
 * the shared module.
 *
 * Lote 10 (product decision D2): falling back to the raw `email` rendered the FULL
 * address (e.g. `¡Hola, sbenitez@mobeats.io!` in the greeting) and duplicated it on
 * both lines of the user menu (this same value as the primary line, `claims.email`
 * verbatim as the secondary line). The email fallback now returns only the LOCAL PART
 * (everything before `@`) so the two menu lines are genuinely distinct strings.
 * `name` still wins when present; the `sub` fallback is unchanged (a `sub` carries no
 * `@` to split).
 */

/**
 * Derive the display label for a user. Priority: name -> email local part -> sub -> "".
 */
export function getDisplayName(name?: string, email?: string, sub?: string): string {
  if (name) return name;
  if (email) return email.split("@")[0];
  return sub ?? "";
}
