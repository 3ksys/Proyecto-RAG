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
 * `useCollections` is mocked at the module boundary, `useActiveCollectionId` is driven
 * through the real `collectionStore` singleton (same convention `AppSidebarClient`'s
 * own tests use for `activeCollectionId`).
 */

import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen } from "@testing-library/react";
import { collectionStore } from "@/stores/collectionStore";
import { ProjectTitleClient } from "@/components/organisms/ProjectTitleClient";
import { useCollections } from "@/lib/api/useCollections";

vi.mock("@/lib/api/useCollections");

function mockProjects(data: Array<{ id: string; name: string }> | undefined) {
  vi.mocked(useCollections).mockReturnValue({
    data,
    isLoading: false,
  } as unknown as ReturnType<typeof useCollections>);
}

beforeEach(() => {
  collectionStore.setState({ activeCollectionId: null });
  mockProjects([]);
});

describe("ProjectTitleClient", () => {
  it("test_renders_the_active_projects_name_with_a_proyecto_label", () => {
    collectionStore.getState().setActiveCollectionId("p-1");
    mockProjects([{ id: "p-1", name: "Ripio" }]);

    render(<ProjectTitleClient />);

    expect(screen.getByText(/Proyecto:/)).toBeInTheDocument();
    expect(screen.getByText("Ripio")).toBeInTheDocument();
  });

  it("test_renders_a_different_active_projects_name (triangulation)", () => {
    collectionStore.getState().setActiveCollectionId("p-2");
    mockProjects([
      { id: "p-1", name: "Ripio" },
      { id: "p-2", name: "Tienda Nube" },
    ]);

    render(<ProjectTitleClient />);

    expect(screen.getByText("Tienda Nube")).toBeInTheDocument();
    expect(screen.queryByText("Ripio")).not.toBeInTheDocument();
  });

  it("test_renders_nothing_when_no_project_is_active", () => {
    // activeCollectionId stays null (beforeEach default) — nothing to label yet,
    // mirroring ConversationTitleClient's `if (!conversation) return null`.
    const { container } = render(<ProjectTitleClient />);
    expect(container).toBeEmptyDOMElement();
  });

  it("test_falls_back_to_the_raw_project_id_when_the_name_has_not_resolved_yet", () => {
    collectionStore.getState().setActiveCollectionId("p-3");
    mockProjects([]);

    render(<ProjectTitleClient />);

    expect(screen.getByText("p-3")).toBeInTheDocument();
  });
});
