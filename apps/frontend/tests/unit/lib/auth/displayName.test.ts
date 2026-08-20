/**
 * displayName.test.ts — WU-4 (Fase 4)
 *
 * Extracted from `UserMenuClient.tsx`'s (former) inline `getDisplayName` so the topbar
 * (`UserIdentityBlock`, Fase 6) and the home greeting (`GreetingHeader`, Fase 7) share a
 * single implementation instead of forking it (design.md Decision 3).
 *
 * This module was created first; `UserMenuClient.tsx` imports it since task 6.12
 * (design.md "Cambios de archivos") — it no longer keeps its own inline copy.
 *
 * Lote 10 (product decision D2): falling back to the raw email rendered
 * `¡Hola, sbenitez@mobeats.io!` in the greeting and duplicated the full email on both
 * lines of the user menu (primary line = `getDisplayName(...)`, secondary line =
 * `claims.email` directly). The fallback now returns only the LOCAL PART (everything
 * before `@`) so the two menu lines are two genuinely distinct strings. The `sub`
 * fallback is unchanged — a `sub` is not an email and has no `@` to split.
 *
 * Lote 15 (correction, finding F2): the priority chain uses TRUTHINESS checks
 * (`if (name)`, `if (email)`), not `?? `/`!== undefined`. That distinction only shows up
 * for a PRESENT-BUT-EMPTY input: an IdP that emits `name: ""` (unset given/family name)
 * used to render `¡Hola, !` with `??`; with truthiness it correctly falls through to the
 * email local part. The two empty-string tests below pin that behavior — the mutation
 * that stays green without them is reverting to `??`/`!== undefined`.
 */

import { describe, it, expect } from "vitest";
import { getDisplayName } from "@/lib/auth/displayName";

describe("getDisplayName", () => {
  it("test_display_name_priority_name_then_email_local_part_then_sub", () => {
    expect(getDisplayName("Mara", "mara@example.com", "u-1")).toBe("Mara");
    // D2: email fallback returns the LOCAL PART only, not the full address.
    expect(getDisplayName(undefined, "mara@example.com", "u-1")).toBe("mara");
    expect(getDisplayName(undefined, undefined, "u-1")).toBe("u-1");
  });

  it("test_display_name_email_fallback_strips_domain (D2): local part only, never the full address", () => {
    expect(getDisplayName(undefined, "sbenitez@mobeats.io", "u-1")).toBe("sbenitez");
  });

  it("returns an empty string when name, email, and sub are all absent", () => {
    expect(getDisplayName(undefined, undefined, undefined)).toBe("");
  });

  it("test_display_name_treats_empty_name_as_absent_falls_back_to_email_local_part (F2): an IdP emitting name: '' must not render an empty greeting", () => {
    expect(getDisplayName("", "mara@example.com", "u-1")).toBe("mara");
  });

  it("test_display_name_treats_empty_email_as_absent_falls_back_to_sub (F2): mirrors the empty-name case one level down the priority chain", () => {
    expect(getDisplayName(undefined, "", "u-1")).toBe("u-1");
  });

  it("test_display_name_all_present_but_empty_falls_back_to_sub (F2): both name and email empty, sub is the only usable value", () => {
    expect(getDisplayName("", "", "u-1")).toBe("u-1");
  });
});
