/**
 * app-layout.test.tsx — Strict TDD (RED first). Fase 6 (WU-6), task 6.6/6.13.
 *
 * Threat-matrix scenario from design.md ("Frontera de ruta/guard"): `AuthGuard` MUST
 * wrap the ENTIRE shell (sidebar + topbar + main), not just `<main>` — otherwise an
 * anonymous visitor would see a flash of chrome that renders the (nonexistent) user's
 * module list and identity before the redirect fires. Same singleton-store convention
 * as `AuthGuard.test.tsx` (direct `authStore.setState`, mocked `next/navigation`).
 *
 * Spec requirement: navbar-replaces-legacy-header (threat matrix, "Frontera de ruta/guard")
 */

import { describe, it, expect, beforeEach, vi } from "vitest";
import { screen } from "@testing-library/react";
// rebrand-tekiio-ui B8: rows/cards below read their copy through next-intl.
import { renderWithIntl as render } from "@/tests/unit/helpers/intl";
import { authStore } from "@/stores/authStore";
import { toastStore } from "@/stores/toastStore";
import { makeJwt } from "@/tests/unit/helpers/jwt";

// ---------------------------------------------------------------------------
// Mock next/navigation — AuthGuard needs useRouter, AppSidebarClient needs usePathname
// ---------------------------------------------------------------------------

vi.mock("next/navigation", () => ({
  useRouter: () => ({ replace: vi.fn(), push: vi.fn() }),
  usePathname: () => "/chat",
  // The shell now reads the `?new=1` intent, so the mock must export this or the
  // whole layout throws on mount rather than failing an assertion.
  useSearchParams: () => new URLSearchParams(),
}));

// The sidebar gained a REAL `useQuery` when the conversation list landed, so any
// test that mounts the shell needs it stubbed or it throws "No QueryClient set".
// Stubbing the hook is preferred over wrapping in a provider: this file tests the
// shell's composition, not data fetching.
vi.mock("@/lib/api/useConversations", () => ({
  useConversations: () => ({ data: [], isLoading: false, isError: false }),
}));

// The navbar's conversation title resolves the active conversation through a second
// real query, so the shell needs BOTH stubbed. Found by running the full suite: the
// targeted runs never mounted the layout, which is exactly the blind spot a
// per-slice targeted set has.
vi.mock("@/lib/api/useLatestConversation", () => ({
  useLatestConversation: () => ({ data: null, isLoading: false, isError: false }),
}));

// And a third: the inline-rename mutation calls `useQueryClient` internally, so it
// throws on mount too. Three stubs rather than a real provider keeps this a
// composition test that never touches the network — but note the fragility: a fourth
// query in the shell breaks this file again. If that happens, wrap in a provider
// instead of adding a fourth stub.
vi.mock("@/lib/api/useRenameConversation", () => ({
  useRenameConversation: () => ({ mutate: () => {}, isPending: false }),
}));

// PR4 adds the fourth: the sidebar's "PROYECTOS" section reads
// `usePersonalProjects`. The note above says to wrap in a provider instead of
// adding a fourth stub — that advice is INCOMPLETE, and following it alone
// would make this file worse: a provider satisfies `useQueryClient`, but the
// query would then RUN, and `usePersonalProjects` is `enabled` on the token
// this file seeds. A composition test would start issuing a real `fetch`. The
// stub is what keeps it off the network; the provider only moves the failure.
vi.mock("@/lib/api/usePersonalProjects", () => ({
  PERSONAL_PROJECTS_QUERY_KEY: ["personal-projects"],
  usePersonalProjects: () => ({ data: [], isLoading: false, isError: false }),
}));

// Import AFTER the mock is set up
import AppLayout from "@/app/(app)/layout";

// Identity-only — org_id/project_ids/roles now come from GET /me (resolved inside
// setSession), not the JWT. This token's raw string is only used below to seed
// `accessToken` directly via `authStore.setState` (see the file header).
const VALID_JWT = makeJwt({ sub: "u-1", name: "Ana García", jti: "jti-xyz", exp: 9999999999 });

beforeEach(() => {
  sessionStorage.clear();
  authStore.setState({ accessToken: null, claims: null, status: "anon" });
  toastStore.getState().dismiss();
});

describe("app/(app)/layout — shell", () => {
  // Scenario: el shell no renderiza nada (ni chrome ni contenido) cuando no está autenticado
  // _Verificacion vitest:_ test_shell_renders_nothing_when_not_authed
  it("test_shell_renders_nothing_when_not_authed", () => {
    render(
      <AppLayout>
        <div data-testid="protected-content">secret</div>
      </AppLayout>
    );

    // No sidebar wordmark, no topbar identity, no page content — AuthGuard wraps
    // the WHOLE shell, so status !== 'authed' renders null/spinner for everything.
    expect(screen.queryByRole("img", { name: "Tekiio" })).not.toBeInTheDocument();
    expect(screen.queryByText("AGENTE DE SOPORTE")).not.toBeInTheDocument();
    expect(screen.queryByTestId("protected-content")).not.toBeInTheDocument();
    expect(
      screen.queryByRole("button", { name: /abrir menú de usuario/i })
    ).not.toBeInTheDocument();
  });

  it("renders the shell chrome and children once authenticated", () => {
    // Seeds the store directly (not via setSession, which is now async and calls
    // GET /me) — this file tests the shell's composition once 'authed', not the
    // auth resolution flow itself (see authStore.test.ts / AuthGuard.test.tsx).
    authStore.setState({
      accessToken: VALID_JWT,
      status: "authed",
      claims: {
        sub: "u-1",
        org_id: "org-1",
        jti: "jti-xyz",
        exp: 9999999999,
        name: "Ana García",
      },
    });

    render(
      <AppLayout>
        <div data-testid="protected-content">secret</div>
      </AppLayout>
    );

    expect(screen.getByRole("img", { name: "Tekiio" })).toBeInTheDocument();
    // This file mocks `usePathname` as "/chat", and the sidebar now switches variant
    // by pathname: /chat renders `tipo=Agente de Soporte`, whose section label is
    // "AGENTE DE SOPORTE". "TUS MÓDULOS" belongs to the inicio variant. The modules
    // themselves are still present on /chat — they render in the icon rail with their
    // labels visually hidden — so asserting the section label of the variant this
    // pathname actually produces is the honest chrome check.
    expect(screen.getByText("AGENTE DE SOPORTE")).toBeInTheDocument();
    expect(screen.getByTestId("protected-content")).toBeInTheDocument();
  });

  // identity-authz-and-areas, task 5.9 (F.28): the toast is mounted at the SHELL
  // level, not inside any per-route component — this is what keeps it from ever
  // coexisting with ChatPanel's own `role="status"` elements (ChatPanel.test.tsx/
  // AnswerFeedbackControls.test.tsx mount ChatPanel directly, never this shell).
  it("test_shell_renders_the_toast_host_when_the_store_has_a_message", () => {
    authStore.setState({
      accessToken: VALID_JWT,
      status: "authed",
      claims: {
        sub: "u-1",
        org_id: "org-1",
        jti: "jti-xyz",
        exp: 9999999999,
        name: "Ana García",
      },
    });
    toastStore.getState().show("Conversación compartida con Valentina Castro");

    render(
      <AppLayout>
        <div data-testid="protected-content">secret</div>
      </AppLayout>
    );

    expect(screen.getByRole("status")).toHaveTextContent(
      "Conversación compartida con Valentina Castro"
    );

    toastStore.getState().dismiss();
  });

  // Scenario: el gutter del contenido vive en el scroller, no en su contenedor
  // (frontend-app-shell §la-barra-de-scroll-del-area-de-contenido-queda-en-el-borde-de-la-ventana).
  // jsdom has no layout engine, so the scrollbar position itself is verified by diff
  // inspection; what this pins is WHO declares the 24px side gutter. Moving `px-6` back
  // onto the container is exactly the defect: the scroller then sits 24px inside the
  // window and its scrollbar floats away from the edge.
  it("test_the_content_gutter_lives_on_the_scroller_not_on_its_container: the <main> scroller declares px-6, its container declares no side padding, and the topbar gets its own px-6 wrapper", () => {
    authStore.setState({
      accessToken: VALID_JWT,
      status: "authed",
      claims: {
        sub: "u-1",
        org_id: "org-1",
        jti: "jti-xyz",
        exp: 9999999999,
        name: "Ana García",
      },
    });

    render(
      <AppLayout>
        <div data-testid="protected-content">secret</div>
      </AppLayout>
    );

    const scroller = screen.getByTestId("protected-content").parentElement as HTMLElement;
    expect(scroller.tagName).toBe("MAIN");
    // Still the single scroller: the scroll model MUST NOT change.
    expect(scroller).toHaveClass("flex-1", "overflow-y-auto", "px-6");

    const container = scroller.parentElement as HTMLElement;
    expect(container).toHaveClass("flex", "flex-1", "flex-col", "pt-4");
    const containerSidePadding = Array.from(container.classList).filter((c) =>
      /^(?:[a-z]+:)?p[xlr]?-/.test(c)
    );
    expect(containerSidePadding).toEqual([]);

    // The topbar keeps its own 24px: it is wrapped, not left edge to edge.
    const header = container.querySelector("header") as HTMLElement;
    expect(header).not.toBeNull();
    const headerWrapper = header.parentElement as HTMLElement;
    expect(headerWrapper).not.toBe(container);
    expect(headerWrapper.parentElement).toBe(container);
    expect(headerWrapper).toHaveClass("px-6");
  });

  // chat-markdown-y-desborde (frontend-app-shell §el-documento-nunca-desborda-en-horizontal):
  // the content column is a ROW flex item, so without `min-w-0` its automatic minimum
  // width is its min-content width. One unbreakable token in a page (a long filename in
  // a chat answer) then widened the column past the window and the whole document
  // scrolled sideways, clipping the sidebar. jsdom has no layout; the geometry is
  // measured by tests/e2e/chat-no-horizontal-overflow.spec.ts.
  it("test_the_content_column_may_shrink_below_its_content_width", () => {
    authStore.setState({
      accessToken: VALID_JWT,
      status: "authed",
      claims: { sub: "u-1", org_id: "org-1", jti: "jti-xyz", exp: 9999999999, name: "Ana García" },
    });

    render(
      <AppLayout>
        <div data-testid="protected-content">secret</div>
      </AppLayout>
    );

    const scroller = screen.getByTestId("protected-content").parentElement as HTMLElement;
    const column = scroller.parentElement as HTMLElement;
    expect(column).toHaveClass("flex-1", "min-w-0");
    // The scroller itself is a column-flex item: it must not re-introduce a min width.
    expect(scroller).toHaveClass("min-w-0");
  });
});
