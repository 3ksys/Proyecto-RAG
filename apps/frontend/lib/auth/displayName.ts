/**
 * lib/auth/displayName.ts — shared display-name derivation.
 *
 * Extracted from the inline `getDisplayName` in `UserMenuClient.tsx` so the topbar
 * (`UserIdentityBlock`, Fase 6) and the home greeting (`GreetingHeader`, Fase 7) don't
 * fork their own copies (design.md Decision 3). `UserMenuClient.tsx` keeps its own inline
 * implementation until task 6.12 rewires it to import this one — this batch only creates
 * the shared module.
 */

/**
 * Derive the display label for a user. Priority: name -> email -> sub -> "".
 */
export function getDisplayName(name?: string, email?: string, sub?: string): string {
  return name ?? email ?? sub ?? "";
}
