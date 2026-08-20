/**
 * tests/unit/helpers/jwt.ts — shared fake-JWT builder for unit tests.
 *
 * Lote 13 (finding #12 of the 4R readability follow-up). This same 9-line base64url
 * builder was copy-pasted into 12 test files across this repo. Its own copies are the
 * mechanism that let the SAME defect recur three times: `authStore.setSession` reads
 * ONLY `decoded.roles_json` (a JSON STRING) — a fixture built with a bare `roles`
 * object instead silently decodes to `claims.roles = {}` (fail-closed, no error, no
 * warning), so a test built that way looked identical to a correct one while actually
 * asserting nothing about the role it claimed to grant.
 *
 * `JwtTestClaims` below has NO `roles` field at all — only `roles_json` (a
 * pre-stringified string, e.g. `JSON.stringify({ "p-1": "analyst" })`). Because the
 * interface has no index signature, passing `{ roles: {...} }` to `makeJwt` as an
 * object literal is a TypeScript EXCESS-PROPERTY-CHECK ERROR (`npm run typecheck`
 * fails: "Object literal may only specify known properties, and 'roles' does not
 * exist in type 'JwtTestClaims'"), not a silent runtime no-op. The defect this helper
 * exists to prevent is now impossible to express through it, not merely discouraged
 * by a comment.
 *
 * Four fixtures still build a bare `roles` field today, each with its OWN local
 * `makeJwt` copy, DELIBERATELY NOT migrated here: `AuthGuard.test.tsx`, `oidc.test.ts`,
 * `client.test.ts`, `useAuth.test.tsx`. A separate batch owns correcting those four —
 * this helper exists so that fix is a one-line import swap once it lands, not another
 * hand-rolled base64url encoder.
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
