/**
 * AppTopBarClient.test.tsx — Strict TDD (RED first). Fase 6 (WU-6).
 *
 * MOVED here from `tests/unit/AppTopBar.test.tsx` (lote 13, finding #11 of the 4R
 * readability follow-up): this file exercises `AppTopBarClient` — the layer that
 * actually reads `authStore.claims.roles` / `collectionStore.activeCollectionId` and derives
 * the identity block — but used to live at `tests/unit/AppTopBar.test.tsx`, never
 * importing or rendering the PURE `AppTopBar` organism it was named after.
 * `AppSidebar.test.tsx` had the inverse problem (only ever rendered the pure
 * organism). Convention now applied to BOTH pairs, documented in both files: the pure
 * organism's test lives at `tests/unit/{Name}.test.tsx`; its client adapter's test
 * lives at `tests/unit/components/{Name}Client.test.tsx` (matching where
 * `AppSidebarClient.test.tsx` already lived). See `tests/unit/AppTopBar.test.tsx` for
 * the pure-organism half of this pair.
 *
 * Same singleton-store convention as `tests/unit/lib/auth/AuthGuard.test.tsx` /
 * `useCan.hook.test.tsx` (direct `authStore.setState`, no mock). identity-authz-and-
 * areas: sessions are seeded directly (not `setSession(jwt)`, now async/GET-/me-backed)
 * — this file tests rendering given a resolved session, not the resolution flow.
 *
 * figma-conversation-chrome, slice a, unit 9 (navbar-conversation-title-renders-in-
 * left-slot): `AppTopBarClient` now reads `usePathname()` (the `/chat` prefix; the
 * sidebar's own gate on it was retired by chat-shell-unificado) and only
 * composes `ConversationTitleClient` into `AppTopBar.leftSlot` on a conversation
 * route. `usePathname`/`useSearchParams` are `vi.hoisted` mocks (same pattern as
 * `AppSidebarClient.test.tsx`) defaulting to `"/"` and an empty query string, so
 * every pre-existing test below keeps passing unmodified. `useLatestConversation` is
 * mocked too, since `ConversationTitleClient` renders for real here — this file only
 * mocks the DATA hook, not the component, per the codebase's established convention.
 *
 * Spec requirement: navbar-replaces-legacy-header, navbar-conversation-title-renders-in-left-slot
 */

import { describe, it, expect, beforeEach, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import { authStore } from "@/stores/authStore";
import { collectionStore } from "@/stores/collectionStore";
import { AppTopBarClient } from "@/components/organisms/AppTopBarClient";
import { useLatestConversation } from "@/lib/api/useLatestConversation";
import type { Claims } from "@/types/api";
import { useCollections } from "@/lib/api/useCollections";

const { mockUsePathname, mockUseSearchParams } = vi.hoisted(() => ({
  mockUsePathname: vi.fn<() => string>(() => "/"),
  mockUseSearchParams: vi.fn<() => URLSearchParams>(() => new URLSearchParams()),
}));

vi.mock("next/navigation", () => ({
  usePathname: () => mockUsePathname(),
  useSearchParams: () => mockUseSearchParams(),
}));

vi.mock("@/lib/api/useConversations");
vi.mock("@/lib/api/useLatestConversation");
vi.mock("@/lib/api/useRenameConversation");
// hide-chat-collection-selector: AppTopBarClient no longer composes the retired
// ProjectTitleClient, so nothing here calls useCollections. The mock is KEPT so
// `test_project_assistant_top_bar_renders_no_collection_label` can seed a named
// collection to NOT render, and so a regression that re-imports the hook gets data
// instead of a missing-QueryClient crash.
vi.mock("@/lib/api/useCollections");

beforeEach(() => {
  sessionStorage.clear();
  authStore.setState({ accessToken: null, claims: null, status: "anon" });
  collectionStore.setState({ activeCollectionId: null });
  mockUsePathname.mockReturnValue("/");
  mockUseSearchParams.mockReturnValue(new URLSearchParams());
  vi.mocked(useLatestConversation).mockReturnValue({
    data: null,
    isLoading: false,
  } as unknown as ReturnType<typeof useLatestConversation>);
  vi.mocked(useCollections).mockReturnValue({
    data: [],
    isLoading: false,
  } as unknown as ReturnType<typeof useCollections>);
});

/** Seeds an 'authed' session directly — see file header for why not `setSession`. */
function authenticate(claims: Claims): void {
  authStore.setState({ accessToken: `test-token-${claims.sub}`, status: "authed", claims });
}

// Scenario: el navbar renderiza el literal de rol existente del usuario autenticado
// _Verificacion vitest:_ test_navbar_renders_existing_role_literal
describe("AppTopBarClient", () => {
  it("test_navbar_renders_existing_role_literal", () => {
    // Conserva el NOMBRE porque conserva la propiedad —la etiqueta sale de la
    // sesion real y nunca se inventa— y cambia el literal, que es lo que PR2b
    // reemplazo: la etiqueta ya no es un rol del enum sino el SUJETO
    // (`<Area> — <alias o Nivel N>`, o "Administrador").
    authenticate({
      sub: "u-1",
      org_id: "org-1",
      name: "Ana García",
      jti: "jti-xyz",
      exp: 9999999999,
      is_admin: false,
      level: {
        area_id: "a-1",
        area_name: "Tecnología",
        level_number: 2,
        alias: "Jefatura",
      },
    });
    collectionStore.getState().setActiveCollectionId("p-1");

    render(<AppTopBarClient />);

    // El sujeto REAL, nunca uno inventado (el "Soporte técnico" del Figma era
    // copy de mock y sigue sin poder renderizarse).
    expect(screen.getByText(/Rol: Tecnología — Jefatura/)).toBeInTheDocument();
    expect(screen.queryByText(/Soporte técnico/i)).not.toBeInTheDocument();
    expect(screen.queryByText(/Analista/i)).not.toBeInTheDocument();
    expect(screen.getByText("Ana García")).toBeInTheDocument();
  });

  it("omits the role line when the role is ambiguous (no active project, multiple memberships)", () => {
    authenticate({
      sub: "u-1",
      org_id: "org-1",
      name: "Zeus",
      jti: "jti-xyz",
      exp: 9999999999,
    });
    // No active project selected -> ambiguous, roleLabel omits the line.

    render(<AppTopBarClient />);

    expect(screen.getByText("Zeus")).toBeInTheDocument();
    expect(screen.queryByText(/^Rol:/)).not.toBeInTheDocument();
  });

  it("test_navbar_left_slot_renders_conversation_title_on_a_conversation_route: leftSlot receives ConversationTitleClient on a /chat route, not on an unrelated one", () => {
    collectionStore.getState().setActiveCollectionId("p-1");
    vi.mocked(useLatestConversation).mockReturnValue({
      data: {
        id: "c-1",
        title: "Acordes de guitarra",
        updated_at: "2026-08-21T10:00:00Z",
        message_count: 2,
      },
      isLoading: false,
    } as unknown as ReturnType<typeof useLatestConversation>);
    mockUsePathname.mockReturnValue("/chat");

    render(<AppTopBarClient />);

    expect(screen.getByText("Acordes de guitarra")).toBeInTheDocument();
  });

  it("does not render a conversation title outside a conversation route", () => {
    collectionStore.getState().setActiveCollectionId("p-1");
    vi.mocked(useLatestConversation).mockReturnValue({
      data: {
        id: "c-1",
        title: "Acordes de guitarra",
        updated_at: "2026-08-21T10:00:00Z",
        message_count: 2,
      },
      isLoading: false,
    } as unknown as ReturnType<typeof useLatestConversation>);
    mockUsePathname.mockReturnValue("/sources");

    render(<AppTopBarClient />);

    expect(screen.queryByText("Acordes de guitarra")).not.toBeInTheDocument();
  });

  // -------------------------------------------------------------------------
  // hide-chat-collection-selector (frontend-app-shell
  // §la-barra-superior-del-asistente-de-proyecto-no-nombra-una-coleccion).
  //
  // REPLACES the two B.8 tests (`test_navbar_left_slot_renders_project_title_on_
  // the_project_assistant_route` and "does not render a project title outside the
  // project-assistant route"): they asserted the "Proyecto: {name}" label that
  // `ProjectTitleClient` rendered from `activeCollectionId`. That label named a
  // collection that changes nothing — `ProjectAssistantPanel` is a mock — and the
  // only control that could change it was the chat "Colección" dropdown this
  // change removes, so it would have stayed pinned to the first collection.
  // -------------------------------------------------------------------------

  it("test_project_assistant_top_bar_renders_no_collection_label", () => {
    authenticate({
      sub: "u-1",
      org_id: "org-1",
      name: "Ana García",
      jti: "jti-xyz",
      exp: 9999999999,
    });
    // The GIVEN that used to produce the label, asserted rather than assumed: an
    // active collection whose name resolves.
    collectionStore.getState().setActiveCollectionId("p-1");
    expect(collectionStore.getState().activeCollectionId).toBe("p-1");
    vi.mocked(useCollections).mockReturnValue({
      data: [{ id: "p-1", name: "Ripio" }],
      isLoading: false,
    } as unknown as ReturnType<typeof useCollections>);
    mockUsePathname.mockReturnValue("/project-assistant");

    render(<AppTopBarClient />);

    // Anchor: the bar itself rendered, so the negatives below are not vacuous.
    expect(screen.getByRole("banner")).toBeInTheDocument();
    expect(screen.getByText("Ana García")).toBeInTheDocument();
    // Neither the label nor the collection's name, nor its raw id fallback.
    expect(screen.queryByText(/Proyecto:/)).not.toBeInTheDocument();
    expect(screen.queryByText("Ripio")).not.toBeInTheDocument();
    expect(screen.queryByText("p-1")).not.toBeInTheDocument();
  });
});
