/**
 * ProjectTitleClient.test.tsx — Strict TDD (RED first).
 *
 * B.8 (figma-migration-ledger.json, batch B "Asistente de Proyecto", frame
 * `1873:17376`, "navbar tipo=solo proyecto"): the navbar's left slot on the
 * project-assistant route — shows "Proyecto: {name}" with NO conversation title,
 * unlike `ConversationTitleClient` (`tipo=solo nombre`/`tipo=editar nombre`).
 *
 * Mocking convention mirrors `ConversationTitleClient.test.tsx`/
 * `AppSidebarClient.test.tsx` (mock the DATA hook, not the component):
 * `useProjects` is mocked at the module boundary, `useActiveProjectId` is driven
 * through the real `projectStore` singleton (same convention `AppSidebarClient`'s
 * own tests use for `activeProjectId`).
 */

import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen } from "@testing-library/react";
import { projectStore } from "@/stores/projectStore";
import { ProjectTitleClient } from "@/components/organisms/ProjectTitleClient";
import { useProjects } from "@/lib/api/useProjects";

vi.mock("@/lib/api/useProjects");

function mockProjects(data: Array<{ id: string; name: string }> | undefined) {
  vi.mocked(useProjects).mockReturnValue({
    data,
    isLoading: false,
  } as unknown as ReturnType<typeof useProjects>);
}

beforeEach(() => {
  projectStore.setState({ activeProjectId: null });
  mockProjects([]);
});

describe("ProjectTitleClient", () => {
  it("test_renders_the_active_projects_name_with_a_proyecto_label", () => {
    projectStore.getState().setActiveProjectId("p-1");
    mockProjects([{ id: "p-1", name: "Ripio" }]);

    render(<ProjectTitleClient />);

    expect(screen.getByText(/Proyecto:/)).toBeInTheDocument();
    expect(screen.getByText("Ripio")).toBeInTheDocument();
  });

  it("test_renders_a_different_active_projects_name (triangulation)", () => {
    projectStore.getState().setActiveProjectId("p-2");
    mockProjects([
      { id: "p-1", name: "Ripio" },
      { id: "p-2", name: "Tienda Nube" },
    ]);

    render(<ProjectTitleClient />);

    expect(screen.getByText("Tienda Nube")).toBeInTheDocument();
    expect(screen.queryByText("Ripio")).not.toBeInTheDocument();
  });

  it("test_renders_nothing_when_no_project_is_active", () => {
    // activeProjectId stays null (beforeEach default) — nothing to label yet,
    // mirroring ConversationTitleClient's `if (!conversation) return null`.
    const { container } = render(<ProjectTitleClient />);
    expect(container).toBeEmptyDOMElement();
  });

  it("test_falls_back_to_the_raw_project_id_when_the_name_has_not_resolved_yet", () => {
    projectStore.getState().setActiveProjectId("p-3");
    mockProjects([]);

    render(<ProjectTitleClient />);

    expect(screen.getByText("p-3")).toBeInTheDocument();
  });
});
