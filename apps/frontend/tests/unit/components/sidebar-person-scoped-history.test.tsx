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
 * Spec: sidebar-agente-de-soporte-variant-renders-conversation-list
 * (frontend-app-shell delta), conversation-mutations-invalidate-sidebar-list-query
 * (chat-query delta).
 */

import { describe, it, expect, beforeEach, vi } from "vitest";
import { render, screen, waitFor, act } from "@testing-library/react";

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
import { projectStore } from "@/stores/projectStore";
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

import { apiClient } from "@/lib/api/client";

// ---------------------------------------------------------------------------
// Fixtures
// ---------------------------------------------------------------------------

const AREA_A_CONVERSATION: Conversation = {
  id: "c-area-a",
  title: "Consulta del area Comercial",
  updated_at: "2026-08-22T10:00:00Z",
  message_count: 2,
};
const AREA_B_CONVERSATION: Conversation = {
  id: "c-area-b",
  title: "Consulta del area Legal",
  updated_at: "2026-08-21T10:00:00Z",
  message_count: 1,
};
const GENERAL_CONVERSATION: Conversation = {
  id: "c-general",
  title: "Consulta en modo General",
  updated_at: "2026-08-20T10:00:00Z",
  message_count: 4,
};

const QUERY_RESPONSE: QueryResponse = {
  answer: "Un acorde es un conjunto de notas.",
  sources: [],
  status: "ok",
  confidence: 0.8,
  usage: null,
  conversation_id: "c-new",
  message_id: "msg-new",
};

/** The server's current history. Mutated by the `/query` stub, like the real one. */
let serverHistory: Conversation[] = [];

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
      // PR4: the sidebar's "PROYECTOS" section. Stubbed empty so this file
      // keeps asserting the HISTORY and nothing else — an unstubbed request
      // here would throw inside the query and leave a rejected promise whose
      // noise is indistinguishable from a real regression.
      return { projects: [] } as unknown;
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
      project_id: "p-1",
      question: "¿que es un acorde?",
      conversation_id: null,
    });
  return null;
}

beforeEach(() => {
  vi.clearAllMocks();
  sessionStorage.clear();
  mockUsePathname.mockReturnValue("/chat");
  authStore.setState({
    accessToken: "test-token",
    status: "authed",
    claims: { sub: "u-1", org_id: "org-1", jti: "jti-1", exp: 9999999999 },
  });
  projectStore.setState({ activeProjectId: "p-1" });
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

    const urls = vi.mocked(apiClient).mock.calls.map((call) => String(call[0]));
    expect(urls.length).toBeGreaterThan(0);
    for (const url of urls) {
      expect(url).not.toContain("/projects/");
    }
  });

  // Negative control of the test above: without it, an implementation that keeps
  // passing the project passes that test whenever the stub answers the same
  // thing for every project.
  it("test_sidebar_history_is_unaffected_by_an_active_project_change", async () => {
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
      projectStore.setState({ activeProjectId: "p-2" });
    });

    expect(
      screen.getByRole("link", { name: AREA_A_CONVERSATION.title })
    ).toBeInTheDocument();
    expect(
      screen.getByRole("link", { name: GENERAL_CONVERSATION.title })
    ).toBeInTheDocument();
    // No refetch keyed by the new project: the key does not carry one.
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

  it("test_sidebar_history_does_not_fetch_per_row", async () => {
    serverHistory = Array.from({ length: 20 }, (_, index) => ({
      id: `c-${index}`,
      title: `Conversacion ${index}`,
      updated_at: "2026-08-22T10:00:00Z",
      message_count: 1,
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

  it("test_conversation_list_item_renders_no_area_label_without_contract_support", async () => {
    // The listing projection is exactly {id, title, updated_at, message_count}
    // (conversation-endpoints). There is no collection_id, no scope_kind and no
    // area name, so a row MUST NOT render an area label — deriving one from the
    // active project would be the lying row Addendum 2 rejects.
    serverHistory = [AREA_A_CONVERSATION];
    projectStore.setState({ activeProjectId: "p-1" });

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
    expect(row.textContent).toBe(AREA_A_CONVERSATION.title);
    expect(screen.queryByText("Todas")).not.toBeInTheDocument();
    expect(screen.queryByText("p-1")).not.toBeInTheDocument();
  });
});
