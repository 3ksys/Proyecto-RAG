/**
 * sidebar-person-scoped-history.test.tsx — Strict TDD (RED first).
 *
 * The END-TO-END half of PR3c's conversation identity axis. Every other test of
 * this batch mocks one hook; this one wires the REAL `useConversations` and the
 * REAL `useQueryKnowledge` to a single mocked `apiClient`, so it can assert the
 * property that actually failed in production: a conversation created from the
 * UI comes back in the sidebar.
 *
 * That property cannot be observed with a mocked list hook. The defect was never
 * an invalidation bug — the list the sidebar read COULD NOT CONTAIN the new row,
 * because `/query` creates it with `collection_id IS NULL` and the sidebar asked
 * for one collection's rows.
 *
 * Spec: sidebar-consultas-shell (absorbed the retired
 * sidebar-agente-de-soporte-variant-renders-conversation-list in chat-shell-unificado)
 * (frontend-app-shell delta), conversation-mutations-invalidate-sidebar-list-query
 * (chat-query delta).
 */

import { describe, it, expect, beforeEach, vi } from "vitest";
import { screen, waitFor, act } from "@testing-library/react";
// rebrand-tekiio-ui B8: rows/cards below read their copy through next-intl.
import { renderWithIntl as render } from "@/tests/unit/helpers/intl";
import userEvent from "@testing-library/user-event";

/**
 * `findBy*`/`waitFor` default to 1000ms, which this file exceeded when the whole
 * targeted set ran in parallel — it drives REAL query hooks, so each assertion
 * waits on a microtask chain plus React re-renders rather than on a mock that
 * resolves synchronously. Measured: green in isolation, red under load. A
 * timeout that depends on machine load is a flake, not a signal.
 */
const ASYNC_TIMEOUT = { timeout: 5000 };
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import type { ReactNode } from "react";
import { authStore } from "@/stores/authStore";
import { collectionStore } from "@/stores/collectionStore";
import { AppSidebarClient } from "@/components/organisms/AppSidebarClient";
import { useQueryKnowledge } from "@/lib/api/useQueryKnowledge";
import type { Conversation, QueryResponse } from "@/types/api";

const { mockUsePathname } = vi.hoisted(() => ({
  mockUsePathname: vi.fn<() => string>(() => "/chat"),
}));

vi.mock("next/navigation", () => ({
  usePathname: () => mockUsePathname(),
}));

vi.mock("@/lib/api/client", () => ({
  apiClient: vi.fn(),
  QUERY_TIMEOUT_MS: 30_000,
  ApiError: class ApiError extends Error {
    constructor(
      public status: number,
      public detail: string,
      public type = "about:blank",
      public title?: string
    ) {
      super(`HTTP ${status}: ${detail}`);
      this.name = "ApiError";
    }
  },
}));

// streaming-e-hilo-de-conversacion: the chat now asks through `POST /query/stream`.
// The stream reader is routed into the SAME backend stub as `POST /query`, so this
// file intercepts the query request on both endpoints (chat-query
// §post-query-en-este-spec-designa-la-request-de-consulta) and the stub stays the
// single source of what the server answers.
vi.mock("@/lib/api/queryStream", async (importOriginal) => {
  const actual = await importOriginal<typeof import("@/lib/api/queryStream")>();
  const client = await import("@/lib/api/client");
  return {
    ...actual,
    streamQuery: vi.fn((body: unknown) =>
      client.apiClient("/query/stream", { method: "POST", body: JSON.stringify(body) })
    ),
  };
});

import { apiClient } from "@/lib/api/client";

// ---------------------------------------------------------------------------
// Fixtures
// ---------------------------------------------------------------------------

const AREA_A_CONVERSATION: Conversation = {
  id: "c-area-a",
  title: "Consulta del area Comercial",
  updated_at: "2026-08-22T10:00:00Z",
  message_count: 2,
  project_id: null,
  scope_kind: "selection",
  scope_entries: [{ area_id: "area-comercial", area_name: "Comercial", sensitivities: null }],
  access_state: "ok",
};
const AREA_B_CONVERSATION: Conversation = {
  id: "c-area-b",
  title: "Consulta del area Legal",
  updated_at: "2026-08-21T10:00:00Z",
  message_count: 1,
  project_id: null,
  scope_kind: "selection",
  scope_entries: [{ area_id: "area-legal", area_name: "Legal", sensitivities: null }],
  access_state: "ok",
};
const GENERAL_CONVERSATION: Conversation = {
  id: "c-general",
  title: "Consulta en modo General",
  updated_at: "2026-08-20T10:00:00Z",
  message_count: 4,
  project_id: null,
  scope_kind: "general",
  scope_entries: [],
  access_state: "ok",
};
/**
 * A conversation the owner GROUPED into a personal project. `project_id` is a
 * value here and `null` on every other fixture in this file, which is what lets
 * the two UC-P3 assertions below tell a correct implementation from one that
 * hardwires the offer on or off.
 *
 * The project it names crosses areas by construction — the fixture above it is
 * an AREA conversation and this one is General, and the spec is explicit that a
 * personal project spans areas. That is why an area label MUST NOT be derived
 * from this field.
 */
const GROUPED_CONVERSATION: Conversation = {
  id: "c-grouped",
  title: "Consulta agrupada en un proyecto",
  updated_at: "2026-08-23T10:00:00Z",
  message_count: 3,
  project_id: "pp-1",
  scope_kind: "general",
  scope_entries: [],
  access_state: "ok",
};

const QUERY_RESPONSE: QueryResponse = {
  answer: "Un acorde es un conjunto de notas.",
  sources: [],
  status: "ok",
  confidence: 0.8,
  usage: null,
  conversation_id: "c-new",
  message_id: "msg-new",
  scope_notice: null,
};

/** The server's current history. Mutated by the `/query` stub, like the real one. */
let serverHistory: Conversation[] = [];
/** Every `DELETE /personal-projects/.../conversations/...` the UI issued. */
let removeCalls: string[] = [];

function stubBackend() {
  vi.mocked(apiClient).mockImplementation((async (
    path: string,
    init?: { method?: string }
  ) => {
    if (path === "/query" || init?.method === "POST") {
      return QUERY_RESPONSE as unknown;
    }
    if (path.startsWith("/conversations")) {
      // The stub HONORS `collection_id`, exactly as the endpoint does, and every
      // fixture below belongs to NO collection — which is the truth about rows
      // `/query` creates (`collection_id IS NULL`). Without this the stub would
      // answer the same thing filtered or not, and a hook that re-attached the
      // collection filter would be indistinguishable from the correct one.
      const collectionId = new URL(path, "http://test.local").searchParams.get(
        "collection_id"
      );
      return {
        conversations: collectionId ? [] : serverHistory,
      } as unknown;
    }
    if (path.startsWith("/personal-projects")) {
      // UC-P3's DELETE hangs off this prefix too, so the method is what
      // separates them. The write records itself in `removeCalls` and mutates
      // `serverHistory`, exactly as the endpoint does: it clears the row's
      // `project_id` and leaves the conversation itself intact in the general
      // history (`personal-projects` §quitar-o-eliminar-no-destruye-conversaciones).
      if (init?.method === "DELETE") {
        removeCalls.push(path);
        const conversationId = path.split("/conversations/")[1];
        serverHistory = serverHistory.map((c) =>
          c.id === conversationId ? { ...c, project_id: null } : c
        );
        return undefined as unknown;
      }
      // The sidebar's "PROYECTOS" section. `pp-1` is NAMED so the area-label
      // test can prove the label is not derived from a project the client can
      // resolve to a name — an empty list would make that test vacuous.
      return {
        projects: [
          {
            id: "pp-1",
            name: "Proyecto personal de prueba",
            pinned: false,
            updated_at: "2026-08-23T10:00:00Z",
          },
        ],
      } as unknown;
    }
    if (path.includes("/projects/")) {
      // The nested listing filters on the same column, so it cannot return a
      // conversation born without a collection either.
      return { conversations: [] } as unknown;
    }
    throw new Error(`unstubbed request: ${path}`);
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
  return (
    <QueryClientProvider client={queryClient}>{children}</QueryClientProvider>
  );
}

/** Emits one `/query` mutation when `fire()` is called from the test. */
let fire: () => void = () => {};
function QueryEmitter() {
  const mutation = useQueryKnowledge();
  fire = () =>
    mutation.mutate({
      collection_id: "p-1",
      question: "¿que es un acorde?",
      conversation_id: null,
    });
  return null;
}

beforeEach(() => {
  vi.clearAllMocks();
  sessionStorage.clear();
  removeCalls = [];
  mockUsePathname.mockReturnValue("/chat");
  authStore.setState({
    accessToken: "test-token",
    status: "authed",
    claims: { sub: "u-1", org_id: "org-1", jti: "jti-1", exp: 9999999999 },
  });
  collectionStore.setState({ activeCollectionId: "p-1" });
  serverHistory = [];
  stubBackend();
});

describe("sidebar person-scoped history", () => {
  it("test_sidebar_renders_the_person_scoped_history_not_the_active_project_list", async () => {
    serverHistory = [
      AREA_A_CONVERSATION,
      AREA_B_CONVERSATION,
      GENERAL_CONVERSATION,
    ];

    render(
      <Harness queryClient={makeQueryClient()}>
        <AppSidebarClient />
      </Harness>
    );

    for (const conversation of serverHistory) {
      expect(
        await screen.findByRole(
          "link",
          { name: conversation.title },
          ASYNC_TIMEOUT
        )
      ).toBeInTheDocument();
    }

    // VACUOUS-GUARD FIX (adr-040-rename-restante): `/collections/` — not the
    // pre-rename `/projects/` — is the real collection-scoped path prefix now.
    // The sidebar's history calls are all flat `/conversations` requests, so
    // checking the old literal would pass no matter what the sidebar builds.
    const urls = vi.mocked(apiClient).mock.calls.map((call) => String(call[0]));
    expect(urls.length).toBeGreaterThan(0);
    for (const url of urls) {
      expect(url).not.toContain("/collections/");
    }
  });

  // Negative control of the test above: without it, an implementation that keeps
  // passing the collection passes that test whenever the stub answers the same
  // thing for every collection.
  it("test_sidebar_history_is_unaffected_by_an_active_collection_change", async () => {
    serverHistory = [AREA_A_CONVERSATION, GENERAL_CONVERSATION];

    render(
      <Harness queryClient={makeQueryClient()}>
        <AppSidebarClient />
      </Harness>
    );

    await screen.findByRole(
      "link",
      { name: AREA_A_CONVERSATION.title },
      ASYNC_TIMEOUT
    );
    const callsBefore = vi.mocked(apiClient).mock.calls.length;

    await act(async () => {
      collectionStore.setState({ activeCollectionId: "p-2" });
    });

    expect(
      screen.getByRole("link", { name: AREA_A_CONVERSATION.title })
    ).toBeInTheDocument();
    expect(
      screen.getByRole("link", { name: GENERAL_CONVERSATION.title })
    ).toBeInTheDocument();
    // No refetch keyed by the new collection: the key does not carry one.
    expect(vi.mocked(apiClient).mock.calls.length).toBe(callsBefore);
  });

  it("test_a_newly_created_conversation_appears_in_the_sidebar_history", async () => {
    serverHistory = [AREA_A_CONVERSATION];
    const queryClient = makeQueryClient();

    render(
      <Harness queryClient={queryClient}>
        <AppSidebarClient />
        <QueryEmitter />
      </Harness>
    );

    await screen.findByRole(
      "link",
      { name: AREA_A_CONVERSATION.title },
      ASYNC_TIMEOUT
    );
    expect(
      screen.queryByRole("link", { name: "Consulta recien creada" })
    ).not.toBeInTheDocument();

    // The server now includes it — exactly what `GET /conversations` returns
    // after `/query` inserted the row.
    serverHistory = [
      {
        id: "c-new",
        title: "Consulta recien creada",
        updated_at: "2026-08-23T10:00:00Z",
        message_count: 1,
        project_id: null,
        scope_kind: "general",
        scope_entries: [],
        access_state: "ok",
      },
      ...serverHistory,
    ];

    await act(async () => {
      fire();
    });

    await waitFor(
      () =>
        expect(
          screen.getByRole("link", { name: "Consulta recien creada" })
        ).toBeInTheDocument(),
      ASYNC_TIMEOUT
    );
  });

  it("test_a_general_mode_conversation_appears_in_the_sidebar_history", async () => {
    serverHistory = [];
    render(
      <Harness queryClient={makeQueryClient()}>
        <AppSidebarClient />
        <QueryEmitter />
      </Harness>
    );

    // A conversation with NO collection at all — the case a collection-filtered
    // listing can never return.
    serverHistory = [
      {
        id: "c-new-general",
        title: "Consulta General recien creada",
        updated_at: "2026-08-23T11:00:00Z",
        message_count: 1,
        project_id: null,
        scope_kind: "general",
        scope_entries: [],
        access_state: "ok",
      },
    ];

    await act(async () => {
      fire();
    });

    await waitFor(
      () =>
        expect(
          screen.getByRole("link", { name: "Consulta General recien creada" })
        ).toBeInTheDocument(),
      ASYNC_TIMEOUT
    );
  });

  // Scenario (frontend-app-shell): una conversación bloqueada sigue en CONSULTAS con la
  // marca — listed, with its ORIGINAL title plus the client-side marker, its menu kept.
  it("test_sidebar_lists_a_blocked_conversation_with_the_unavailable_marker", async () => {
    serverHistory = [
      { ...AREA_A_CONVERSATION, title: "Contrato Arcor 2025", access_state: "blocked" },
      { ...GENERAL_CONVERSATION, access_state: "partial" },
    ];

    render(
      <Harness queryClient={makeQueryClient()}>
        <AppSidebarClient />
      </Harness>
    );

    const blocked = await screen.findByRole(
      "link",
      { name: "Contrato Arcor 2025 (Conversación no disponible)" },
      ASYNC_TIMEOUT
    );
    expect(blocked).toHaveAttribute("href", `/chat/${AREA_A_CONVERSATION.id}`);
    // The partial row carries no marker.
    expect(screen.getByRole("link", { name: GENERAL_CONVERSATION.title })).toBeInTheDocument();
    expect(screen.getAllByText(/Conversación no disponible/)).toHaveLength(1);
    // The row's actions menu is kept.
    expect(
      screen.getByRole("button", { name: /más opciones.*Contrato Arcor 2025/i })
    ).toBeInTheDocument();
  });

  it("test_sidebar_history_does_not_fetch_per_row", async () => {
    serverHistory = Array.from({ length: 20 }, (_, index) => ({
      id: `c-${index}`,
      title: `Conversacion ${index}`,
      updated_at: "2026-08-22T10:00:00Z",
      message_count: 1,
      project_id: null,
      scope_kind: "general",
      scope_entries: [],
      access_state: "ok",
    }));

    render(
      <Harness queryClient={makeQueryClient()}>
        <AppSidebarClient />
      </Harness>
    );

    await screen.findByRole("link", { name: "Conversacion 19" }, ASYNC_TIMEOUT);

    const listCalls = vi
      .mocked(apiClient)
      .mock.calls.filter((call) => String(call[0]).startsWith("/conversations"));
    expect(listCalls).toHaveLength(1);
  });

  // Scenario: y las veinte filas están rotuladas — the POSITIVE half of the test above:
  // a screen that requests nothing satisfies "no request per row" trivially, including
  // one that renders no label at all. Twenty rows with DISTINCT areas (and General rows
  // between them), so a label taken from any shared source shows up as a mismatch.
  //
  // consulta-multi-area-coleccion: the rows now mix the four label shapes of P7 —
  // General, one whole area, explicit folders, several entries — each with its OWN
  // names, and the expected label is spelled out per shape rather than recomputed
  // with the production function (which would make the assertion circular).
  it("test_sidebar_history_labels_every_row_from_its_own_payload", async () => {
    const expected: Record<string, string> = {};
    serverHistory = Array.from({ length: 20 }, (_, index): Conversation => {
      const base = {
        id: `c-${index}`,
        title: `Conversacion ${index}`,
        updated_at: "2026-08-22T10:00:00Z",
        message_count: 1,
        project_id: null,
        access_state: "ok" as const,
      };
      switch (index % 4) {
        case 0:
          expected[base.id] = "Todas";
          return { ...base, scope_kind: "general", scope_entries: [] };
        case 1:
          expected[base.id] = `Area numero ${index}`;
          return {
            ...base,
            scope_kind: "selection",
            scope_entries: [{ area_id: `area-${index}`, area_name: `Area numero ${index}`, sensitivities: null }],
          };
        case 2:
          expected[base.id] = `Area numero ${index} · Restringido`;
          return {
            ...base,
            scope_kind: "selection",
            scope_entries: [
              { area_id: `area-${index}`, area_name: `Area numero ${index}`, sensitivities: ["restringido"] },
            ],
          };
        default:
          expected[base.id] = `Area numero ${index} + 1`;
          return {
            ...base,
            scope_kind: "selection",
            scope_entries: [
              { area_id: `area-${index}`, area_name: `Area numero ${index}`, sensitivities: null },
              { area_id: "area-otra", area_name: "Otra", sensitivities: ["confidencial"] },
            ],
          };
      }
    });

    render(
      <Harness queryClient={makeQueryClient()}>
        <AppSidebarClient />
      </Harness>
    );

    await screen.findByRole("link", { name: "Conversacion 19" }, ASYNC_TIMEOUT);
    for (const conversation of serverHistory) {
      const link = screen.getByRole("link", { name: conversation.title });
      const label = link.parentElement?.querySelector("p")?.textContent;
      expect({ id: conversation.id, label }).toEqual({
        id: conversation.id,
        label: expected[conversation.id],
      });
    }
    const listCalls = vi
      .mocked(apiClient)
      .mock.calls.filter((call) => String(call[0]).startsWith("/conversations"));
    expect(listCalls).toHaveLength(1);
  });

  // RETIRED/REPOINTED (B2): this test used to assert
  // `test_conversation_list_item_renders_no_area_label_without_contract_support`
  // — that the row rendered NO area label, because the listing projection did
  // not yet transport `scope_kind`/`area_id`/`area_name`. That contract now
  // exists end-to-end (backend LEFT JOIN, `ConversationSummaryOut`, `Conversation`
  // TS type), so asserting the ABSENCE of a label would now be a test whose name
  // and body affirm something the code no longer does. This body asserts the
  // CURRENT, correct behaviour instead: the row renders its OWN area_name, and
  // it is still never derived from the active collection (`project_id: null`
  // on this fixture and an unrelated `activeCollectionId` in the store).
  it("test_conversation_list_item_renders_its_own_area_label_now_that_the_contract_exists", async () => {
    serverHistory = [AREA_A_CONVERSATION];
    collectionStore.setState({ activeCollectionId: "p-1" });

    render(
      <Harness queryClient={makeQueryClient()}>
        <AppSidebarClient />
      </Harness>
    );

    const row = await screen.findByRole(
      "link",
      { name: AREA_A_CONVERSATION.title },
      ASYNC_TIMEOUT
    );
    // The Link's own accessible name/textContent stays EXACTLY the title — the
    // area label renders as a sibling, never nested inside the anchor.
    expect(row.textContent).toBe(AREA_A_CONVERSATION.title);
    expect(screen.getByText(AREA_A_CONVERSATION.scope_entries[0].area_name)).toBeInTheDocument();
    expect(screen.queryByText("Todas")).not.toBeInTheDocument();
    expect(screen.queryByText("p-1")).not.toBeInTheDocument();
  });
});

/**
 * personal-projects §el-par-que-uc-p3-necesita-viaja-en-la-respuesta and
 * chat-query §sidebar-area-label-requires-a-contract-that-today-does-not-exist.
 *
 * The END-TO-END half: the REAL `useConversations` reading a REAL stubbed
 * `GET /conversations`, so what is asserted is the row the CONTRACT produced
 * rather than a fixture handed to a component.
 */
describe("sidebar history — UC-P3 over the real contract", () => {
  it("test_conversation_list_item_does_not_derive_an_area_label_from_project_id", async () => {
    // The CONTROL the previous area-label test lacked. That one renders any row,
    // so an implementation deriving the label ONLY when `project_id` is set
    // passes it exactly like the correct one. This row IS grouped, and the
    // project resolves to a KNOWN NAME in the client's cache, so if the row
    // fabricated a label from either the id or the name it would show here.
    //
    // A personal project is not an area: it is the owner's grouper and it spans
    // areas, so there is no area to derive. MUST NOT do it.
    serverHistory = [GROUPED_CONVERSATION];
    collectionStore.setState({ activeCollectionId: "p-1" });

    render(
      <Harness queryClient={makeQueryClient()}>
        <AppSidebarClient />
      </Harness>
    );

    const row = await screen.findByRole(
      "link",
      { name: GROUPED_CONVERSATION.title },
      ASYNC_TIMEOUT
    );
    expect(row.textContent).toBe(GROUPED_CONVERSATION.title);
    // rebrand-tekiio-ui B8: a General row's area label is `Todas` — the mode's label,
    // not the project's name nor the active collection.
    expect(row.parentElement?.querySelector("p")?.textContent).toBe("Todas");
    expect(screen.queryByText("General")).not.toBeInTheDocument();
    expect(screen.queryByText("pp-1")).not.toBeInTheDocument();
    expect(
      screen.queryByText("Proyecto personal de prueba", {
        selector: "a *, a",
      })
    ).not.toBeInTheDocument();
  });

  it("removing from a project leaves the row ungrouped in the history", async () => {
    const user = userEvent.setup();
    serverHistory = [GROUPED_CONVERSATION];

    render(
      <Harness queryClient={makeQueryClient()}>
        <AppSidebarClient />
      </Harness>
    );

    await screen.findByRole(
      "link",
      { name: GROUPED_CONVERSATION.title },
      ASYNC_TIMEOUT
    );

    await user.click(
      screen.getByRole("button", {
        name: new RegExp(`más opciones para "${GROUPED_CONVERSATION.title}"`, "i"),
      })
    );
    await user.click(screen.getByRole("menuitem", { name: /quitar del proyecto/i }));

    // The confirmation is REQUIRED, and this assertion is the half that proves
    // it: *"Las dos acciones MUST pedir confirmación explícita en la UI"*. Before
    // confirming, NO request may have been issued.
    expect(removeCalls).toEqual([]);

    await user.click(screen.getByRole("button", { name: /^quitar$/i }));

    await waitFor(
      () =>
        expect(removeCalls).toEqual([
          `/personal-projects/pp-1/conversations/${GROUPED_CONVERSATION.id}`,
        ]),
      ASYNC_TIMEOUT
    );

    // The conversation SURVIVES — it is still in the general history, which is
    // the whole point of UC-P3 being non-destructive.
    const stillThere = await screen.findByRole(
      "link",
      { name: GROUPED_CONVERSATION.title },
      ASYNC_TIMEOUT
    );
    expect(stillThere).toBeInTheDocument();

    // And it stops offering the action, because the refreshed row says
    // `project_id: null`. Without the invalidation the menu would keep offering
    // a remove that now 404s.
    await waitFor(async () => {
      await user.click(
        screen.getByRole("button", {
          name: new RegExp(`más opciones para "${GROUPED_CONVERSATION.title}"`, "i"),
        })
      );
      expect(
        screen.queryByRole("menuitem", { name: /quitar del proyecto/i })
      ).not.toBeInTheDocument();
    }, ASYNC_TIMEOUT);
  });
});
