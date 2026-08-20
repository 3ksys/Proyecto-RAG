/**
 * displayName.test.ts — WU-4 (Fase 4)
 *
 * Extracted from `UserMenuClient.tsx`'s inline `getDisplayName` so the topbar
 * (`UserIdentityBlock`, Fase 6) and the home greeting (`GreetingHeader`, Fase 7) share a
 * single implementation instead of forking it (design.md Decision 3).
 *
 * This batch only CREATES the module — `UserMenuClient.tsx` keeps its own inline copy
 * until task 6.12 rewires it to consume this one (design.md "Cambios de archivos").
 *
 * Lote 10 (product decision D2): falling back to the raw email rendered
 * `¡Hola, sbenitez@mobeats.io!` in the greeting and duplicated the full email on both
 * lines of the user menu (primary line = `getDisplayName(...)`, secondary line =
 * `claims.email` directly). The fallback now returns only the LOCAL PART (everything
 * before `@`) so the two menu lines are two genuinely distinct strings. `name` still
 * wins when present (unchanged); the `sub` fallback is unchanged — a `sub` is not an
 * email and has no `@` to split.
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
});
