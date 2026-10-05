/**
 * projects-page.test.tsx — Strict TDD (RED first). PR4, frontend.
 *
 * The "Proyectos" screen: the caller's own personal projects, the gated
 * "Nuevo proyecto" control, the pin toggle and the delete confirmation.
 *
 * WIRED END TO END AGAINST A MOCKED `apiClient`, NOT AGAINST MOCKED HOOKS
 * ------------------------------------------------------------------------
 * Two of the three spec scenarios below are about REQUESTS — *"sin confirmar,
 * no se emite ninguna petición de borrado"* and *"el endpoint responde 403 sin
 * crear nada"*. A test that mocks the hooks cannot observe a request that was
 * or was not emitted; it can only observe that a callback ran, which is a
 * different claim. So the transport is the only thing stubbed here, and every
 * assertion about "a request happened" reads `apiClient`'s own calls.
 *
 * Spec requirement: personal-projects
 *   §crear-proyecto-nace-personal-y-esta-gateado-por-permiso
 *     Scenario: crear un proyecto no ofrece opciones de compartido
 *       _Verificación vitest:_ `new project form has no sharing configuration`
 *     Scenario: sin el permiso, la acción no está disponible ni por API directa
 *       (the rendered-tree half of `test_create_project_forbidden_when_permission_is_off`)
 *   §quitar-o-eliminar-no-destruye-conversaciones
 *     Scenario: la eliminación pide confirmación explicando el alcance
 *       _Verificación vitest:_ `delete project asks for confirmation before issuing the request`
 *   §el-orden-de-la-lista-viaja-en-la-respuesta
 *   §fijar-proyecto-es-personal-y-observable
 */

import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import type { ReactNode } from "react";
import { authStore } from "@/stores/authStore";
import { apiClient } from "@/lib/api/client";
import type { Claims, PersonalProject } from "@/types/api";
import ProjectsPage from "@/app/(app)/projects/page";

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

/**
 * Raised from the 1000ms default of `findBy*`/`waitFor`. Measured in this repo:
 * under the full suite's parallelism a file driving REAL query hooks times out
 * and the failure is indistinguishable from a surviving mutant. `CLAUDE.md`
 * records the same fix on `sidebar-person-scoped-history.test.tsx`.
 */
const ASYNC_TIMEOUT = { timeout: 5000 };

const PINNED: PersonalProject = {
  id: "pp-pinned",
  name: "Migración de datos",
  pinned: true,
  updated_at: "2026-09-01T10:00:00Z",
};

const UNPINNED: PersonalProject = {
  id: "pp-unpinned",
  name: "Onboarding",
  pinned: false,
  updated_at: "2026-08-01T10:00:00Z",
};

function claimsWith(platformPermissions: string[]): Claims {
  return {
    sub: "u-1",
    org_id: "org-1",
    jti: "jti-1",
    exp: 9999999999,
    is_admin: false,
    platform_permissions: platformPermissions,
    admin_permissions: [],
  };
}

function authenticate(platformPermissions: string[]): void {
  authStore.setState({
    accessToken: "tok",
    status: "authed",
    claims: claimsWith(platformPermissions),
  });
}

/** Answers the list and records every other call. Mutations resolve as 2xx. */
function stubBackend(projects: PersonalProject[]) {
  vi.mocked(apiClient).mockImplementation((async (
    path: string,
    init?: { method?: string }
  ) => {
    if (path === "/personal-projects" && !init?.method) {
      return { projects } as unknown;
    }
    if (path === "/personal-projects" && init?.method === "POST") {
      return {
        id: "pp-created",
        name: "Nuevo",
        pinned: false,
        updated_at: "2026-09-02T00:00:00Z",
      } as unknown;
    }
    if (init?.method === "PATCH") {
      return { ...projects[0], pinned: !projects[0].pinned } as unknown;
    }
    if (init?.method === "DELETE") {
      return undefined as unknown;
    }
    throw new Error(`unstubbed request: ${init?.method ?? "GET"} ${path}`);
  }) as unknown as typeof apiClient);
}

function Harness({ children }: { children: ReactNode }) {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
  return <QueryClientProvider client={queryClient}>{children}</QueryClientProvider>;
}

function renderPage() {
  return render(
    <Harness>
      <ProjectsPage />
    </Harness>
  );
}

/** Every request whose method is DELETE, as `[path, method]` pairs. */
function deleteRequests(): string[] {
  return vi
    .mocked(apiClient)
    .mock.calls.filter(
      (call) => (call[1] as { method?: string } | undefined)?.method === "DELETE"
    )
    .map((call) => String(call[0]));
}

beforeEach(() => {
  vi.clearAllMocks();
  authenticate(["crear_proyectos"]);
  stubBackend([UNPINNED, PINNED]);
});

// ---------------------------------------------------------------------------
// The list, and its ordering field
// ---------------------------------------------------------------------------

describe("Proyectos — the list", () => {
  it("lists every project the caller owns, pinned or not", async () => {
    renderPage();

    expect(await screen.findByText(PINNED.name, {}, ASYNC_TIMEOUT)).toBeInTheDocument();
    expect(screen.getByText(UNPINNED.name)).toBeInTheDocument();
  });

  /**
   * The screen shows the order the payload's `updated_at` dictates, not the
   * order the rows arrived in — the stub deliberately returns them backwards.
   * This is the client half of `el-orden-de-la-lista-viaja-en-la-respuesta`.
   */
  /**
   * PR6. The row's name became the entry point to `/projects/{id}` — the
   * detail screen now exists, so the argument `PersonalProjectRow` used to
   * carry ("linking to a route that has no page is still a dead route") no
   * longer holds. The href is asserted, not just the presence of a link: a
   * link to the API's `/personal-projects/{id}` would look identical in the
   * tree and 404 in the browser, and one to `/projects` (no id) would land
   * every row on the list it came from.
   */
  it("links each project row to its own detail screen", async () => {
    renderPage();

    const link = await screen.findByRole("link", { name: PINNED.name }, ASYNC_TIMEOUT);
    expect(link).toHaveAttribute("href", `/projects/${PINNED.id}`);

    expect(screen.getByRole("link", { name: UNPINNED.name })).toHaveAttribute(
      "href",
      `/projects/${UNPINNED.id}`
    );
  });

  /**
   * Negative control for the card's kebab menu. Nesting the trigger INSIDE
   * the link would make it navigate as well as open the menu.
   */
  it("keeps the kebab trigger outside the row link", async () => {
    renderPage();

    const link = await screen.findByRole("link", { name: PINNED.name }, ASYNC_TIMEOUT);
    expect(
      within(link).queryByRole("button", { name: new RegExp(PINNED.name) })
    ).not.toBeInTheDocument();
    expect(
      screen.getByRole("button", { name: `Más opciones para "${PINNED.name}"` })
    ).toBeInTheDocument();
  });

  // E.1 (Figma `2392:16824`): the screen has no subtitle and no "TUS
  // PROYECTOS" section heading — only the page `<h1>Proyectos</h1>`.
  it("renders no subtitle and no 'TUS PROYECTOS' section heading", async () => {
    renderPage();

    await screen.findByText(PINNED.name, {}, ASYNC_TIMEOUT);
    expect(screen.queryByText(/agrupá tus conversaciones/i)).not.toBeInTheDocument();
    expect(
      screen.queryByRole("heading", { name: /tus proyectos/i })
    ).not.toBeInTheDocument();
  });

  // E.1: the projects render as a GRID of cards, not a full-width list.
  it("renders the projects inside a grid list", async () => {
    renderPage();

    await screen.findByText(PINNED.name, {}, ASYNC_TIMEOUT);
    const list = screen.getByRole("list");
    expect(list.className).toMatch(/grid/);
  });

  // E.1: "Ordenar por: Última actualización" select.
  it("renders the 'Ordenar por' select with the current criterion", async () => {
    renderPage();

    await screen.findByText(PINNED.name, {}, ASYNC_TIMEOUT);
    expect(screen.getByLabelText(/ordenar por/i)).toHaveValue("updated_at_desc");
    expect(screen.getByText("Última actualización")).toBeInTheDocument();
  });

  // rebrand-tekiio-ui (personal-projects §pantalla-de-proyectos-contrato-visual-del-rebrand)
  // INVERTS the E.1 test that stood here ("a secondary (bordered) button, not the primary
  // `bg-accent` fill"): under the rebrand role convention `bg-accent` IS the M3 Secondary
  // role, and the spec requires the Secondary pair. The old name would now lie.
  it("test_new_project_button_uses_secondary_pair", async () => {
    renderPage();

    const button = await screen.findByRole(
      "button",
      { name: /nuevo proyecto/i },
      ASYNC_TIMEOUT
    );
    const tokens = button.className.split(/\s+/);
    expect(tokens).toEqual(
      expect.arrayContaining(["bg-accent", "text-accent-foreground", "rounded-xl", "text-label-lg"])
    );
    expect(tokens).not.toContain("border");
  });

  // Scenario: la grilla usa 4 columnas en escritorio
  it("test_projects_grid_uses_four_columns_on_desktop", async () => {
    renderPage();

    await screen.findByText(PINNED.name, {}, ASYNC_TIMEOUT);
    const tokens = screen.getByRole("list").className.split(/\s+/);
    const columns = tokens
      .map((t) => /^(?:(\w+):)?grid-cols-(\d+)$/.exec(t))
      .filter((m): m is RegExpExecArray => m !== null)
      .map((m) => ({ breakpoint: m[1] ?? "base", count: Number(m[2]) }));
    expect(columns).toContainEqual({ breakpoint: "xl", count: 4 });
    expect(Math.max(...columns.map((c) => c.count))).toBe(4);
    expect(columns).toContainEqual({ breakpoint: "base", count: 1 });
    expect(tokens).toContain("gap-6");
  });

  // Scenario: los títulos de página usan headline-md en la fuente display (Proyectos)
  it("test_page_titles_use_headline_md_display", async () => {
    renderPage();

    const title = screen.getByRole("heading", { level: 1, name: "Proyectos" });
    const tokens = title.className.split(/\s+/);
    expect(tokens).toContain("text-headline-md");
    expect(tokens).not.toContain("text-2xl");
  });

  // Scenario: el pin aparece solo en proyectos fijados
  it("test_project_card_shows_pin_only_when_pinned", async () => {
    renderPage();

    await screen.findByText(PINNED.name, {}, ASYNC_TIMEOUT);
    const [pinnedCard, unpinnedCard] = screen.getAllByRole("listitem");
    expect(within(pinnedCard).getByText(PINNED.name)).toBeInTheDocument();
    const pin = within(pinnedCard).getByTestId("personal-project-pin-glyph");
    // push_pin 20 (Figma 2392:16824).
    expect(pin.getAttribute("class")?.split(/\s+/)).toEqual(expect.arrayContaining(["h-5", "w-5"]));
    expect(within(unpinnedCard).getByText(UNPINNED.name)).toBeInTheDocument();
    expect(within(unpinnedCard).queryByTestId("personal-project-pin-glyph")).toBeNull();
  });

  it("orders the list by updated_at even when the payload arrives in another order", async () => {
    renderPage();

    await screen.findByText(PINNED.name, {}, ASYNC_TIMEOUT);
    const names = screen
      .getAllByTestId("personal-project-name")
      .map((el) => el.textContent);

    expect(names).toEqual([PINNED.name, UNPINNED.name]);
  });
});

// ---------------------------------------------------------------------------
// §crear-proyecto-nace-personal-y-esta-gateado-por-permiso
// ---------------------------------------------------------------------------

describe("Proyectos — crear", () => {
  /**
   * The control is a BUTTON that opens a modal, never a `<Link>` to a
   * `/projects/new` route. A link whose href is the URL the user is already on
   * produces no state change — the "Nueva consulta" defect this repo reported
   * twice. Asserting the ROLE is what pins that down: a `<Link>` renders as a
   * link, not as a button.
   */
  it("renders 'Nuevo proyecto' as a button, not as a link to another URL", async () => {
    renderPage();

    const control = await screen.findByRole(
      "button",
      { name: /nuevo proyecto/i },
      ASYNC_TIMEOUT
    );
    expect(control).toBeInTheDocument();
    expect(
      screen.queryByRole("link", { name: /nuevo proyecto/i })
    ).not.toBeInTheDocument();
  });

  // Scenario: crear un proyecto no ofrece opciones de compartido
  // _Verificación vitest:_ `new project form has no sharing configuration`
  it("new project form has no sharing configuration", async () => {
    const user = userEvent.setup();
    renderPage();

    await user.click(
      await screen.findByRole("button", { name: /nuevo proyecto/i }, ASYNC_TIMEOUT)
    );

    const dialog = await screen.findByRole("dialog", {}, ASYNC_TIMEOUT);

    // The only field is the name.
    const textboxes = within(dialog).getAllByRole("textbox");
    expect(textboxes).toHaveLength(1);
    expect(within(dialog).getByLabelText(/nombre/i)).toBe(textboxes[0]);

    // And no sharing control of any kind: no checkbox, no switch, no combobox,
    // no radio, and nothing named after sharing, visibility, area or level.
    expect(within(dialog).queryAllByRole("checkbox")).toHaveLength(0);
    expect(within(dialog).queryAllByRole("switch")).toHaveLength(0);
    expect(within(dialog).queryAllByRole("combobox")).toHaveLength(0);
    expect(within(dialog).queryAllByRole("radio")).toHaveLength(0);
    expect(dialog.textContent ?? "").not.toMatch(
      /compartir|compartid|visibilidad|destinatari|área|area|nivel|público|publico/i
    );
  });

  it("sends only the name when the form is submitted", async () => {
    const user = userEvent.setup();
    renderPage();

    await user.click(
      await screen.findByRole("button", { name: /nuevo proyecto/i }, ASYNC_TIMEOUT)
    );
    const dialog = await screen.findByRole("dialog", {}, ASYNC_TIMEOUT);
    await user.type(within(dialog).getByLabelText(/nombre/i), "Migración 2");
    await user.click(within(dialog).getByRole("button", { name: /^crear/i }));

    await waitFor(() => {
      const post = vi
        .mocked(apiClient)
        .mock.calls.find(
          (call) => (call[1] as { method?: string } | undefined)?.method === "POST"
        );
      expect(post).toBeDefined();
      expect(String(post?.[0])).toBe("/personal-projects");
      expect(
        Object.keys(JSON.parse(String((post?.[1] as { body: string }).body)))
      ).toEqual(["name"]);
    }, ASYNC_TIMEOUT);
  });

  // Scenario: sin el permiso, la acción no está disponible ni por API directa
  // (the rendered-tree half; the API half is the backend's own pytest)
  it("does not render 'Nuevo proyecto' when crear_proyectos is off", async () => {
    authenticate([]);
    renderPage();

    // Wait for the list so this is an assertion about a RESOLVED screen and not
    // about one that has not rendered its controls yet.
    await screen.findByText(PINNED.name, {}, ASYNC_TIMEOUT);

    expect(
      screen.queryByRole("button", { name: /nuevo proyecto/i })
    ).not.toBeInTheDocument();
  });

  /**
   * The gate is the PERMISSION and nothing else. Deriving it from "does the
   * user already have projects" hides the control exactly where it is needed
   * most — the empty state — and the bug looks like an empty screen rather than
   * like a missing button.
   */
  it("still renders 'Nuevo proyecto' when the caller has no projects yet", async () => {
    stubBackend([]);
    renderPage();

    expect(
      await screen.findByRole("button", { name: /nuevo proyecto/i }, ASYNC_TIMEOUT)
    ).toBeInTheDocument();
  });

  // Scenario: el Admin ve "Nuevo proyecto" en la pantalla de Proyectos
  // (sesion-multipestana-y-proyectos-admin, design D6)
  it("renders 'Nuevo proyecto' for an admin subject", async () => {
    // What `GET /me` returns for an Admin: admin keys, and NO platform key — so
    // `useCan("crear_proyectos")` alone would hide the control.
    authStore.setState({
      accessToken: "tok",
      status: "authed",
      claims: {
        ...claimsWith([]),
        is_admin: true,
        admin_permissions: ["crear_editar_eliminar_areas"],
      },
    });
    renderPage();

    expect(
      await screen.findByRole("button", { name: /nuevo proyecto/i }, ASYNC_TIMEOUT)
    ).toBeInTheDocument();
  });

  // Scenario: el estado vacío no invita a crear sin canCreate
  it("empty state copy invites creating only with canCreate", async () => {
    stubBackend([]);
    const invite = "Todavía no tenés proyectos. Creá uno para agrupar tus conversaciones.";
    const neutral = "Todavía no tenés proyectos.";

    const withCreate = renderPage();
    expect(await screen.findByText(invite, {}, ASYNC_TIMEOUT)).toBeInTheDocument();
    withCreate.unmount();

    authenticate([]);
    renderPage();
    // Exact text match: the neutral copy is a PREFIX of the inviting one, so a
    // substring match would accept the wrong branch.
    expect(await screen.findByText(neutral, {}, ASYNC_TIMEOUT)).toBeInTheDocument();
    expect(screen.queryByText(invite)).not.toBeInTheDocument();
    expect(document.body.textContent ?? "").not.toMatch(/creá uno/i);
  });
});

// ---------------------------------------------------------------------------
// §quitar-o-eliminar-no-destruye-conversaciones
// ---------------------------------------------------------------------------

describe("Proyectos — eliminar", () => {
  // Scenario: la eliminación pide confirmación explicando el alcance
  // _Verificación vitest:_ `delete project asks for confirmation before issuing the request`
  it("delete project asks for confirmation before issuing the request", async () => {
    const user = userEvent.setup();
    renderPage();

    await screen.findByText(PINNED.name, {}, ASYNC_TIMEOUT);
    await user.click(
      screen.getByRole("button", { name: `Más opciones para "${PINNED.name}"` })
    );
    await user.click(screen.getByRole("menuitem", { name: "Eliminar" }));

    // A modal appeared, and it says what is and is not destroyed.
    const dialog = await screen.findByRole("dialog", {}, ASYNC_TIMEOUT);
    expect(dialog.textContent ?? "").toMatch(/agrupamiento/i);
    expect(dialog.textContent ?? "").toMatch(/conversaciones/i);

    // And NOTHING was requested yet. This is the load-bearing half: the modal
    // could exist and the request could still have gone out behind it.
    expect(deleteRequests()).toEqual([]);

    await user.click(within(dialog).getByRole("button", { name: /^eliminar$/i }));

    await waitFor(
      () => expect(deleteRequests()).toEqual([`/personal-projects/${PINNED.id}`]),
      ASYNC_TIMEOUT
    );
  });

  /**
   * The negative control of the test above. Without it, an implementation that
   * never issues the request at all — a dead confirm button — passes the
   * "nothing requested before confirming" assertion perfectly.
   */
  it("issues no delete request when the confirmation is dismissed", async () => {
    const user = userEvent.setup();
    renderPage();

    await screen.findByText(PINNED.name, {}, ASYNC_TIMEOUT);
    await user.click(
      screen.getByRole("button", { name: `Más opciones para "${PINNED.name}"` })
    );
    await user.click(screen.getByRole("menuitem", { name: "Eliminar" }));
    const dialog = await screen.findByRole("dialog", {}, ASYNC_TIMEOUT);
    await user.click(within(dialog).getByRole("button", { name: /cancelar/i }));

    await waitFor(() =>
      expect(screen.queryByRole("dialog")).not.toBeInTheDocument()
    );
    expect(deleteRequests()).toEqual([]);
  });
});

// ---------------------------------------------------------------------------
// §fijar-proyecto-es-personal-y-observable
// ---------------------------------------------------------------------------

describe("Proyectos — fijar", () => {
  it("pins an unpinned project with a PATCH carrying pinned: true", async () => {
    const user = userEvent.setup();
    renderPage();

    await screen.findByText(UNPINNED.name, {}, ASYNC_TIMEOUT);
    await user.click(
      screen.getByRole("button", { name: `Más opciones para "${UNPINNED.name}"` })
    );
    await user.click(screen.getByRole("menuitem", { name: "Fijar" }));

    await waitFor(() => {
      const patch = vi
        .mocked(apiClient)
        .mock.calls.find(
          (call) => (call[1] as { method?: string } | undefined)?.method === "PATCH"
        );
      expect(String(patch?.[0])).toBe(`/personal-projects/${UNPINNED.id}`);
      expect(JSON.parse(String((patch?.[1] as { body: string }).body))).toEqual({
        pinned: true,
      });
    }, ASYNC_TIMEOUT);
  });

  /**
   * Triangulation, and the case a truthiness check would silently drop:
   * unpinning must put `pinned: false` on the wire, not omit the field.
   */
  it("unpins a pinned project with a PATCH carrying pinned: false", async () => {
    const user = userEvent.setup();
    renderPage();

    await screen.findByText(PINNED.name, {}, ASYNC_TIMEOUT);
    await user.click(
      screen.getByRole("button", { name: `Más opciones para "${PINNED.name}"` })
    );
    await user.click(screen.getByRole("menuitem", { name: "Desfijar" }));

    await waitFor(() => {
      const patch = vi
        .mocked(apiClient)
        .mock.calls.find(
          (call) => (call[1] as { method?: string } | undefined)?.method === "PATCH"
        );
      expect(JSON.parse(String((patch?.[1] as { body: string }).body))).toEqual({
        pinned: false,
      });
    }, ASYNC_TIMEOUT);
  });
});

// ---------------------------------------------------------------------------
// E.14 — "Renombrar proyecto"
// ---------------------------------------------------------------------------

describe("Proyectos — renombrar (E.14)", () => {
  it("renombrar project sends a PATCH carrying the new name", async () => {
    const user = userEvent.setup();
    renderPage();

    await screen.findByText(PINNED.name, {}, ASYNC_TIMEOUT);
    await user.click(
      screen.getByRole("button", { name: `Más opciones para "${PINNED.name}"` })
    );
    await user.click(screen.getByRole("menuitem", { name: "Renombrar" }));

    const dialog = await screen.findByRole("dialog", {}, ASYNC_TIMEOUT);
    expect(
      within(dialog).getByRole("heading", { name: "Renombrar proyecto" })
    ).toBeInTheDocument();
    const input = within(dialog).getByLabelText(/nombre/i);
    await user.clear(input);
    await user.type(input, "Nuevo nombre");
    await user.click(within(dialog).getByRole("button", { name: /guardar/i }));

    await waitFor(() => {
      const patch = vi
        .mocked(apiClient)
        .mock.calls.find(
          (call) => (call[1] as { method?: string } | undefined)?.method === "PATCH"
        );
      expect(String(patch?.[0])).toBe(`/personal-projects/${PINNED.id}`);
      expect(JSON.parse(String((patch?.[1] as { body: string }).body))).toEqual({
        name: "Nuevo nombre",
      });
    }, ASYNC_TIMEOUT);
  });
});
