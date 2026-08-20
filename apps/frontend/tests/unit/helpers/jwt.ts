/**
 * tests/unit/helpers/jwt.ts — shared fake-JWT builder for unit tests.
 *
 * Lote 13 (finding #12 of the 4R readability follow-up). This same 9-line base64url
 * builder was copy-pasted into 12 test files across this repo. Its own copies are the
 * mechanism that let the SAME defect recur three times: `authStore.setSession` reads
 * ONLY `decoded.roles_json` (a JSON STRING) — a fixture built with a bare `roles`
 * object instead silently decodes to `claims.roles = {}` (fail-closed, no error, no
 * warning), so a test built that way looked identical to a correct one while actually
 * asserting nothing about the role it claimed to grant. Lote 14 finished migrating all
 * 12 call sites to this shared helper; no local `makeJwt` copy remains anywhere in the
 * repo (verified by a repo-wide grep for `roles:` fixtures built via `makeJwt`).
 *
 * `JwtTestClaims` below has NO `roles` field at all — only `roles_json` (a
 * pre-stringified string, e.g. `JSON.stringify({ "p-1": "analyst" })`).
 *
 * Two independent mechanisms enforce that, because TypeScript's excess-property check
 * alone is NOT enough: it only rejects a bare `roles` field on a FRESH object literal
 * passed directly to `makeJwt` ("Object literal may only specify known properties, and
 * 'roles' does not exist in type 'JwtTestClaims'"). A `const`-bound payload — the
 * convention used by `tests/unit/stores/authStore.test.ts` (build the payload, then
 * pass the `const`) — is a NON-fresh object at the call site, so excess-property
 * checking does not apply to it at all; that shape compiled clean with only the
 * excess-property check in place.
 *
 * The explicit `roles?: never` field below closes that gap for both shapes: assigning
 * any value to `roles` fails with `TS2345` ("Types of property 'roles' are
 * incompatible") because no real value is assignable to `never`, whether the payload
 * is a fresh literal or bound to a `const` first. See
 * `tests/unit/helpers/jwt.test.ts::test_jwt_test_claims_rejects_roles_even_when_const_bound`
 * for the type-level regression pinning this.
 */

export interface JwtTestClaims {
  sub?: string;
  org_id?: string;
  project_ids?: string[];
  /** Pre-stringified role map, e.g. `JSON.stringify({ "p-1": "analyst" })`. NEVER a bare object — see file header. */
  roles_json?: string;
  name?: string;
  email?: string;
  jti?: string;
  exp?: number;
  /**
   * Never assign this. TypeScript's excess-property check only rejects a bare `roles`
   * field on a FRESH object literal passed directly to `makeJwt`; a `const`-bound
   * payload (the convention used by `tests/unit/stores/authStore.test.ts`) bypasses
   * that check structurally. This explicit `never` field closes that gap: assigning any
   * value to `roles` — from a literal OR a `const` — fails with TS2345 ("Types of
   * property 'roles' are incompatible"), because no real value is assignable to `never`.
   */
  roles?: never;
}

function base64url(value: string): string {
  return btoa(value).replace(/=/g, "").replace(/\+/g, "-").replace(/\//g, "_");
}

/** Builds a fake (unsigned-signature) JWT for unit tests: `header.payload.fake-signature`. */
export function makeJwt(claims: JwtTestClaims): string {
  const header = base64url(JSON.stringify({ alg: "RS256", typ: "JWT" }));
  const body = base64url(JSON.stringify(claims));
  return `${header}.${body}.fake-signature`;
}
