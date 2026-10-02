/**
 * project-detail-page.test.tsx — Strict TDD (RED first). PR6.
 *
 * The personal project DETAIL screen (`/projects/{projectId}`, Figma
 * `2395:20846`): the project's name and the conversations grouped in it.
 *
 * THE GOVERNING SCENARIO IS A CONTROL, AND ITS SECOND HALF IS THE HARD PART
 * ---------------------------------------------------------------------------
 * *"THEN la peticion del listado va acotada a ese proyecto AND **ninguna**
 * peticion del listado se emite sin ese acotamiento."* The first half alone is
 * satisfied by a screen that ALSO pulls the whole history and filters it
 * client-side, and that screen looks identical on a small account: `limit` has
 * a hard maximum of 100 and there is no cursor pagination, so client filtering
 * starts omitting conversations IN SILENCE only in production.
 *
 * So the assertion is over EVERY `/conversations` request the screen emits, not
 * over the existence of one good one, and it carries a positive control
 * (`length > 0`) because "no request is unscoped" is trivially true of a screen
 * that made no request at all.
 *
 * WIRED AGAINST A MOCKED `apiClient`, NOT AGAINST MOCKED HOOKS. The scenario is
 * about REQUESTS. A test that mocks the hooks cannot observe a request that was
 * or was not emitted; it can only observe that a hook was called, which is a
 * different claim. Same reasoning `projects-page.test.tsx` states.
 *
 * THE STUB HONORS THE FILTER. If it returned the whole history regardless, a
 * screen that asked for everything and filtered locally would render exactly
 * the right rows and this file would be decorative.
 *
 * NO AREA LABEL IS ASSERTED, AND ITS ABSENCE IS ASSERTED INSTEAD. Figma shows
 * one per row (and one row reading `General`), but `chat-query`
 * §sidebar-area-label-requires-a-contract-that-today-does-not-exist forbids it:
 * the listing projection is closed at exactly five fields and carries no area,
 * and deriving one from `project_id` is the fabrication that requirement exists
 * to stop — a personal project CROSSES areas.
 *
 * Spec requirement: personal-projects
 *   §el-par-que-uc-p3-necesita-viaja-en-la-respuesta
 *     Scenario: el detalle del proyecto pide sus conversaciones acotadas, no el
 *       historial entero
 *       _Verificacion vitest:_ `project detail requests the project-scoped list, not the whole history`
 */

import { describe, it, expect, vi, beforeEach } from "vitest";
import { screen, waitFor, within } from "@testing-library/react";
// rebrand-tekiio-ui B8: rows/cards below read their copy through next-intl.
import { renderWithIntl as render } from "@/tests/unit/helpers/intl";
import userEvent from "@testing-library/user-event";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import type { ReactNode } from "react";
import { authStore } from "@/stores/authStore";
import { apiClient } from "@/lib/api/client";
import type { Claims, Conversation, PersonalProject } from "@/types/api";
import ProjectDetailPage from "@/app/(app)/projects/[projectId]/page";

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

// nueva-consulta-en-proyecto-personal: the panel now calls `useRouter` (the
// "Nueva consulta para este proyecto" bar), which throws outside an app-router
// context — this file renders with no such context, so it needs the same
// `next/navigation` mock `ChatPage.test.tsx` already establishes.
const routerSpies = { push: vi.fn(), replace: vi.fn() };
vi.mock("next/navigation", () => ({
  useRouter: () => routerSpies,
}));

/**
 * Raised from the 1000ms default of `findBy*`/`waitFor`. Measured in this repo:
 * under the full suite's parallelism a file driving REAL query hooks times out
 * and the failure is indistinguishable from a surviving mutant.
 */
const ASYNC_TIMEOUT = { timeout: 5000 };

const PROJECT: PersonalProject = {
  id: "pp-1",
  name: "Migración de datos",
  pinned: true,
  updated_at: "2026-09-01T10:00:00Z",
};

const IN_PROJECT_A: Conversation = {
  id: "conv-a",
  title: "Plan de corte",
  updated_at: "2026-09-02T10:00:00Z",
  message_count: 5,
  project_id: PROJECT.id,
  scope_kind: "general",
  scope_entries: [],
  access_state: "ok",
};
const IN_PROJECT_B: Conversation = {
  id: "conv-b",
  title: "Checklist de rollback",
  updated_at: "2026-09-01T10:00:00Z",
  message_count: 2,
  project_id: PROJECT.id,
  scope_kind: "general",
  scope_entries: [],
  access_state: "ok",
};
const IN_OTHER_PROJECT: Conversation = {
  id: "conv-other",
  title: "Onboarding del equipo",
  updated_at: "2026-09-03T10:00:00Z",
  message_count: 9,
  project_id: "pp-2",
  scope_kind: "general",
  scope_entries: [],
  access_state: "ok",
};
const UNGROUPED: Conversation = {
  id: "conv-ungrouped",
  title: "Consulta suelta",
  updated_at: "2026-09-04T10:00:00Z",
  message_count: 1,
  project_id: null,
  scope_kind: "general",
  scope_entries: [],
  access_state: "ok",
};

const WHOLE_HISTORY = [UNGROUPED, IN_OTHER_PROJECT, IN_PROJECT_A, IN_PROJECT_B];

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

function authenticate(): void {
  authStore.setState({ accessToken: "tok", status: "authed", claims: claims() });
}

interface StubOptions {
  /** Status to fail `GET /personal-projects/{id}` with. */
  projectStatus?: number;
}

/** Answers both reads. The conversation listing HONORS `project_id`. */
function stubBackend(options: StubOptions = {}) {
  vi.mocked(apiClient).mockImplementation((async (
    path: string,
    init?: { method?: string }
  ) => {
    if (path.startsWith("/personal-projects/")) {
      if (options.projectStatus) {
        const err = Object.assign(new Error("nope"), {
          status: options.projectStatus,
        });
        throw err;
      }
      return PROJECT as unknown;
    }
    if (path === "/personal-projects") {
      return { projects: [PROJECT] } as unknown;
    }
    if (path.startsWith("/conversations")) {
      const projectId = new URL(path, "http://test.local").searchParams.get(
        "project_id"
      );
      return {
        conversations: projectId
          ? WHOLE_HISTORY.filter((c) => c.project_id === projectId)
          : WHOLE_HISTORY,
      } as unknown;
    }
    throw new Error(`unstubbed request: ${init?.method ?? "GET"} ${path}`);
  }) as unknown as typeof apiClient);
}

function makeQueryClient() {
  return new QueryClient({
    defaultOptions: {
      queries: { retry: false },
      mutations: { retry: false },
    },
  });
}

function Wrapper({ children }: { children: ReactNode }) {
  return (
    <QueryClientProvider client={makeQueryClient()}>{children}</QueryClientProvider>
  );
}

function renderDetail(projectId = PROJECT.id) {
  return render(<ProjectDetailPage params={{ projectId }} />, {
    wrapper: Wrapper,
  });
}

/** Every `/conversations` path the screen asked for, in order. */
function conversationRequests(): string[] {
  return vi
    .mocked(apiClient)
    .mock.calls.map((call) => String(call[0]))
    .filter((path) => path.startsWith("/conversations"));
}

describe("project detail screen", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    authenticate();
  });

  it("project detail requests the project-scoped list, not the whole history", async () => {
    stubBackend();
    renderDetail();

    // Wait for the screen's data to resolve — the scenario's WHEN.
    expect(await screen.findByText(IN_PROJECT_A.title, {}, ASYNC_TIMEOUT)).toBeInTheDocument();

    const requests = conversationRequests();

    // THEN la peticion del listado va acotada a ese proyecto.
    // Positive control: without it the loop below passes vacuously on a screen
    // that emitted no listing request at all.
    expect(requests.length).toBeGreaterThan(0);
    expect(requests).toContain(`/conversations?project_id=${PROJECT.id}`);

    // AND ninguna peticion del listado se emite sin ese acotamiento.
    for (const path of requests) {
      expect(
        new URL(path, "http://test.local").searchParams.get("project_id")
      ).toBe(PROJECT.id);
    }
  });

  it("project detail renders only the project's conversations", async () => {
    stubBackend();
    renderDetail();

    expect(await screen.findByText(IN_PROJECT_A.title, {}, ASYNC_TIMEOUT)).toBeInTheDocument();
    expect(screen.getByText(IN_PROJECT_B.title)).toBeInTheDocument();

    // The negative half. A screen that pulled the whole history and forgot to
    // filter would still satisfy the two assertions above.
    expect(screen.queryByText(IN_OTHER_PROJECT.title)).not.toBeInTheDocument();
    expect(screen.queryByText(UNGROUPED.title)).not.toBeInTheDocument();
  });

  it("project detail names the project it is showing", async () => {
    stubBackend();
    renderDetail();

    expect(
      await screen.findByRole("heading", { name: PROJECT.name }, ASYNC_TIMEOUT)
    ).toBeInTheDocument();
  });

  it("project detail links each conversation to its own transcript", async () => {
    stubBackend();
    renderDetail();

    const link = await screen.findByRole(
      "link",
      { name: IN_PROJECT_A.title },
      ASYNC_TIMEOUT
    );
    expect(link).toHaveAttribute("href", `/chat/${IN_PROJECT_A.id}`);
  });

  it("project detail offers remove-from-project on its own rows", async () => {
    stubBackend();
    renderDetail();

    // The pair UC-P3 needs is read from the ROW, never from the active
    // project of the client. Every row here IS grouped, so every row offers it.
    const trigger = await screen.findByRole(
      "button",
      { name: `Más opciones para "${IN_PROJECT_A.title}"` },
      ASYNC_TIMEOUT
    );
    expect(trigger).toBeInTheDocument();
  });

  /**
   * PROVENANCE, not value. On this screen every row's `project_id` EQUALS the
   * route segment, because the server filtered by exactly that id — so
   * `projectId={conversation.project_id}` and `projectId={projectId}` are
   * indistinguishable on any response the endpoint can actually produce, and a
   * mutation swapping one for the other survives every other test in this file
   * (measured: M5, rc=0).
   *
   * The only way to OBSERVE which value the row was handed is to feed a
   * response the endpoint would not emit. That is the point rather than a
   * weakness: the requirement is about where the pair comes FROM — *"La UI MUST
   * NOT derivar el proyecto de una conversacion del 'proyecto activo' del
   * cliente"* — and reading it from the screen's own context is the same
   * lying-row defect wearing a different hat. Wiring the row to the route
   * segment would make it offer "Quitar del proyecto" for a row the server just
   * said is ungrouped, and that action would 404.
   */
  it("project detail drives each row from the row's own grouper, not from the route", async () => {
    const user = userEvent.setup();
    const DEGRADED: Conversation = { ...IN_PROJECT_A, project_id: null };
    vi.mocked(apiClient).mockImplementation((async (path: string) => {
      if (path.startsWith("/personal-projects/")) return PROJECT as unknown;
      if (path === "/personal-projects") return { projects: [PROJECT] } as unknown;
      if (path.startsWith("/conversations")) {
        return { conversations: [DEGRADED] } as unknown;
      }
      throw new Error(`unstubbed request: ${path}`);
    }) as unknown as typeof apiClient);

    renderDetail();

    const trigger = await screen.findByRole(
      "button",
      { name: `Más opciones para "${DEGRADED.title}"` },
      ASYNC_TIMEOUT
    );
    await user.click(trigger);

    // Positive control: the menu really did open, so the absence below is not
    // the absence of a menu.
    expect(
      screen.getByRole("menuitem", { name: /renombrar/i })
    ).toBeInTheDocument();
    expect(
      screen.queryByRole("menuitem", { name: /quitar del proyecto/i })
    ).not.toBeInTheDocument();
  });

  // RETIRED/REPOINTED (B2): this used to assert "project detail renders no
  // area label on any row", because the listing projection did not yet carry
  // `scope_kind`/`area_id`/`area_name`. That contract now exists end-to-end, so
  // asserting the label's ABSENCE would affirm behaviour the code no longer
  // has. Both fixture rows are `scope_kind: "general"`, so the correct current
  // behaviour is that EVERY row shows the General mode's label — never derived
  // from `project_id`, which both rows also carry (this screen's whole point).
  // rebrand-tekiio-ui B8: that label is `Todas` (user decision, 2026-10-01).
  it("project detail shows each row's own area label, Todas for both fixture rows", async () => {
    stubBackend();
    renderDetail();

    const list = await screen.findByRole("list", { name: /conversaciones/i }, ASYNC_TIMEOUT);

    expect(within(list).getAllByText("Todas")).toHaveLength(2);
    expect(within(list).queryByText("General")).not.toBeInTheDocument();
  });

  it("project detail says so when the project has no conversations", async () => {
    vi.mocked(apiClient).mockImplementation((async (path: string) => {
      if (path.startsWith("/personal-projects/")) return PROJECT as unknown;
      if (path.startsWith("/conversations")) return { conversations: [] } as unknown;
      throw new Error(`unstubbed request: ${path}`);
    }) as unknown as typeof apiClient);

    renderDetail();

    expect(
      await screen.findByText(/todavía no hay conversaciones/i, {}, ASYNC_TIMEOUT)
    ).toBeInTheDocument();
  });

  it("project detail reports a project that is not the caller's instead of naming it", async () => {
    stubBackend({ projectStatus: 404 });
    renderDetail();

    expect(
      await screen.findByRole("alert", {}, ASYNC_TIMEOUT)
    ).toHaveTextContent(/no existe|no es tuyo/i);

    // And it does not invent a heading for a project it could not read.
    expect(screen.queryByRole("heading", { name: PROJECT.name })).not.toBeInTheDocument();
  });

  it("project detail offers a way back to the projects list", async () => {
    stubBackend();
    renderDetail();

    const back = await screen.findByRole("link", { name: /proyectos/i }, ASYNC_TIMEOUT);
    expect(back).toHaveAttribute("href", "/projects");
  });

  // RETIRED/REPOINTED (nueva-consulta-en-proyecto-personal): this used to assert
  // the bar's ABSENCE, because `POST /query` had no personal-project association
  // and a bar wired to it would produce a conversation OUTSIDE this project
  // while promising the opposite. That premise no longer holds — the
  // association travels AFTER the answer, via the already-existing
  // `PUT /personal-projects/{project_id}/conversations/{conversation_id}`, not
  // inside `/query` — so this asserts the bar's PRESENCE and correct wiring
  // instead. See `PersonalProjectDetailPanel.test.tsx` for the two behavioral
  // scenarios (repeat-activation, grouping) this screen-level test does not
  // re-cover.
  it("project detail offers the 'Nueva consulta para este proyecto' bar, wired to this project", async () => {
    const user = userEvent.setup();
    stubBackend();
    renderDetail();

    await screen.findByText(IN_PROJECT_A.title, {}, ASYNC_TIMEOUT);

    const bar = screen.getByRole("button", {
      name: /nueva consulta para este proyecto/i,
    });
    // NOT a `<Link>` — see `SidebarPinnedProjects.tsx:23`'s documented same-URL
    // no-op defect, which this bar's `router.push` mechanism avoids.
    expect(screen.queryByRole("link", { name: /nueva consulta/i })).not.toBeInTheDocument();

    await user.click(bar);
    expect(routerSpies.push).toHaveBeenCalledWith(
      `/chat?new=1&attach_project_id=${PROJECT.id}`
    );
  });

  // E.2: the section heading is "Consultas", not "Conversaciones del proyecto".
  it("project detail renders the 'Consultas' heading, not the old copy", async () => {
    stubBackend();
    renderDetail();

    expect(
      await screen.findByRole("heading", { name: "Consultas" }, ASYNC_TIMEOUT)
    ).toBeInTheDocument();
    expect(
      screen.queryByRole("heading", { name: "Conversaciones del proyecto" })
    ).not.toBeInTheDocument();
  });

  // E.2: each conversation row trails a last-updated date (`LastUpdatedLabel`).
  it("project detail renders a last-updated date trailing each conversation row", async () => {
    stubBackend();
    renderDetail();

    await screen.findByText(IN_PROJECT_A.title, {}, ASYNC_TIMEOUT);
    expect(screen.getByText("02/09/2026")).toBeInTheDocument();
    expect(screen.getByText("01/09/2026")).toBeInTheDocument();
  });

  it("project detail does not offer a rename control no requirement authorizes", async () => {
    stubBackend();
    renderDetail();

    await screen.findByText(IN_PROJECT_A.title, {}, ASYNC_TIMEOUT);

    // `PATCH /personal-projects/{id}` accepts a name and Figma lists renaming
    // as a missing control, but no requirement in this change asks for it.
    // Building UI no requirement authorizes is the mirror defect of the
    // dangling MUST.
    expect(
      screen.queryByRole("button", { name: /renombrar/i })
    ).not.toBeInTheDocument();
  });
});
