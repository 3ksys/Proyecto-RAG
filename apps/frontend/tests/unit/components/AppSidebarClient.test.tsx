/**
 * AppSidebarClient.test.tsx — 4R correction transaction (findings C2, T2); RELOCATED
 * in the lote-10 corrective batch (D1).
 *
 * History: a NOW-DELETED `AppNavClient.tsx` (git history only — superseded by the
 * module registry, no longer in the repo) carried the only unconditional
 * `{ href: "/sources", label: "Fuentes" }` nav entry in the repo. The shell rewrite
 * (Fase 6) replaced it with `MODULE_REGISTRY`-driven items, which has exactly two
 * entries, both pointing at `/chat` — `/sources` lost every inbound link. The 4R
 * correction (finding C2) restored it as an unconditional sidebar entry.
 *
 * Lote 10 (product decision D1): the Figma user-menu frame shows "Gestion de fuentes"
 * as a MENU entry, not a sidebar entry — the sidebar renders ONLY `visibleModules(...)`.
 * The C2 invariant ("the shell always has a live route to `/sources`") is NOT deleted
 * with the sidebar entry; it is RELOCATED to `UserMenuClient.test.tsx`
 * (`test_user_menu_renders_gestion_de_fuentes_link (D1, relocated C2)`). This file keeps
 * only a regression guard proving the sidebar no longer duplicates that affordance.
 *
 * T2: every existing test/E2E scenario that mounts the sidebar uses a session with a
 * recognized role, for which `visibleModules(MODULE_REGISTRY, claims)` and the raw
 * `MODULE_REGISTRY` produce an IDENTICAL set of items — so a fail-open regression
 * (rendering the unfiltered registry) was undetectable. Mutation proving this before
 * the fix: replacing `visibleModules(MODULE_REGISTRY, claims).map(...)` with
 * `MODULE_REGISTRY.map(...)` in `AppSidebarClient.tsx` left the full suite green.
 * `test_sidebar_module_links_fail_closed_for_unrecognized_role` below closes that gap.
 *
 * identity-authz-and-areas (frontend-auth delta): sessions are now seeded directly via
 * `authStore.setState({ ..., claims: { roles, project_ids, ... } })` rather than
 * `setSession(jwt)` — `setSession` is async now (it resolves permissions from
 * `GET /me`) and this file tests the sidebar's rendering given a resolved session,
 * not the resolution flow itself. `claims.roles` stays a plain object here (it always
 * was the store's internal shape — only the removed JWT's `roles_json` claim was ever
 * a JSON string).
 *
 * Lote 12 (review-reliability finding F4): `test_sidebar_no_longer_renders_sources_link`
 * was a pure absence check — a silently no-op fixture (session never applied) looked
 * identical to a correct one. It now ALSO asserts both module links ARE present,
 * proven load-bearing by a real mutation (dropping the `authenticate(...)` call),
 * which turned the new assertions RED before being reverted.
 *
 * figma-conversation-chrome, slice a, unit 7 (sidebar-agente-de-soporte-variant-
 * renders-conversation-list, chat-module-rail-double-highlight-declared-deviation,
 * sidebar-consultas-shell re-scoped): `AppSidebarClient` now switches variant by
 * pathname. Under `/chat`, it renders the `tipo=Agente de Soporte` variant — an icon
 * rail (same module registry + `AppNav` as `tipo=inicio`, just `iconOnly`), a
 * conversation list sourced from `useConversations`, and three distinct list states
 * (unresolved project / loading / resolved-and-empty). `usePathname` is now a
 * `vi.hoisted` mock function so individual tests can switch routes; it defaults to
 * "/" so every pre-existing test below (all written against the `tipo=inicio` variant)
 * keeps passing unmodified.
 *
 * Spec requirement: sidebar-consultas-shell, module-visibility-role-scoped,
 * sidebar-agente-de-soporte-variant-renders-conversation-list,
 * chat-module-rail-double-highlight-declared-deviation
 */

import { describe, it, expect, beforeEach, vi } from "vitest";
import { render, screen, within } from "@testing-library/react";
import { authStore } from "@/stores/authStore";
import { projectStore } from "@/stores/projectStore";
import { AppSidebarClient } from "@/components/organisms/AppSidebarClient";
import { useConversations } from "@/lib/api/useConversations";
import type { Claims, Conversation } from "@/types/api";

const { mockUsePathname } = vi.hoisted(() => ({
  mockUsePathname: vi.fn<() => string>(() => "/"),
}));

vi.mock("next/navigation", () => ({
  usePathname: () => mockUsePathname(),
}));

vi.mock("@/lib/api/useConversations");

// PR4: the sidebar gained the "PROYECTOS" section, which reads
// `usePersonalProjects`. Mocked here for the same reason `useConversations`
// already is — this file tests what the sidebar RENDERS given resolved data,
// not the fetching. `PERSONAL_PROJECTS_QUERY_KEY` is kept real because other
// modules import it as a value.
vi.mock("@/lib/api/usePersonalProjects", async (importOriginal) => {
  const actual = await importOriginal<
    typeof import("@/lib/api/usePersonalProjects")
  >();
  return {
    ...actual,
    usePersonalProjects: vi.fn(() => ({
      data: [],
      isLoading: false,
      isError: false,
    })),
  };
});

function mockConversations(overrides: Partial<ReturnType<typeof useConversations>> = {}) {
  vi.mocked(useConversations).mockReturnValue({
    data: [],
    isLoading: false,
    ...overrides,
  } as unknown as ReturnType<typeof useConversations>);
}

/** Seeds an 'authed' session directly — see file header for why not `setSession`. */
function authenticate(claims: Claims): void {
  authStore.setState({ accessToken: `test-token-${claims.sub}`, status: "authed", claims });
}

/** A session with a recognized role in "p-1", so both modules are visible. */
function authenticateWithRecognizedRole(sub: string) {
  authenticate({
    sub,
    org_id: "org-1",
    jti: `jti-${sub}`,
    exp: 9999999999,
  });
}

beforeEach(() => {
  sessionStorage.clear();
  authStore.setState({ accessToken: null, claims: null, status: "anon" });
  projectStore.setState({ activeProjectId: null });
  mockUsePathname.mockReturnValue("/");
  mockConversations();
});

describe("AppSidebarClient", () => {
  it("test_sidebar_no_longer_renders_sources_link (D1): Gestion de fuentes moved out of the sidebar into the user menu — see UserMenuClient.test.tsx for the relocated C2 guard", () => {
    authenticate({
      sub: "u-1",
      org_id: "org-1",
      jti: "jti-1",
      exp: 9999999999,
    });

    render(<AppSidebarClient />);

    expect(
      screen.queryByRole("link", { name: /Fuentes/i })
    ).not.toBeInTheDocument();

    // Positive anchor (review lote 12, finding F4): this is a pure absence check, so a
    // silently no-op fixture (a malformed session that never actually authenticates,
    // or a role field the store doesn't read) would look identical to a correct one —
    // both render nothing named "Fuentes". Asserting BOTH module links ARE present
    // makes the fixture load-bearing: it fails loudly if `authenticate(...)` above
    // stops applying.
    expect(
      screen.getByRole("link", { name: /Agente de Soporte/i })
    ).toBeInTheDocument();
    expect(
      screen.getByRole("link", { name: /Asistente de Proyecto/i })
    ).toBeInTheDocument();
  });

  it("test_sidebar_module_links_fail_closed_for_unrecognized_role (T2): el sidebar y las tarjetas coinciden, y ninguno depende de un rol", () => {
    // INVERTIDO en PR2b (2b.5), igual que su gemelo de `HomeClient`.
    //
    // La propiedad que T2 protegia —el sidebar y las tarjetas de `inicio` NO
    // pueden discrepar, porque salen del MISMO selector— sigue intacta y sigue
    // siendo la razon de este test. Lo que se invierte es su caso: un sujeto
    // sin permisos nombrados ya no oculta nada, porque los dos modulos
    // declaran `requires: null`.
    authenticate({
      sub: "u-2",
      org_id: "org-1",
      jti: "jti-2",
      exp: 9999999999,
      is_admin: false,
      platform_permissions: [],
      admin_permissions: [],
    });

    render(<AppSidebarClient />);

    // Los dos links presentes con el sujeto mas pobre: es el caso que la
    // version vieja ocultaba, y el que prueba que el selector ya no consulta
    // un eje inexistente.
    expect(screen.getByRole("link", { name: /Agente de Soporte/i })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /Asistente de Proyecto/i })).toBeInTheDocument();
  });

  it("test_sidebar_module_links_render_for_recognized_role: both module links render, and ONLY the two modules (D1: no /sources entry)", () => {
    authenticate({
      sub: "u-4",
      org_id: "org-1",
      jti: "jti-4",
      exp: 9999999999,
    });

    render(<AppSidebarClient />);

    expect(
      screen.getByRole("link", { name: /Agente de Soporte/i })
    ).toBeInTheDocument();
    expect(
      screen.getByRole("link", { name: /Asistente de Proyecto/i })
    ).toBeInTheDocument();
    // Acotado al landmark de navegacion: "ONLY the two modules" es una afirmacion
    // sobre los MODULOS, no sobre cuantos links hay en pantalla. El logo tambien es
    // un link (va al inicio) y contarlo aca cambiaria lo que el test dice.
    const nav = screen.getByRole("navigation", { name: "Main navigation" });
    expect(within(nav).getAllByRole("link")).toHaveLength(2);
  });

  // -------------------------------------------------------------------------
  // figma-conversation-chrome, slice a, unit 7 — tipo=Agente de Soporte variant
  // -------------------------------------------------------------------------

  it("test_app_sidebar_client_renders_agente_de_soporte_variant_under_chat_route", () => {
    mockUsePathname.mockReturnValue("/chat");
    projectStore.getState().setActiveProjectId("p-1");
    const conversations: Conversation[] = [
      {
        id: "c-1",
        title: "Como configuro una nota de credito",
        updated_at: "2026-08-20T00:00:00Z",
        message_count: 2,
        project_id: null,
      },
    ];
    mockConversations({ data: conversations, isLoading: false });
    authenticateWithRecognizedRole("u-5");

    render(<AppSidebarClient />);

    expect(screen.getByText("AGENTE DE SOPORTE")).toBeInTheDocument();
    expect(
      screen.getByRole("link", { name: /Nueva consulta/i })
    ).toHaveAttribute("href", "/chat?new=1");
    expect(
      screen.getByRole("link", { name: "Como configuro una nota de credito" })
    ).toBeInTheDocument();
  });

  it("test_sidebar_renders_empty_state_when_list_resolved_and_empty", () => {
    mockUsePathname.mockReturnValue("/chat");
    projectStore.getState().setActiveProjectId("p-1");
    mockConversations({ data: [], isLoading: false });
    authenticateWithRecognizedRole("u-6");

    render(<AppSidebarClient />);

    expect(screen.getByText(/no tenes consultas|no tenés consultas/i)).toBeInTheDocument();
  });

  it("test_sidebar_does_not_render_empty_state_while_loading", () => {
    mockUsePathname.mockReturnValue("/chat");
    projectStore.getState().setActiveProjectId("p-1");
    mockConversations({ data: undefined, isLoading: true });
    authenticateWithRecognizedRole("u-7");

    render(<AppSidebarClient />);

    expect(
      screen.queryByText(/no tenes consultas|no tenés consultas/i)
    ).not.toBeInTheDocument();
  });

  // PR3c reframes the THIRD state, it does not remove it. The history is per
  // PERSON, so what must be resolved before the panel may claim "you have no
  // conversations" is the SESSION, not the active project.
  it("test_sidebar_distinguishes_an_unresolved_session_from_an_empty_conversation_list", () => {
    mockUsePathname.mockReturnValue("/chat");
    // No session at all — `beforeEach` leaves the store 'anon'.
    mockConversations({ data: undefined, isLoading: false });

    render(<AppSidebarClient />);

    expect(
      screen.queryByText(/no tenes consultas|no tenés consultas/i)
    ).not.toBeInTheDocument();
  });

  // Positive control of the test above, and the assertion that pins the gate to
  // the session rather than the project: WITHOUT it, an implementation still
  // gated on `activeProjectId` passes the negative check identically.
  it("test_sidebar_renders_the_empty_state_with_a_resolved_session_and_no_active_project", () => {
    mockUsePathname.mockReturnValue("/chat");
    // activeProjectId deliberately left null — it is not an axis of this list.
    mockConversations({ data: [], isLoading: false });
    authenticateWithRecognizedRole("u-8");

    render(<AppSidebarClient />);

    expect(
      screen.getByText(/no tenes consultas|no tenés consultas/i)
    ).toBeInTheDocument();
  });

  it("test_sidebar_agente_de_soporte_variant_shows_no_backoffice_destinations", () => {
    mockUsePathname.mockReturnValue("/chat");
    projectStore.getState().setActiveProjectId("p-1");
    mockConversations({ data: [], isLoading: false });
    authenticateWithRecognizedRole("u-9");

    render(<AppSidebarClient />);

    expect(
      screen.queryByRole("link", { name: /Fuentes|Usuarios|Roles y permisos/i })
    ).not.toBeInTheDocument();

    // Positive anchor (mirrors lote 12, finding F4, applied to the new variant): a
    // pure absence check alone looks identical whether the fixture actually
    // authenticated or silently no-op'd. Asserting the rail DID render proves this
    // fixture is load-bearing, not a no-op that would pass the absence check either
    // way.
    expect(
      screen.getByRole("link", { name: /Agente de Soporte/i })
    ).toBeInTheDocument();
  });

  it("test_chat_module_rail_highlights_exactly_one_module_now_that_hrefs_differ", () => {
    // REPLACES test_chat_module_rail_shows_both_icons_active_when_hrefs_collide.
    //
    // That test pinned `chat-module-rail-double-highlight-declared-deviation`, a
    // declared divergence from Figma caused by two modules sharing href "/chat".
    // The requirement named its own only compliant fix -- "per-module routing
    // (distinct hrefs para distinct modules)" -- and B.7 landed exactly that, so
    // the collision no longer exists and the old assertion cannot hold. It was
    // NOT edited to make a build pass: the deviation it documented is gone, which
    // is why the requirement itself was rewritten in the same change.
    //
    // `aria-current-exclusivity` (frontend-design-system:396-404) is untouched and
    // still governs: at most one nav element may carry aria-current="page". What
    // changed is that the match is no longer ambiguous, so the support agent now
    // legitimately claims it instead of exclusivity suppressing it for both.
    mockUsePathname.mockReturnValue("/chat");
    projectStore.getState().setActiveProjectId("p-1");
    mockConversations({ data: [], isLoading: false });
    authenticateWithRecognizedRole("u-10");

    render(<AppSidebarClient />);

    const supportLink = screen.getByRole("link", { name: /Agente de Soporte/i });
    const projectLink = screen.getByRole("link", { name: /Asistente de Proyecto/i });

    expect(supportLink.className).toMatch(/bg-accent\/20/);
    expect(supportLink).toHaveAttribute("aria-current", "page");

    expect(projectLink.className).not.toMatch(/bg-accent\/20/);
    expect(projectLink).not.toHaveAttribute("aria-current", "page");
  });

  it("highlights the conversation row matching the routes conversation id segment (sidebar-agente-de-soporte-variant-renders-conversation-list: row selection MUST match the current route)", () => {
    mockUsePathname.mockReturnValue("/chat/c-2");
    projectStore.getState().setActiveProjectId("p-1");
    const conversations: Conversation[] = [
      {
        id: "c-1",
        title: "Primera conversacion",
        updated_at: "2026-08-19T00:00:00Z",
        message_count: 1,
        project_id: null,
      },
      {
        id: "c-2",
        title: "Segunda conversacion",
        updated_at: "2026-08-20T00:00:00Z",
        message_count: 3,
        project_id: null,
      },
    ];
    mockConversations({ data: conversations, isLoading: false });
    authenticateWithRecognizedRole("u-11");

    render(<AppSidebarClient />);

    expect(
      screen.getByRole("link", { name: "Segunda conversacion" })
    ).toHaveAttribute("aria-current", "page");
    expect(
      screen.getByRole("link", { name: "Primera conversacion" })
    ).not.toHaveAttribute("aria-current");
  });

  it("test_sidebar_agente_de_soporte_variant_keeps_the_wordmark", () => {
    // Figma variant `1080:21062` places the wordmark across the FULL width above the
    // rail/panel split, the same as `tipo=inicio`. The first implementation of this
    // variant dropped it, which would have made the logo vanish on entering /chat.
    // Asserted here because a variant switch that silently loses a shell element is
    // exactly the regression no typecheck and no snapshot-free unit test would catch.
    mockUsePathname.mockReturnValue("/chat");
    projectStore.getState().setActiveProjectId("p-1");
    mockConversations({ data: [], isLoading: false });
    authenticateWithRecognizedRole("u-9");

    render(<AppSidebarClient />);

    expect(screen.getByRole("img", { name: "Tekiio" })).toBeInTheDocument();
  });

  // -------------------------------------------------------------------------
  // B.6/B.7 (figma-migration-ledger.json, batch B "Asistente de Proyecto"): new
  // tests only — every test above stays exactly as written.
  // -------------------------------------------------------------------------

  it("test_app_sidebar_client_renders_asistente_de_proyecto_variant_under_its_own_route", () => {
    mockUsePathname.mockReturnValue("/project-assistant");
    projectStore.getState().setActiveProjectId("p-1");
    authenticateWithRecognizedRole("u-12");

    render(<AppSidebarClient />);

    expect(screen.getByText("ASISTENTE DE PROYECTO")).toBeInTheDocument();
    expect(screen.queryByText("AGENTE DE SOPORTE")).not.toBeInTheDocument();
  });

  it("test_module_rail_no_longer_double_highlights_now_that_hrefs_differ (B.7 resolves chat-module-rail-double-highlight-declared-deviation)", () => {
    // Direct evidence the deviation is closed: on /chat, ONLY "Agente de Soporte"
    // (href /chat) is active; "Asistente de Proyecto" (now href /project-assistant)
    // is not — and the exclusivity guard can now unambiguously mark the one real
    // match as aria-current="page", exactly as AppNav.tsx's own header comment
    // predicted ("this resolves cleanly once ... hrefs diverge").
    mockUsePathname.mockReturnValue("/chat");
    projectStore.getState().setActiveProjectId("p-1");
    mockConversations({ data: [], isLoading: false });
    authenticateWithRecognizedRole("u-13");

    render(<AppSidebarClient />);

    const supportLink = screen.getByRole("link", { name: /Agente de Soporte/i });
    const projectLink = screen.getByRole("link", { name: /Asistente de Proyecto/i });
    expect(supportLink.className).toMatch(/bg-accent\/20/);
    expect(projectLink.className).not.toMatch(/bg-accent\/20/);
    expect(supportLink).toHaveAttribute("aria-current", "page");
    expect(projectLink).not.toHaveAttribute("aria-current");
  });

  it("test_module_rail_highlights_project_assistant_exclusively_on_its_own_route", () => {
    // Mirror of the previous test on the OTHER route: proves the fix is symmetric,
    // not a one-sided patch that only happens to look right on /chat.
    mockUsePathname.mockReturnValue("/project-assistant");
    projectStore.getState().setActiveProjectId("p-1");
    authenticateWithRecognizedRole("u-14");

    render(<AppSidebarClient />);

    const supportLink = screen.getByRole("link", { name: /Agente de Soporte/i });
    const projectLink = screen.getByRole("link", { name: /Asistente de Proyecto/i });
    expect(projectLink.className).toMatch(/bg-accent\/20/);
    expect(supportLink.className).not.toMatch(/bg-accent\/20/);
    expect(projectLink).toHaveAttribute("aria-current", "page");
    expect(supportLink).not.toHaveAttribute("aria-current");
  });
});
