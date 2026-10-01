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
import { screen, within } from "@testing-library/react";
// rebrand-tekiio-ui B8: rows/cards below read their copy through next-intl.
import { renderWithIntl as render } from "@/tests/unit/helpers/intl";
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
   *
   * WHICH IS EXACTLY WHAT THIS TEST USED TO BE. It asserted only absences —
   * zero rows, no unpinned name — so "renders the section" was in its name and
   * nowhere in its body, and TWO mutations survived it, both of which leave the
   * user with neither a section nor an explanation:
   *
   *   1. `SidebarPinnedProjects` returning `null` instead of its empty state.
   *   2. `AppSidebar`'s `pinnedProjects !== undefined` becoming
   *      `pinnedProjects?.length`, which collapses `undefined` (query
   *      unresolved) into `[]` (resolved, nothing pinned) — the three-state
   *      distinction `AppSidebar`'s own props docstring declares normative, and
   *      the one `renders no section at all while ... loading` below depends on.
   *
   * The positive assertions come FIRST on purpose: an absence proves nothing
   * until something is known to be present.
   */
  it("renders the section empty-handed rather than listing anything when nothing is pinned", () => {
    mockProjects([UNPINNED]);
    render(<AppSidebarClient />);

    const section = screen.getByRole("region", { name: /proyectos/i });
    expect(
      within(section).getByText(/fijá un proyecto para verlo acá/i)
    ).toBeInTheDocument();

    expect(
      within(section).queryAllByTestId("sidebar-pinned-project")
    ).toHaveLength(0);
    expect(within(section).queryByText(UNPINNED.name)).not.toBeInTheDocument();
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

  /**
   * PR6. The pinned rows became links to `/projects/{id}`. Pinning exists so a
   * project is REACHABLE from anywhere, and until the detail screen landed
   * there was nowhere for the row to go; that premise is now false.
   *
   * Navigating to `/projects/{id}` from `/projects/{id}` is a NO-OP, and that
   * is correct here rather than the "Nueva consulta" defect this repo reported
   * twice. That bug was an ACTION whose whole job was resetting panel state a
   * same-URL navigation never resets. This screen derives everything it shows
   * from the route segment and its two queries, so arriving at the page you are
   * already on leaves it in exactly the state it should be in.
   */
  it("links each pinned project to its detail screen", () => {
    mockProjects([PINNED_A, UNPINNED, PINNED_B]);
    render(<AppSidebarClient />);

    const section = screen.getByRole("region", { name: /proyectos/i });
    const link = within(section).getByRole("link", { name: PINNED_A.name });

    expect(link).toHaveAttribute("href", `/projects/${PINNED_A.id}`);
  });

  // PR6-C: the redesigned `inicio` variant no longer renders a module nav at
  // all (that moved to the `/chat` icon rail only) — the "PROYECTOS section
  // renders alongside the two module links" half of this test no longer
  // applies, since there IS no module link on this route anymore. What
  // survives is the structural invariant §6.3.5 actually protects: the
  // registry itself never grew a third entry for this section.
  it("keeps the module registry at two modules — the PROYECTOS section is not a third one", () => {
    render(<AppSidebarClient />);

    expect(MODULE_REGISTRY).toHaveLength(2);
    expect(screen.getByText("PROYECTOS")).toBeInTheDocument();
  });

  it("renders no section at all while the projects query is still loading", () => {
    mockProjects([], { isLoading: true, data: undefined });
    render(<AppSidebarClient />);

    expect(
      screen.queryByRole("region", { name: /proyectos/i })
    ).not.toBeInTheDocument();
  });
});
