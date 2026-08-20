/**
 * jwt.test.ts — type-level regression for `JwtTestClaims` (lote 15 correction, finding F1).
 *
 * A prior version of this file's header claimed a bare `roles` field was "impossible to
 * express" through `JwtTestClaims` because TypeScript's excess-property check rejects it.
 * That was true ONLY for a fresh object literal passed directly to `makeJwt`; a
 * `const`-bound payload (the exact convention used by
 * `tests/unit/stores/authStore.test.ts` — build the payload, then pass the `const`) is
 * not a "fresh" object at the call site, so excess-property checking never ran on it.
 * `roles?: never` on `JwtTestClaims` closes that gap by making `roles` a real,
 * structurally-checked property instead of relying on excess-property checking alone.
 *
 * This test has no interesting runtime behavior — its entire value is the
 * `@ts-expect-error` line below, checked by `npm run typecheck`, not `npm run test`.
 * `@ts-expect-error` fails the build if the NEXT line stops being a type error, so if
 * `roles?: never` is ever removed or weakened, this file fails typecheck with "Unused
 * '@ts-expect-error' directive" at that exact line.
 */

import { describe, it, expect } from "vitest";
import { makeJwt } from "@/tests/unit/helpers/jwt";

describe("JwtTestClaims — roles stays inexpressible even when const-bound", () => {
  it("test_jwt_test_claims_rejects_roles_even_when_const_bound", () => {
    // const-bound, NOT a fresh literal at the call site below — the exact shape that
    // used to compile clean before `roles?: never` was added.
    const payloadWithBareRoles = { sub: "u-1", roles: {} };

    // @ts-expect-error — `roles` must never appear on a JwtTestClaims payload, const-bound
    // or not. If `roles?: never` is ever removed from JwtTestClaims, this line stops being
    // a type error and `npm run typecheck` fails here instead ("Unused '@ts-expect-error'
    // directive"), which is exactly how this regression is enforced.
    makeJwt(payloadWithBareRoles);

    expect(true).toBe(true);
  });
});
