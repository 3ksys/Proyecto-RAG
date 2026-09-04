/**
 * sidebar-pinned-projects.test.tsx — Strict TDD (RED first). PR4, frontend.
 *
 * The sidebar's "PROYECTOS" section.
 *
 * A SECTION, NOT A THIRD MODULE
 * -------------------------------
 * The requirement (§6.3.5) describes the sidebar listing projects under a
 * "PROYECTOS" heading. `MODULE_REGISTRY` still has exactly two entries, and
 * this file asserts that too — a project section that quietly became a module
 * would change the icon rail on every route.
 *
 * THE FILTER IS CLIENT-SIDE, OVER THE SAME LIST
 * -----------------------------------------------
 * The hook is mocked to return pinned AND unpinned projects, so an
 * implementation that rendered whatever it was handed FAILS. That is the
 * property under test: one source, filtered, rather than a dedicated "pinned"
 * endpoint whose answer could disagree with the projects screen's.
 *
 * Spec requirement: personal-projects §fijar-proyecto-es-personal-y-observable
 *   Scenario: fijar un proyecto lo muestra en el sidebar
 *     _Verificación vitest:_ `sidebar lists only pinned projects`
 */

import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen, within } from "@testing-library/react";
import { authStore } from "@/stores/authStore";
import { AppSidebarClient } from "@/components/organisms/AppSidebarClient";
import { useConversations } from "@/lib/api/useConversations";
import { usePersonalProjects } from "@/lib/api/usePersonalProjects";
import { MODULE_REGISTRY } from "@/lib/navigation/modules";
import type { Claims, PersonalProject } from "@/types/api";

const { mockUsePathname } = vi.hoisted(() => ({
  mockUsePathname: vi.fn<() => string>(() => "/"),
}));

vi.mock("next/navigation", () => ({
  usePathname: () => mockUsePathname(),
}));

vi.mock("@/lib/api/useConversations");
vi.mock("@/lib/api/usePersonalProjects", async (importOriginal) => {
  // `PERSONAL_PROJECTS_QUERY_KEY` is a real export other modules import; only
  // the hook is replaced.
  const actual = await importOriginal<
    typeof import("@/lib/api/usePersonalProjects")
  >();
  return { ...actual, usePersonalProjects: vi.fn() };
});

const PINNED_A: PersonalProject = {
  id: "pp-a",
  name: "Migración de datos",
  pinned: true,
  updated_at: "2026-09-01T10:00:00Z",
};
const PINNED_B: PersonalProject = {
  id: "pp-b",
  name: "Reclamos",
  pinned: true,
  updated_at: "2026-08-15T10:00:00Z",
};
const UNPINNED: PersonalProject = {
  id: "pp-c",
  name: "Onboarding",
  pinned: false,
  updated_at: "2026-09-02T10:00:00Z",
};

function mockProjects(projects: PersonalProject[], overrides = {}) {
  vi.mocked(usePersonalProjects).mockReturnValue({
    data: projects,
    isLoading: false,
    isError: false,
    ...overrides,
  } as unknown as ReturnType<typeof usePersonalProjects>);
}

function claims(): Claims {
  return {
    sub: "u-1",
    org_id: "org-1",
    jti: "jti-1",
    exp: 9999999999,
    is_admin: false,
    platform_permissions: ["crear_proyectos"],
    admin_permissions: [],
  };
}

beforeEach(() => {
  vi.clearAllMocks();
  mockUsePathname.mockReturnValue("/");
  authStore.setState({ accessToken: "tok", status: "authed", claims: claims() });
  vi.mocked(useConversations).mockReturnValue({
    data: [],
    isLoading: false,
  } as unknown as ReturnType<typeof useConversations>);
  mockProjects([UNPINNED, PINNED_A, PINNED_B]);
});

describe("sidebar — PROYECTOS section", () => {
  // Scenario: fijar un proyecto lo muestra en el sidebar
  // _Verificación vitest:_ `sidebar lists only pinned projects`
  it("sidebar lists only pinned projects", () => {
    render(<AppSidebarClient />);

    const section = screen.getByRole("region", { name: /proyectos/i });
    const listed = within(section)
      .getAllByTestId("sidebar-pinned-project")
      .map((el) => el.textContent);

    expect(listed).toEqual([PINNED_A.name, PINNED_B.name]);
    expect(within(section).queryByText(UNPINNED.name)).not.toBeInTheDocument();
  });

  /**
   * The negative control of the test above. Without it, an implementation that
   * renders NOTHING passes "the unpinned one is absent" perfectly, and the
   * absence assertion is the one most likely to be silently vacuous.
   */
  it("renders the section empty-handed rather than listing anything when nothing is pinned", () => {
    mockProjects([UNPINNED]);
    render(<AppSidebarClient />);

    expect(
      screen.queryAllByTestId("sidebar-pinned-project")
    ).toHaveLength(0);
    expect(screen.queryByText(UNPINNED.name)).not.toBeInTheDocument();
  });

  /**
   * The order is the list's own — `updated_at` DESC as the hook returns it —
   * and NOT re-sorted between pinned projects. §7.4 declares that criterion
   * out of scope and forbids inventing it in apply, so `UNPINNED` being the
   * most recent of the three must not promote anything and the two pinned ones
   * must keep their relative order.
   */
  it("preserves the list order between pinned projects instead of inventing one", () => {
    mockProjects([PINNED_B, UNPINNED, PINNED_A]);
    render(<AppSidebarClient />);

    const listed = screen
      .getAllByTestId("sidebar-pinned-project")
      .map((el) => el.textContent);

    expect(listed).toEqual([PINNED_B.name, PINNED_A.name]);
  });

  it("keeps the module registry at two modules — the section is not a third one", () => {
    render(<AppSidebarClient />);

    expect(MODULE_REGISTRY).toHaveLength(2);
    for (const mod of MODULE_REGISTRY) {
      expect(
        screen.getByRole("link", { name: new RegExp(mod.label, "i") })
      ).toBeInTheDocument();
    }
  });

  it("renders no section at all while the projects query is still loading", () => {
    mockProjects([], { isLoading: true, data: undefined });
    render(<AppSidebarClient />);

    expect(
      screen.queryByRole("region", { name: /proyectos/i })
    ).not.toBeInTheDocument();
  });
});
