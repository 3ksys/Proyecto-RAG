/**
 * ConversationProjectPickerFlow.test.tsx — Strict TDD (RED first). PR4, frontend.
 *
 * UC-P2, "Agregar a proyecto": the picker that groups one conversation into one
 * of the caller's personal projects.
 *
 * THE OPTIONS COME FROM `usePersonalProjects()`, NEVER FROM THE LOADED ROWS
 * --------------------------------------------------------------------------
 * A FILTER over the history ("show only project X") could legitimately be
 * derived from the rows already loaded — you can only filter what you loaded.
 * An ASSIGNABLE picker cannot: derived that way it is EMPTY for every user who
 * has not grouped anything yet, which is exactly the population that needs it,
 * and the emptiness has the precise signature of working. `users/page.tsx`
 * carries the same distinction in prose for areas; this file asserts it.
 *
 * `test_the_picker_lists_every_project_even_when_nothing_is_grouped_yet` is the
 * one that closes it: the stubbed history is non-empty and carries no grouping
 * at all, and the picker still offers all three projects.
 *
 * THE UNMOUNT PROPERTY
 * ----------------------
 * `test_the_per_call_onsuccess_does_not_run_after_unmount` is the guard for the
 * defect that cost this repo a CRITICAL (25.5 min, 198k tokens): a hook-level
 * `onSuccess` belongs to the mutation observer and still fires after the
 * component is gone. The split under test is that component-scoped effects (the
 * toast) live in the PER-CALL `onSuccess` and die with the component, while
 * cache invalidation lives in the hook and does not.
 *
 * Spec requirement: personal-projects
 *   §el-proyecto-es-estrictamente-personal-y-no-compartible
 *     Scenario: un proyecto agrupa conversaciones de áreas distintas y de General
 */

import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen, waitFor, within, act } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import type { ReactNode } from "react";
import { authStore } from "@/stores/authStore";
import { toastStore } from "@/stores/toastStore";
import { apiClient } from "@/lib/api/client";
import { PERSONAL_PROJECTS_QUERY_KEY } from "@/lib/api/usePersonalProjects";
import { ConversationProjectPickerFlow } from "@/components/molecules/ConversationProjectPickerFlow";
import type { PersonalProject } from "@/types/api";

vi.mock("@/lib/api/client", () => ({
  apiClient: vi.fn(),
  ApiError: class ApiError extends Error {
    status: number;
    constructor(status: number, detail = "boom") {
      super(`HTTP ${status}: ${detail}`);
      this.name = "ApiError";
      this.status = status;
    }
  },
  isTimeoutError: (e: unknown) => (e as { timeout?: boolean } | null)?.timeout === true,
  DEFAULT_TIMEOUT_MS: 10_000,
}));

/** See `projects-page.test.tsx` — 1000ms is a flake under suite parallelism. */
const ASYNC_TIMEOUT = { timeout: 5000 };

const PROJECTS: PersonalProject[] = [
  {
    id: "pp-1",
    name: "Migración de datos",
    pinned: true,
    updated_at: "2026-09-01T10:00:00Z",
  },
  { id: "pp-2", name: "Reclamos", pinned: false, updated_at: "2026-08-20T10:00:00Z" },
  { id: "pp-3", name: "Onboarding", pinned: false, updated_at: "2026-08-01T10:00:00Z" },
];

/**
 * The history the user already has, with NONE of it grouped — and the payload
 * now SAYS so, explicitly, with `project_id: null` on every row. It used to be
 * unable to: the projection had four fields and the grouper was not one of
 * them. Keeping the rows ungrouped is what makes the "derive the picker from
 * the loaded rows" defect observable instead of theoretical — that derivation
 * would produce an empty picker here, while the correct implementation offers
 * every project the caller owns.
 */
const HISTORY = {
  conversations: [
    {
      id: "conv-1",
      title: "Acordes",
      updated_at: "2026-09-01T00:00:00Z",
      message_count: 2,
      project_id: null,
      scope_kind: "general",
      area_id: null,
      area_name: null,
    },
    {
      id: "conv-2",
      title: "Facturas",
      updated_at: "2026-08-30T00:00:00Z",
      message_count: 1,
      project_id: null,
      scope_kind: "general",
      area_id: null,
      area_name: null,
    },
  ],
};

let deferredAssign: { resolve: () => void } | null = null;

function stubBackend(projects: PersonalProject[], { deferAssign = false } = {}) {
  vi.mocked(apiClient).mockImplementation((async (
    path: string,
    init?: { method?: string }
  ) => {
    if (path === "/personal-projects" && !init?.method) {
      return { projects } as unknown;
    }
    if (path.startsWith("/conversations")) {
      return HISTORY as unknown;
    }
    if (init?.method === "PUT") {
      if (!deferAssign) return undefined as unknown;
      return new Promise<unknown>((resolve) => {
        deferredAssign = { resolve: () => resolve(undefined) };
      });
    }
    throw new Error(`unstubbed request: ${init?.method ?? "GET"} ${path}`);
  }) as unknown as typeof apiClient);
}

function makeQueryClient() {
  return new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
}

function Harness({
  children,
  queryClient,
}: {
  children: ReactNode;
  queryClient: QueryClient;
}) {
  return <QueryClientProvider client={queryClient}>{children}</QueryClientProvider>;
}

function renderFlow(
  queryClient: QueryClient = makeQueryClient(),
  onClose: () => void = () => {}
) {
  return render(
    <Harness queryClient={queryClient}>
      <ConversationProjectPickerFlow
        conversationId="conv-1"
        conversationTitle="Acordes"
        onClose={onClose}
      />
    </Harness>
  );
}

function putRequests(): string[] {
  return vi
    .mocked(apiClient)
    .mock.calls.filter(
      (call) => (call[1] as { method?: string } | undefined)?.method === "PUT"
    )
    .map((call) => String(call[0]));
}

beforeEach(() => {
  vi.clearAllMocks();
  deferredAssign = null;
  toastStore.setState({ message: null });
  authStore.setState({
    accessToken: "tok",
    status: "authed",
    claims: { sub: "u-1", org_id: "org-1", jti: "jti-1", exp: 9999999999 },
  });
  stubBackend(PROJECTS);
});

describe("ConversationProjectPickerFlow", () => {
  // D.6 (`2408:32656`): the picker is a MENU hanging off the kebab, not a
  // Dialog+radiogroup — clicking a project name commits immediately, there is
  // no separate "Agregar" confirm step. `role="menu"`/`role="menuitem"`, not
  // `role="dialog"`/`role="radio"`.
  it("test_the_picker_lists_every_project_even_when_nothing_is_grouped_yet", async () => {
    renderFlow();

    const menu = await screen.findByRole("menu", {}, ASYNC_TIMEOUT);
    const items = await within(menu).findAllByRole(
      "menuitem",
      {},
      ASYNC_TIMEOUT
    );

    expect(items.map((item) => item.textContent)).toEqual([
      "Migración de datos",
      "Reclamos",
      "Onboarding",
    ]);
  });

  /**
   * The negative control of the test above: an implementation that renders
   * nothing at all would also "not be derived from the rows". This one proves
   * the empty case renders its OWN state, distinct from the populated one.
   */
  it("says so explicitly when the caller has no projects, instead of an empty picker", async () => {
    stubBackend([]);
    renderFlow();

    const menu = await screen.findByRole("menu", {}, ASYNC_TIMEOUT);
    await waitFor(
      () => expect(within(menu).queryAllByRole("menuitem")).toHaveLength(0),
      ASYNC_TIMEOUT
    );
    expect(menu.textContent ?? "").toMatch(/todav[íi]a no ten[ée]s proyectos/i);
  });

  // personal-projects §crear-proyecto-nace-personal-y-esta-gateado-por-permiso
  // Scenario: el estado vacío no invita a crear sin canCreate
  it("picker empty state copy invites creating only with canCreate", async () => {
    stubBackend([]);
    const invite =
      "Todavía no tenés proyectos. Creá uno desde la pantalla de Proyectos para poder agrupar esta conversación.";
    const neutral = "Todavía no tenés proyectos para agrupar esta conversación.";
    /** The menu's text with JSX line-wrap whitespace collapsed. */
    const menuText = (menu: HTMLElement) => (menu.textContent ?? "").replace(/\s+/g, " ").trim();

    // beforeEach: a Member WITHOUT `crear_proyectos` — no invitation.
    const without = renderFlow();
    const neutralMenu = await screen.findByRole("menu", {}, ASYNC_TIMEOUT);
    await waitFor(() => expect(menuText(neutralMenu)).toBe(neutral), ASYNC_TIMEOUT);
    without.unmount();

    // A Member WITH the key, and the Admin: both get the invitation.
    for (const claims of [
      { is_admin: false, platform_permissions: ["crear_proyectos"], admin_permissions: [] },
      { is_admin: true, platform_permissions: [], admin_permissions: ["crear_editar_eliminar_areas"] },
    ]) {
      authStore.setState({
        claims: { sub: "u-1", org_id: "org-1", jti: "jti-1", exp: 9999999999, ...claims },
      });
      const view = renderFlow();
      const menu = await screen.findByRole("menu", {}, ASYNC_TIMEOUT);
      await waitFor(() => expect(menuText(menu)).toBe(invite), ASYNC_TIMEOUT);
      view.unmount();
    }
  });

  it("issues the PUT on the personal-projects membership route on a single click, with no separate confirm step", async () => {
    const user = userEvent.setup();
    renderFlow();

    const menu = await screen.findByRole("menu", {}, ASYNC_TIMEOUT);
    await within(menu).findAllByRole("menuitem", {}, ASYNC_TIMEOUT);
    await user.click(within(menu).getByRole("menuitem", { name: "Reclamos" }));

    await waitFor(
      () =>
        expect(putRequests()).toEqual([
          "/personal-projects/pp-2/conversations/conv-1",
        ]),
      ASYNC_TIMEOUT
    );
  });

  it("confirms with a toast naming the project", async () => {
    const user = userEvent.setup();
    renderFlow();

    const menu = await screen.findByRole("menu", {}, ASYNC_TIMEOUT);
    await within(menu).findAllByRole("menuitem", {}, ASYNC_TIMEOUT);
    await user.click(within(menu).getByRole("menuitem", { name: "Reclamos" }));

    await waitFor(
      () => expect(toastStore.getState().message).toMatch(/Reclamos/),
      ASYNC_TIMEOUT
    );
  });

  it("test_a_failed_assign_keeps_the_menu_open_with_an_inline_error", async () => {
    const user = userEvent.setup();
    vi.mocked(apiClient).mockImplementation((async (
      path: string,
      init?: { method?: string }
    ) => {
      if (path === "/personal-projects" && !init?.method) {
        return { projects: PROJECTS } as unknown;
      }
      if (path.startsWith("/conversations")) return HISTORY as unknown;
      if (init?.method === "PUT") {
        const err = new Error("HTTP 404: gone") as Error & { status: number };
        err.status = 404;
        throw err;
      }
      throw new Error(`unstubbed request: ${init?.method ?? "GET"} ${path}`);
    }) as unknown as typeof apiClient);
    const onClose = vi.fn();
    renderFlow(makeQueryClient(), onClose);

    const menu = await screen.findByRole("menu", {}, ASYNC_TIMEOUT);
    await within(menu).findAllByRole("menuitem", {}, ASYNC_TIMEOUT);
    await user.click(within(menu).getByRole("menuitem", { name: "Reclamos" }));

    await waitFor(
      () =>
        expect(within(menu).getByRole("alert").textContent ?? "").toMatch(
          /ya no existe/i
        ),
      ASYNC_TIMEOUT
    );
    // The menu stays open on error — onClose is the "success or cancel" path,
    // never the error path.
    expect(onClose).not.toHaveBeenCalled();
  });

  /**
   * THE UNMOUNT GUARD.
   *
   * The mutation is left in flight, the component is unmounted, and only THEN
   * does the request resolve. Two assertions, and they must disagree:
   *
   *   - the toast (per-call `onSuccess`) MUST NOT fire — it belongs to a
   *     component the user already left;
   *   - the invalidation (hook `onSuccess`) MUST fire — the server state
   *     changed regardless of who is still on screen.
   *
   * Moving the toast into the hook's own `onSuccess` turns the first assertion
   * red. That is the mutation this test exists for.
   */
  it("test_the_per_call_onsuccess_does_not_run_after_unmount", async () => {
    const user = userEvent.setup();
    stubBackend(PROJECTS, { deferAssign: true });
    const queryClient = makeQueryClient();
    const invalidate = vi.spyOn(queryClient, "invalidateQueries");
    const { unmount } = renderFlow(queryClient);

    const menu = await screen.findByRole("menu", {}, ASYNC_TIMEOUT);
    await within(menu).findAllByRole("menuitem", {}, ASYNC_TIMEOUT);
    await user.click(within(menu).getByRole("menuitem", { name: "Reclamos" }));

    await waitFor(() => expect(deferredAssign).not.toBeNull(), ASYNC_TIMEOUT);

    unmount();
    invalidate.mockClear();

    await act(async () => {
      deferredAssign?.resolve();
      await Promise.resolve();
    });

    await waitFor(
      () =>
        expect(invalidate).toHaveBeenCalledWith({
          queryKey: PERSONAL_PROJECTS_QUERY_KEY,
        }),
      ASYNC_TIMEOUT
    );
    expect(toastStore.getState().message).toBeNull();
  });
});
