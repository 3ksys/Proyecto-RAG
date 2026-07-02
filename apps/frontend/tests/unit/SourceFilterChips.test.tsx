/**
 * SourceFilterChips.test.tsx — Strict TDD RED tests (T3-06).
 *
 * Pure molecule:
 *   props: availableTypes (SourceType[]) + activeType (SourceType | null) + onSelect (fn)
 *   renders: "Todos" chip + one chip per SourceType present in availableTypes.
 *   "Todos" maps to activeType=null.
 *
 * Tests:
 *   test_renders_todos_chip_always
 *   test_renders_one_chip_per_available_type
 *   test_todos_chip_active_when_activeType_is_null
 *   test_type_chip_active_when_matches_activeType
 *   test_clicking_todos_calls_onSelect_with_null
 *   test_clicking_type_chip_calls_onSelect_with_type
 *   test_no_chips_for_types_not_in_availableTypes
 */

import { describe, it, expect, vi } from "vitest";
import { render, screen, fireEvent } from "@testing-library/react";
import React from "react";
import type { SourceType } from "@/types/api";

// Import will fail (RED) until SourceFilterChips is implemented
import { SourceFilterChips } from "@/components/molecules/SourceFilterChips";

const ALL_TYPES: SourceType[] = ["manual", "google_drive", "openproject", "transcript", "video"];

describe("SourceFilterChips — pure molecule", () => {
  it("test_renders_todos_chip_always", () => {
    render(
      <SourceFilterChips
        availableTypes={["manual"]}
        activeType={null}
        onSelect={vi.fn()}
      />
    );
    expect(screen.getByRole("button", { name: /todos/i })).toBeInTheDocument();
  });

  it("test_renders_one_chip_per_available_type", () => {
    const types: SourceType[] = ["manual", "google_drive"];
    render(
      <SourceFilterChips
        availableTypes={types}
        activeType={null}
        onSelect={vi.fn()}
      />
    );
    // "Todos" + 2 type chips = 3 total
    const buttons = screen.getAllByRole("button");
    expect(buttons).toHaveLength(3);
  });

  it("test_todos_chip_active_when_activeType_is_null", () => {
    render(
      <SourceFilterChips
        availableTypes={["manual"]}
        activeType={null}
        onSelect={vi.fn()}
      />
    );
    const todosBtn = screen.getByRole("button", { name: /todos/i });
    // Active chip should have aria-pressed=true or data-active attribute
    const isActive =
      todosBtn.getAttribute("aria-pressed") === "true" ||
      todosBtn.getAttribute("data-active") === "true" ||
      todosBtn.classList.contains("bg-primary") ||
      todosBtn.classList.contains("active");
    expect(isActive).toBe(true);
  });

  it("test_type_chip_active_when_matches_activeType", () => {
    render(
      <SourceFilterChips
        availableTypes={["manual", "google_drive"]}
        activeType={"manual"}
        onSelect={vi.fn()}
      />
    );
    // Find the manual chip (label could be "Manual" or similar)
    const manualBtn = screen.getByRole("button", { name: /manual/i });
    const isActive =
      manualBtn.getAttribute("aria-pressed") === "true" ||
      manualBtn.getAttribute("data-active") === "true" ||
      manualBtn.classList.contains("bg-primary") ||
      manualBtn.classList.contains("active");
    expect(isActive).toBe(true);
  });

  it("test_clicking_todos_calls_onSelect_with_null", () => {
    const onSelect = vi.fn();
    render(
      <SourceFilterChips
        availableTypes={["manual"]}
        activeType={"manual"}
        onSelect={onSelect}
      />
    );
    fireEvent.click(screen.getByRole("button", { name: /todos/i }));
    expect(onSelect).toHaveBeenCalledOnce();
    expect(onSelect).toHaveBeenCalledWith(null);
  });

  it("test_clicking_type_chip_calls_onSelect_with_type", () => {
    const onSelect = vi.fn();
    render(
      <SourceFilterChips
        availableTypes={["manual", "google_drive"]}
        activeType={null}
        onSelect={onSelect}
      />
    );
    // Click "Manual" chip
    const manualBtn = screen.getByRole("button", { name: /manual/i });
    fireEvent.click(manualBtn);
    expect(onSelect).toHaveBeenCalledOnce();
    expect(onSelect).toHaveBeenCalledWith("manual");
  });

  it("test_no_chips_for_types_not_in_availableTypes", () => {
    render(
      <SourceFilterChips
        availableTypes={["manual"]}
        activeType={null}
        onSelect={vi.fn()}
      />
    );
    // google_drive is NOT in availableTypes → should not appear
    expect(
      screen.queryByRole("button", { name: /google drive/i })
    ).not.toBeInTheDocument();
  });

  it("test_renders_all_types_when_all_provided", () => {
    render(
      <SourceFilterChips
        availableTypes={ALL_TYPES}
        activeType={null}
        onSelect={vi.fn()}
      />
    );
    // "Todos" + 5 type chips = 6
    const buttons = screen.getAllByRole("button");
    expect(buttons).toHaveLength(6);
  });
});
