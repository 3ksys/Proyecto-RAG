/**
 * userEditDirtyCheck.test.ts — Strict TDD (RED first).
 *
 * `hasUnsavedChanges` is the exact function ledger D.4/D.5 exist to encode: "Guardar
 * cambios" enables only once something changed relative to the ORIGINAL values. This
 * is the sub-batch's designated mutation-test target (brief: "Run ONE mutation on the
 * DIRTY-STATE check").
 */

import { describe, it, expect } from "vitest";
import { hasUnsavedChanges } from "@/lib/users/userEditDirtyCheck";

const ORIGINAL = { name: "Sofía Ramírez", role: "org_admin" as const, active: true };

describe("hasUnsavedChanges", () => {
  it("test_identical_fields_are_not_dirty", () => {
    expect(hasUnsavedChanges(ORIGINAL, { ...ORIGINAL })).toBe(false);
  });

  it("test_a_changed_name_is_dirty", () => {
    expect(hasUnsavedChanges(ORIGINAL, { ...ORIGINAL, name: "Otro Nombre" })).toBe(true);
  });

  it("test_a_changed_role_is_dirty", () => {
    expect(hasUnsavedChanges(ORIGINAL, { ...ORIGINAL, role: "qa" })).toBe(true);
  });

  it("test_a_toggled_active_switch_is_dirty_ledger_d4_d5_contract", () => {
    // This is literally the D.4 (ON, pristine) -> D.5 (OFF, dirty) transition.
    expect(hasUnsavedChanges(ORIGINAL, { ...ORIGINAL, active: false })).toBe(true);
  });

  it("test_multiple_changed_fields_are_still_dirty", () => {
    expect(
      hasUnsavedChanges(ORIGINAL, { name: "Otro", role: "viewer", active: false })
    ).toBe(true);
  });

  it("test_argument_order_does_not_matter_for_a_pristine_comparison", () => {
    const current = { ...ORIGINAL };
    expect(hasUnsavedChanges(ORIGINAL, current)).toBe(hasUnsavedChanges(current, ORIGINAL));
  });
});
