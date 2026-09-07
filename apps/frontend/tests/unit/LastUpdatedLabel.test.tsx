/**
 * LastUpdatedLabel.test.tsx — Strict TDD (RED first). PR6-D/E, unidad
 * D.2/E.10 prereq. Figma `2400:26264`, símbolo 120×20, formato `DD/MM/AAAA`
 * sobre `updated_at` (`Conversation.updated_at` / `PersonalProject.updated_at`).
 *
 * Tests:
 *   test_last_updated_label_formats_date_as_dd_mm_yyyy
 *   test_last_updated_label_zero_pads_single_digit_day_and_month
 */

import { describe, it, expect } from "vitest";
import { render, screen } from "@testing-library/react";
import { LastUpdatedLabel } from "@/components/atoms/LastUpdatedLabel";

describe("LastUpdatedLabel", () => {
  it("test_last_updated_label_formats_date_as_dd_mm_yyyy", () => {
    render(<LastUpdatedLabel updatedAt="2026-09-15T10:00:00Z" />);
    expect(screen.getByText("15/09/2026")).toBeInTheDocument();
  });

  it("test_last_updated_label_zero_pads_single_digit_day_and_month", () => {
    render(<LastUpdatedLabel updatedAt="2026-01-02T00:00:00Z" />);
    expect(screen.getByText("02/01/2026")).toBeInTheDocument();
  });
});
