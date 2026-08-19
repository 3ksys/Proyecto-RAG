/**
 * displayName.test.ts — WU-4 (Fase 4)
 *
 * Extracted from `UserMenuClient.tsx`'s inline `getDisplayName` so the topbar
 * (`UserIdentityBlock`, Fase 6) and the home greeting (`GreetingHeader`, Fase 7) share a
 * single implementation instead of forking it (design.md Decision 3).
 *
 * This batch only CREATES the module — `UserMenuClient.tsx` keeps its own inline copy
 * until task 6.12 rewires it to consume this one (design.md "Cambios de archivos").
 */

import { describe, it, expect } from "vitest";
import { getDisplayName } from "@/lib/auth/displayName";

describe("getDisplayName", () => {
  it("test_display_name_priority_name_then_email_then_sub", () => {
    expect(getDisplayName("Mara", "mara@example.com", "u-1")).toBe("Mara");
    expect(getDisplayName(undefined, "mara@example.com", "u-1")).toBe("mara@example.com");
    expect(getDisplayName(undefined, undefined, "u-1")).toBe("u-1");
  });

  it("returns an empty string when name, email, and sub are all absent", () => {
    expect(getDisplayName(undefined, undefined, undefined)).toBe("");
  });
});
