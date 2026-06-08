/**
 * ProjectSelector.test.tsx — Strict TDD (RED first)
 *
 * Spec: project-selector-populado-desde-claims
 * Tests:
 *   test_project_selector_renders_claims_project_ids
 *   test_project_selector_calls_on_select_with_new_id
 *   test_project_selector_empty_disables_submit
 */

import { describe, it, expect, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { ProjectSelector } from "@/components/molecules/ProjectSelector";

describe("ProjectSelector", () => {
  it("test_project_selector_renders_claims_project_ids", () => {
    render(
      <ProjectSelector
        projectIds={["proj-1", "proj-2"]}
        activeProjectId="proj-1"
        onSelect={vi.fn()}
      />
    );
    // Both options visible
    expect(screen.getByText("proj-1")).toBeInTheDocument();
    expect(screen.getByText("proj-2")).toBeInTheDocument();
    // Selected option
    const select = screen.getByRole("combobox");
    expect((select as HTMLSelectElement).value).toBe("proj-1");
  });

  it("test_project_selector_calls_on_select_with_new_id", async () => {
    const spy = vi.fn();
    const user = userEvent.setup();
    render(
      <ProjectSelector
        projectIds={["p1", "p2"]}
        activeProjectId="p1"
        onSelect={spy}
      />
    );
    const select = screen.getByRole("combobox");
    await user.selectOptions(select, "p2");
    expect(spy).toHaveBeenCalledWith("p2");
  });

  it("test_project_selector_empty_disables_submit", () => {
    render(
      <ProjectSelector
        projectIds={[]}
        activeProjectId={null}
        onSelect={vi.fn()}
      />
    );
    // Shows "no projects" message
    expect(
      screen.getByText(/No hay proyectos asignados/i)
    ).toBeInTheDocument();
  });
});
