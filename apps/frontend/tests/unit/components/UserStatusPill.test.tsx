/**
 * UserStatusPill.test.tsx — Strict TDD (RED first).
 *
 * Figma migration ledger D.2 ("status usuario backoffice", frame 943:23536).
 * Three variants verified directly against the design context dump: Activo
 * (4 rows use the extracted `StatusUsuarioBackoffice` sub-component, frozen at
 * its "on" state), Inactivo (2 rows, inlined), Pendiente (1 row, inlined) —
 * see UserStatusPill.tsx for the full token-mapping rationale.
 */

import { describe, it, expect } from "vitest";
import { render, screen } from "@testing-library/react";
import { UserStatusPill, getUserStatusConfig } from "@/components/molecules/UserStatusPill";
import type { UserStatus } from "@/types/users";

describe("UserStatusPill — renders every variant with the verbatim Figma label", () => {
  it.each<[UserStatus, string]>([
    ["active", "Activo"],
    ["inactive", "Inactivo"],
    ["pending", "Pendiente"],
  ])("test_user_status_pill_renders_every_variant_label: %s -> %s", (status, label) => {
    render(<UserStatusPill status={status} />);
    expect(screen.getByTestId(`user-status-pill-${status}`)).toHaveTextContent(label);
  });

  it("test_user_status_pill_active_uses_the_success_token_pair", () => {
    render(<UserStatusPill status="active" />);
    const pill = screen.getByTestId("user-status-pill-active");
    expect(pill.className).toContain("bg-success");
    expect(pill.className).toContain("text-success-foreground");
  });

  it("test_user_status_pill_inactive_uses_the_muted_token_pair: NOT the frame's literal Outline text role — see module docstring for the measured 2.96:1 contrast failure", () => {
    render(<UserStatusPill status="inactive" />);
    const pill = screen.getByTestId("user-status-pill-inactive");
    expect(pill.className).toContain("bg-muted");
    expect(pill.className).toContain("text-muted-foreground");
  });

  it("test_user_status_pill_pending_uses_accent_not_secondary: this repo labels --accent as M3 Secondary and --secondary as M3 Secondary Container", () => {
    render(<UserStatusPill status="pending" />);
    const pill = screen.getByTestId("user-status-pill-pending");
    expect(pill.className).toContain("bg-accent");
    expect(pill.className).toContain("text-accent-foreground");
    expect(pill.className).not.toContain("bg-secondary");
  });

  it("test_user_status_pill_renders_as_a_rounded_full_chip_matching_the_established_solid_chip_recipe", () => {
    render(<UserStatusPill status="active" />);
    const pill = screen.getByTestId("user-status-pill-active");
    expect(pill.className).toContain("rounded-full");
    expect(pill.className).toContain("text-sm");
    expect(pill.className).toContain("font-medium");
  });
});

describe("getUserStatusConfig — pure variant-selection function (mutation target)", () => {
  it("test_get_user_status_config_is_total_and_returns_the_matching_label_for_every_status", () => {
    expect(getUserStatusConfig("active").label).toBe("Activo");
    expect(getUserStatusConfig("inactive").label).toBe("Inactivo");
    expect(getUserStatusConfig("pending").label).toBe("Pendiente");
  });

  it("test_get_user_status_config_never_returns_the_same_config_object_for_two_different_statuses: the exact defect a swapped case/return would produce", () => {
    const active = getUserStatusConfig("active");
    const inactive = getUserStatusConfig("inactive");
    const pending = getUserStatusConfig("pending");
    expect(active.label).not.toBe(inactive.label);
    expect(active.label).not.toBe(pending.label);
    expect(inactive.label).not.toBe(pending.label);
    expect(active.classes).not.toBe(inactive.classes);
    expect(active.classes).not.toBe(pending.classes);
    expect(inactive.classes).not.toBe(pending.classes);
  });
});
