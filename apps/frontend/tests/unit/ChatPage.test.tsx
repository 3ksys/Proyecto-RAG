/**
 * ChatPage.test.tsx — Strict TDD (RED first). Fase 8 (WU-8), task 8.1.
 *
 * Retires `tests/unit/ChatPageLayout.test.tsx`. That file was the de-facto test of the
 * two-pane layout — named after the PAGE, not the component, and asserting
 * `DocumentsSidebar` + `ChatPanel` both render (chat-query spec.md's own annotation:
 * "no son cuatro componentes y sus cuatro tests" — it is 4 components + 3 homonymous
 * tests + that one layout test). `ChatTwoPaneLayout.tsx` itself never had its own test.
 *
 * `chat/page.tsx` now renders a single column: `ChatPanel` directly, no
 * `ChatTwoPaneLayout` and no `DocumentsSidebar`/`DocSearchInput`/`SourceFilterChips`
 * anywhere in its import graph. Path is NEW (not a rewrite of `ChatPageLayout.test.tsx`
 * in place) so the file name always describes what it currently asserts — a file
 * called `ChatPageLayout` that flipped from asserting two panes to asserting one column
 * would be a name that no longer describes its own content.
 *
 * chat-url-canonicalization retires `test_new_param_url_is_not_canonicalized_after_
 * first_answer` and replaces it with the inverse contract (see the comment above the
 * replacement block at the bottom of this file for the defect that forced it).
 *
 * Spec: chat-route-single-column-without-two-pane-layout,
 *       conversation-route-intent-resolves-panel-state,
 *       new-chat-url-is-canonicalized-after-first-answer,
 *       single-query-client-for-app,
 *       las-rutas-de-chat-no-se-gatean-con-una-coleccion-seleccionada,
 *       selector-de-coleccion-se-puebla-del-conjunto-resuelto-y-no-gatea-el-chat
 */

import { readFileSync, existsSync } from "fs";
import { resolve } from "path";
import { describe, it, expect, vi, beforeEach } from "vitest";
import { act, render as rtlRender, renderHook, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import React from "react";
import { ROOT } from "@/tests/unit/helpers/tsxScan";
import type {
  AccessState,
  Conversation,
  ConversationDetail,
  ConversationDetailScopeEntry,
  QueryResponse,
} from "@/types/api";
import { IntlProvider } from "@/tests/unit/helpers/intl";
import es from "@/messages/es.json";
import { chatQueryDraftStore } from "@/stores/chatQueryDraftStore";
import { GENERAL_SCOPE } from "@/lib/chat/scopeSelection";

// Mock dependencies that are organisms with side effects — same shape as the retired
// ChatPageLayout.test.tsx, minus `useSources` (ChatPanel never called it; that hook
// belonged to the now-deleted DocumentsSidebar).
vi.mock("@/lib/api/useQueryKnowledge");
// streaming-e-hilo-de-conversacion: this file mocks TanStack's client, so the vote
// mutation is replaced by an inert hook that shows the persisted vote as-is.
vi.mock("@/lib/api/useAnswerFeedback", () => ({
  useAnswerFeedback: () => ({
    vote: () => {},
    displayed: (_messageId: string, persisted: unknown) => persisted,
    isVoting: () => false,
    error: null,
  }),
}));
vi.mock("@/lib/auth/useAuth");
// ChatPanel (rendered by ChatPage) also calls these two hooks directly (added in
// slice (b), Phase 1/2). They were never mocked here, so — once the mocked
// QueryClientProvider below stops providing a real react-query context — a real
// `useQuery` call inside them throws "No QueryClient set". Automocked (not a static
// factory) so unit 11's tests can assert WHICH arguments ChatPanel derived from the
// `conversationId` prop it received — mirroring `mockQueryKnowledge` below, and the
// same "mock the hook, not the component" convention `AppSidebarClient.test.tsx`/
// `AppTopBarClient.test.tsx` already established.
// `useConversationTurns` is spied, but `conversationTurnsQueryOptions` is kept REAL
// (chat-url-canonicalization). A blanket automock would stub the factory to a `vi.fn()`
// returning `undefined`, and the prefetch assertion below would then be asserting on
// the mock instead of on the key the page actually warms. With the real factory, the
// `queryKey` assertion is an end-to-end check that the page prefetches the entry the
// hook reads. `apiClient` comes along in the import graph but is never invoked — the
// queryFn only runs inside a real QueryClient, and `prefetchQuery` here is a spy.
vi.mock("@/lib/api/useConversationTurns", async () => {
  const actual = await vi.importActual<
    typeof import("@/lib/api/useConversationTurns")
  >("@/lib/api/useConversationTurns");
  return { ...actual, useConversationTurns: vi.fn() };
});
vi.mock("@/lib/api/useLatestConversation");
// nueva-consulta-en-proyecto-personal: attach_project_id capture-at-issue-time
// (chat-query §attach-project-id-se-captura-al-emitir-la-consulta-no-al-resolverla).
// The grouping PUT this page fires from `handleConversationAdopted` — mocked here so
// the three tests below can assert on it without a real personal-projects backend.
vi.mock("@/lib/api/useAssignConversationToProject");
// general-query-scope §el-scope-de-conversacion-es-un-valor-persistido: ChatPanel
// (rendered by ChatPage) now also calls this to look an existing conversation's
// own scope up. Mocked for the same reason as the two hooks above.
vi.mock("@/lib/api/useConversations");
// figma-conversation-chrome, slice a, unit 11: chat/page.tsx now reads the `new`
// search param (conversation-route-intent-resolves-panel-state). Mutable module-level
// variable, mirroring login-page.test.tsx's own next/navigation mock convention.
let searchParams = new URLSearchParams();
// chat-url-canonicalization: the page now also OWNS the routing side of the adoption
// (`router.replace`), so `useRouter` joins the mock. Spies are recreated per test in
// `beforeEach` via `mockRouter`/`mockQueryClient` so call ordering is per-test state.
const routerSpies = { replace: vi.fn(), push: vi.fn() };
vi.mock("next/navigation", () => ({
  useSearchParams: () => searchParams,
  useRouter: () => routerSpies,
}));
// chat-url-canonicalization / RELI-002: the active project must be able to CHANGE
// mid-test, so the mocked store hook reads a mutable module-level variable (reset in
// `beforeEach`) instead of returning a frozen literal — same convention as
// `searchParams` above. A collection switch ends in exactly this: the store hook
// returns a different id and the page re-renders. (hide-chat-collection-selector: no
// production control performs that switch any more; the page logic is still tested.)
// `ChatPanel` (the page puts no `key` on it), which is what makes an in-flight
// `/query` outlive the switch.
//
// A5 widens it to `string | null`: `null` is the empty-set titleholder's PERMANENT
// state, not a transient one — `GET /collections` returns `[]` for ever for a Member
// whose Level enables no folder — and the page must mount the panel anyway.
let activeCollectionId: string | null = "proj-test";
vi.mock("@/stores/collectionStore", () => ({
  useActiveCollectionId: () => activeCollectionId,
  collectionStore: { getState: () => ({ setActiveCollectionId: vi.fn() }) },
}));
// A5: the EMPTY catalogue is a LEGAL configuration, so this mock is mutable and reset
// per test — same convention as `activeCollectionId` above.
// hide-chat-collection-selector: neither chat page calls `useCollections` any more. The
// mock is KEPT so that `test_chat_renders_no_collection_selector` has a non-empty
// catalogue to NOT render — and so a regression that re-imports the hook gets data
// instead of a missing-QueryClient crash that would fail for the wrong reason.
let projects: { id: string; name: string }[] = [
  { id: "proj-test", name: "Test Project" },
];
vi.mock("@/lib/api/useCollections", () => ({
  useCollections: () => ({ data: projects }),
}));
// chat-url-canonicalization: the page reads the ROOT client via `useQueryClient` (never
// a second instance — `single-query-client-for-app`). This file renders `ChatPage`
// without a real provider, so `useQueryClient` is stubbed to one spy object whose
// `prefetchQuery` the tests below drive.
// `invalidateQueries`: the REAL `useQueryKnowledge` some tests mount reads this client
// too, and its settle paths invalidate the conversation caches
// (streaming-e-hilo-de-conversacion).
const queryClientSpies = { prefetchQuery: vi.fn(), setQueryData: vi.fn(), invalidateQueries: vi.fn() };
vi.mock("@tanstack/react-query", async () => {
  const actual = await vi.importActual<typeof import("@tanstack/react-query")>(
    "@tanstack/react-query"
  );
  return {
    ...actual,
    QueryClient: class {
      constructor() {}
      getDefaultOptions() {
        return {};
      }
    },
    QueryClientProvider: ({ children }: { children: React.ReactNode }) => <>{children}</>,
    useQueryClient: () => queryClientSpies,
  };
});

import { useQueryKnowledge } from "@/lib/api/useQueryKnowledge";
import type { QueryInput } from "@/lib/api/useQueryKnowledge";
import { useAuth } from "@/lib/auth/useAuth";
import { useConversationTurns } from "@/lib/api/useConversationTurns";
import { useLatestConversation } from "@/lib/api/useLatestConversation";
import { useConversations } from "@/lib/api/useConversations";
import { useAssignConversationToProject } from "@/lib/api/useAssignConversationToProject";
import { toastStore } from "@/stores/toastStore";
import ChatPage from "@/app/(app)/chat/page";
// A5: two of the scenarios below are about BOTH chat routes at once ("el mensaje no
// queda en ninguna de las dos", "las dos rutas pueblan el selector desde el
// endpoint"). Asserting them per-file would let one route drift while the other
// stayed green, which is exactly the half-fixed state A5 exists to close — the
// sidebar listing a conversation the page refuses to open.
import ChatConversationPage from "@/app/(app)/chat/[conversationId]/page";

type UseQueryKnowledgeReturn = ReturnType<typeof useQueryKnowledge>;

// rebrand-tekiio-ui B7: the "Área de consulta" selector reads its copy through
// next-intl, so both chat routes render inside the REAL provider and catalogue.
function render(ui: React.ReactElement) {
  return rtlRender(ui, { wrapper: IntlProvider });
}

function mockQueryKnowledge(overrides: Partial<UseQueryKnowledgeReturn> = {}) {
  vi.mocked(useQueryKnowledge).mockReturnValue({
    mutate: vi.fn(),
    isPending: false,
    isSuccess: false,
    data: undefined,
    error: null,
    reset: vi.fn(),
    abort: vi.fn(),
    streaming: null,
    ...overrides,
  } as UseQueryKnowledgeReturn);
}

/**
 * AUTH_CLAIMS — the session's claims, WITHOUT `project_ids` (PR2b retired it from
 * `MeResponse` and from `Claims`). Named so
 * the deleted `test_chat_pages_populate_the_selector_from_the_projects_endpoint` could
 * assert its own GIVEN instead of assuming it. Kept as the shared session fixture.
 */
const AUTH_CLAIMS = {
  sub: "user-1",
  org_id: "org-1",
  jti: "jti-1",
  exp: 9999999999,
};

/**
 * areaAccess — the session's granted areas (`claims.area_access`), mutable and reset
 * per test like `projects` below. Empty by default: no pre-B7 test declares one.
 */
let areaAccess: {
  area_id: string;
  area_name: string;
  sensitivities: string[];
  is_own_area: boolean;
}[] = [];

function mockAuth() {
  vi.mocked(useAuth).mockReturnValue({
    claims: { ...AUTH_CLAIMS, area_access: areaAccess },
    isAuthed: true,
    status: "authed",
    login: async () => {},
    logout: async () => {},
  } as ReturnType<typeof useAuth>);
}

/**
 * ANSWER — the mutation response a submitted question resolves to. Its
 * `conversation_id` is the id the `?new=1` tab adopts and the page canonicalizes to.
 */
const ANSWER: QueryResponse = {
  answer: "Un acorde es un conjunto de notas.",
  sources: [],
  status: "ok",
  confidence: 0.82,
  retrieval_agreement: 0.82,
  usage: null,
  conversation_id: "conv-adopted-1",
  message_id: "msg-adopted-1",
  scope_notice: null,
};

/**
 * MockOnSuccess — see the identical alias in `ChatPanel.test.tsx`. The second
 * argument is the variables the mutation was ISSUED with; TanStack keeps them per
 * mutation (`mutation.js:123`) while re-reading the CALLBACK from the latest render
 * (`useMutation.js:20-21` -> `mutationObserver.js:34-35`). Both halves are pinned
 * against the real library in `tests/unit/lib/api/useQueryKnowledge.test.ts`.
 */
type MockOnSuccess = (data: QueryResponse, variables: QueryInput) => void;

type MockHookOptions = { onSuccess?: MockOnSuccess };

/**
 * mockQueryKnowledgeWithDeferredSubmit — the answer lands only when the test says so.
 *
 * The abandonment tests need a real window between "the user submitted" and "the
 * answer arrived", because that is where the user navigates away or switches project.
 * `mockQueryKnowledgeWithAsyncSubmit` resolves on a microtask that `await
 * user.click(...)` has already flushed, leaving no such window; `/query` runs an LLM
 * pipeline, so in production it is seconds wide.
 */
function mockQueryKnowledgeWithDeferredSubmit(response: QueryResponse) {
  const latestOnSuccessRef: { current?: MockOnSuccess } = {};
  let issuedVariables: QueryInput | undefined;
  const stableMutate = (variables: QueryInput) => {
    issuedVariables = variables;
  };
  vi.mocked(useQueryKnowledge).mockImplementation((options?: MockHookOptions) => {
    latestOnSuccessRef.current = options?.onSuccess;
    return {
      mutate: stableMutate,
      isPending: false,
      isSuccess: false,
      data: undefined,
      error: null,
      reset: vi.fn(),
      abort: vi.fn(),
      streaming: null,
    } as unknown as UseQueryKnowledgeReturn;
  });
  return {
    resolve() {
      latestOnSuccessRef.current?.(response, issuedVariables as QueryInput);
    },
  };
}

/**
 * mockQueryKnowledgeWithAsyncSubmit — mirrors `ChatPanel.test.tsx`'s helper of the
 * same shape, for the same two reasons documented there: `onSuccess` must be read
 * from the LATEST render (TanStack keeps a mutable options ref, so a mock that closes
 * over the render `mutate()` came from would invoke a stale closure), and it must fire
 * asynchronously, after `setPendingQuestion`'s render has committed.
 *
 * Needed here — not just in `ChatPanel.test.tsx` — because canonicalization is an
 * integration between the panel (which adopts the id) and the page (which routes on
 * it). Mocking the panel away would leave the seam untested.
 */
function mockQueryKnowledgeWithAsyncSubmit(response: QueryResponse) {
  const latestOnSuccessRef: { current?: MockOnSuccess } = {};
  const stableMutate = (variables: QueryInput) => {
    Promise.resolve().then(() => latestOnSuccessRef.current?.(response, variables));
  };
  vi.mocked(useQueryKnowledge).mockImplementation(
    (options?: MockHookOptions) => {
      latestOnSuccessRef.current = options?.onSuccess;
      return {
        mutate: stableMutate,
        isPending: false,
        isSuccess: false,
        data: undefined,
        error: null,
        reset: vi.fn(),
        abort: vi.fn(),
        streaming: null,
      } as unknown as UseQueryKnowledgeReturn;
    }
  );
}

/**
 * mockQueryKnowledgeWithInterruptedSubmit — the query's stream is CUT: the hook-level
 * `onInterrupted` (read from the LATEST render, like `onSuccess`) fires on a microtask
 * with the conversation `meta` announced, or `null` for a cut before `meta`.
 */
function mockQueryKnowledgeWithInterruptedSubmit(announcedConversationId: string | null) {
  type OnInterrupted = (announced: string | null, variables: QueryInput) => void;
  const latestOnInterruptedRef: { current?: OnInterrupted } = {};
  let deliveries = 0;
  const stableMutate = (variables: QueryInput) => {
    Promise.resolve().then(() => {
      deliveries += 1;
      latestOnInterruptedRef.current?.(announcedConversationId, variables);
    });
  };
  vi.mocked(useQueryKnowledge).mockImplementation(
    (options?: { onInterrupted?: OnInterrupted }) => {
      latestOnInterruptedRef.current = options?.onInterrupted;
      return {
        mutate: stableMutate,
        isPending: false,
        isSuccess: false,
        data: undefined,
        error: null,
        reset: vi.fn(),
        abort: vi.fn(),
        streaming: null,
      } as unknown as UseQueryKnowledgeReturn;
    }
  );
  return { deliveries: () => deliveries };
}

async function submitQuestion(question: string) {
  const user = userEvent.setup();
  await user.type(screen.getByLabelText("Pregunta"), question);
  await user.click(screen.getByRole("button", { name: /enviar/i }));
}

/**
 * deferred — a promise the test resolves by hand. The ORDERING guarantee cannot be
 * proven by a call-order array: both calls would appear in it even if the navigation
 * never waited. Holding the prefetch unresolved and asserting `router.replace` has NOT
 * fired yet is what actually pins "prefetch BEFORE navigate", which is the whole
 * anti-flash contract.
 */
function deferred() {
  let resolveFn: () => void = () => {};
  let rejectFn: (reason?: unknown) => void = () => {};
  const promise = new Promise<void>((res, rej) => {
    resolveFn = res;
    rejectFn = rej;
  });
  return { promise, resolve: resolveFn, reject: rejectFn };
}

// figma-conversation-chrome, slice a, unit 11: the default return values ChatPanel's
// two conversation-history hooks need.
function mockConversationHistoryHooks() {
  vi.mocked(useConversationTurns).mockReturnValue({
    data: undefined,
    isLoading: false,
    refetch: vi.fn(),
  } as unknown as ReturnType<typeof useConversationTurns>);
  vi.mocked(useLatestConversation).mockReturnValue({
    data: null,
    isLoading: false,
  } as unknown as ReturnType<typeof useLatestConversation>);
  vi.mocked(useConversations).mockReturnValue({
    data: [],
    isLoading: false,
  } as unknown as ReturnType<typeof useConversations>);
}

// nueva-consulta-en-proyecto-personal: the assign-to-project mutation's `mutate`
// spy, reset per test in `beforeEach` — same convention as `routerSpies`/
// `queryClientSpies` above (a frozen module-level `vi.fn()` would leak call counts
// across tests).
let assignConversationToProjectMutate: ReturnType<typeof vi.fn>;

describe("chat/page.tsx — single-column layout (Fase 8/WU-8)", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    searchParams = new URLSearchParams();
    activeCollectionId = "proj-test";
    projects = [{ id: "proj-test", name: "Test Project" }];
    areaAccess = [];
    // Default: a resolved prefetch, so tests that only care about the navigation do
    // not have to drive the promise themselves.
    queryClientSpies.prefetchQuery.mockResolvedValue(undefined);
    mockQueryKnowledge();
    mockAuth();
    mockConversationHistoryHooks();
    assignConversationToProjectMutate = vi.fn();
    vi.mocked(useAssignConversationToProject).mockReturnValue({
      mutate: assignConversationToProjectMutate,
      isPending: false,
      isSuccess: false,
      data: undefined,
      error: null,
      reset: vi.fn(),
      abort: vi.fn(),
      streaming: null,
    } as unknown as ReturnType<typeof useAssignConversationToProject>);
  });

  it("test_chat_page_does_not_import_two_pane_layout_or_documents_sidebar", () => {
    // Scoped to the IMPORT GRAPH (the spec scenario's exact wording), not to prose —
    // the file's own header comment may still narrate the retirement by name.
    const source = readFileSync(resolve(ROOT, "app/(app)/chat/page.tsx"), "utf-8");
    const importLines = source
      .split("\n")
      .filter((line) => /^\s*import\b/.test(line))
      .join("\n");
    expect(importLines).not.toMatch(/ChatTwoPaneLayout/);
    expect(importLines).not.toMatch(/DocumentsSidebar/);
    expect(importLines).not.toMatch(/DocSearchInput/);
    expect(importLines).not.toMatch(/SourceFilterChips/);
  });

  it("test_two_pane_layout_files_and_their_tests_are_deleted: the eight retired paths no longer exist on disk", () => {
    const retiredPaths = [
      "components/organisms/ChatTwoPaneLayout.tsx",
      "components/organisms/DocumentsSidebar.tsx",
      "components/molecules/DocSearchInput.tsx",
      "components/molecules/SourceFilterChips.tsx",
      "tests/unit/ChatPageLayout.test.tsx",
      "tests/unit/DocumentsSidebar.test.tsx",
      "tests/unit/DocSearchInput.test.tsx",
      "tests/unit/SourceFilterChips.test.tsx",
    ];
    for (const relPath of retiredPaths) {
      expect(existsSync(resolve(ROOT, relPath))).toBe(false);
    }
  });

  it("test_chat_page_renders_chat_panel_directly_without_documents_sidebar", () => {
    render(<ChatPage />);
    // ChatPanel's composer renders directly — no two-pane wrapper, no sidebar.
    expect(screen.getByRole("textbox", { name: /pregunta/i })).toBeInTheDocument();
    expect(screen.queryByTestId("documents-sidebar")).not.toBeInTheDocument();
    expect(screen.queryByTestId("sidebar-rail")).not.toBeInTheDocument();
  });

  // Req: single-query-client-for-app — the app MUST use a single QueryClient (mounted
  // in app/providers.tsx). chat/page.tsx MUST NOT instantiate/mount a second one.
  //
  // NARROWED by chat-url-canonicalization, deliberately, back to exactly what the
  // requirement says ("no importa ni renderiza `QueryClientProvider`"). The retired
  // third assertion forbade the whole `@tanstack/react-query` MODULE, which is
  // stricter than the ratified text and would forbid `useQueryClient` — the one API
  // that READS the single root client and is therefore the requirement's own
  // mechanism, not a violation of it. The two assertions that pin the actual defect
  // (a nested provider, a second instance) are unchanged, and the positive assertion
  // below makes "reaches the root client" checkable instead of merely unforbidden.
  it("test_chat_page_does_not_mount_a_nested_query_client_provider", () => {
    const source = readFileSync(resolve(ROOT, "app/(app)/chat/page.tsx"), "utf-8");
    expect(source).not.toMatch(/QueryClientProvider/);
    expect(source).not.toMatch(/new QueryClient\(/);
    expect(source).toMatch(/useQueryClient\(\)/);
  });

  // Req: chat-page-comment-does-not-claim-removed-search-capability (VER-007). The
  // header docblock MUST NOT describe /sources (or DocumentsSidebar in that same
  // comment) as having search/filter capability — RELI-002 removed it.
  it("test_chat_page_docblock_does_not_claim_search_capability_at_sources", () => {
    const source = readFileSync(resolve(ROOT, "app/(app)/chat/page.tsx"), "utf-8");
    const docblockMatch = source.match(/\/\*\*[\s\S]*?\*\//);
    expect(docblockMatch).not.toBeNull();
    const docblock = docblockMatch![0];
    expect(docblock).not.toMatch(/search/i);
    expect(docblock).not.toMatch(/filter/i);
    expect(docblock).not.toMatch(/buscar/i);
    expect(docblock).not.toMatch(/filtrar/i);
  });

  // -------------------------------------------------------------------------
  // Unit 11 — conversation-route-intent-resolves-panel-state
  // -------------------------------------------------------------------------

  it("test_chat_page_new_param_passes_null_conversation_id_to_chat_panel", () => {
    searchParams = new URLSearchParams("new=1");
    // PR3c removed `useLatestConversation`'s parameter (the history is per
    // person, not per project), so "resume-latest is disabled" is asserted where
    // it is OBSERVABLE instead of by the argument the hook was called with: a
    // latest conversation that DOES resolve is still never adopted.
    vi.mocked(useLatestConversation).mockReturnValue({
      data: {
        id: "c-latest",
        title: "La mas reciente",
        updated_at: "2026-08-22T10:00:00Z",
        message_count: 1,
      },
      isLoading: false,
    } as unknown as ReturnType<typeof useLatestConversation>);

    render(<ChatPage />);

    expect(useConversationTurns).not.toHaveBeenCalledWith(
      expect.anything(),
      "c-latest"
    );
  });

  // -------------------------------------------------------------------------
  // PR6-C (areas-niveles-proyectos-mvp1) — the scope a home card preselected
  // (frontend-home §"la primera pregunta de la pestaña usa el scope
  // preseleccionado sin reelegirlo") MUST reach the `/query` mutation, not just
  // the URL. `test_area_card_navigates_to_chat_with_its_area_preselected`
  // (HomeClient.test.tsx) already covers the NAVIGATION half; these two cover
  // the half it cannot — what the mutation is actually called with — and are a
  // deliberate PAIR (area, then the symmetric general case) so a fix that
  // hardcodes either scope cannot pass both.
  // -------------------------------------------------------------------------

  it("test_first_query_from_a_scoped_card_carries_the_preselected_scope", async () => {
    searchParams = new URLSearchParams("new=1&scope=area&area_id=a-1");
    const mutate = vi.fn();
    mockQueryKnowledge({ mutate });

    render(<ChatPage />);
    await submitQuestion("¿qué es un acorde?");

    expect(mutate).toHaveBeenCalledWith(
      expect.objectContaining({ selection: { kind: "selection", entries: [{ areaId: "a-1", sensitivities: "all" }] } })
    );
  });

  it("test_first_query_from_the_general_card_carries_scope_general", async () => {
    searchParams = new URLSearchParams("new=1&scope=general");
    const mutate = vi.fn();
    mockQueryKnowledge({ mutate });

    render(<ChatPage />);
    await submitQuestion("¿qué es un acorde?");

    expect(mutate).toHaveBeenCalledWith(
      expect.objectContaining({ selection: { kind: "general" } })
    );
    // Negative half: a fix that always attaches an area_id (e.g. a stale one
    // left over from a previous card) would still pass the assertion above.
    const [callArgs] = mutate.mock.calls[0] as [Record<string, unknown>];
    expect(callArgs).not.toHaveProperty("area_id");
  });

  // -------------------------------------------------------------------------
  // chat-url-canonicalization (RETIRES decision D4 of figma-conversation-chrome)
  //
  // `test_new_param_url_is_not_canonicalized_after_first_answer` is RETIRED here and
  // replaced by the four tests below, which assert the INVERSE contract. D4 froze the
  // URL and accounted only for "reloading a `?new=1` tab shows a blank composer"; it
  // did not foresee that the screen's primary control dies. The sidebar's "Nueva
  // consulta" is a FIXED `href="/chat?new=1"` (`AppSidebar.tsx:140`), so a `?new=1`
  // tab that had answered was already ON that URL: no prop change, the panel's
  // render-phase prop guard compared `null !== null`, and the conversation stayed on
  // screen. Canonicalizing moves every case onto the cross-page-file remount that
  // already worked.
  // -------------------------------------------------------------------------

  it("test_new_param_url_is_canonicalized_after_first_answer", async () => {
    searchParams = new URLSearchParams("new=1");
    mockQueryKnowledgeWithAsyncSubmit(ANSWER);

    render(<ChatPage />);
    await submitQuestion("¿qué es un acorde?");

    await waitFor(() =>
      expect(routerSpies.replace).toHaveBeenCalledWith(
        `/chat/${ANSWER.conversation_id}`
      )
    );
    expect(routerSpies.replace).toHaveBeenCalledTimes(1);
  });

  it("test_turns_are_prefetched_before_the_canonicalizing_navigation", async () => {
    // THE ANTI-FLASH GUARANTEE, and the reason D4 refused to canonicalize at all.
    // `/chat?new=1` and `/chat/{id}` are two different page FILES, so `router.replace`
    // UNMOUNTS the panel. The remounted panel calls `useConversationTurns`; on a cold
    // cache `isLoading` is true, which drives `isHistoryLoading` and would replace the
    // answer the user is reading with a spinner. Warming the cache FIRST is what makes
    // the remount invisible — so the navigation MUST NOT happen until the prefetch
    // settles.
    searchParams = new URLSearchParams("new=1");
    const prefetch = deferred();
    queryClientSpies.prefetchQuery.mockReturnValue(prefetch.promise);
    mockQueryKnowledgeWithAsyncSubmit(ANSWER);

    render(<ChatPage />);
    await submitQuestion("¿qué es un acorde?");

    await waitFor(() =>
      expect(queryClientSpies.prefetchQuery).toHaveBeenCalledTimes(1)
    );
    // The SAME cache entry `useConversationTurns` reads (queryKey mirrored via
    // `conversationTurnsQueryOptions`, proven by cache identity in
    // useConversationTurns.test.ts).
    //
    // A3: the key lost its project segment along with the URL. A conversation is
    // identified by its own id, so keying by a second axis produced N cache
    // entries for one resource — and the prefetch would warm a NEIGHBOURING
    // entry the moment the panel and this page disagreed about which project was
    // current, which is precisely the loading flash this test exists to prevent.
    expect(queryClientSpies.prefetchQuery).toHaveBeenCalledWith(
      expect.objectContaining({
        queryKey: ["conversation", ANSWER.conversation_id],
      })
    );
    // Still in flight -> no navigation yet. This is the assertion a "navigate first,
    // prefetch after" regression breaks.
    expect(routerSpies.replace).not.toHaveBeenCalled();

    prefetch.resolve();

    await waitFor(() =>
      expect(routerSpies.replace).toHaveBeenCalledWith(
        `/chat/${ANSWER.conversation_id}`
      )
    );
  });

  it("test_canonicalizing_navigation_still_happens_when_the_prefetch_rejects", async () => {
    // Degrade to the ordinary fetch (a brief loading state) rather than stranding the
    // user on a stale URL whose primary control is dead. Defence in depth: TanStack's
    // `prefetchQuery` is `fetchQuery().then(noop).catch(noop)` and does not reject
    // today, so this pins "the navigation is not conditional on the fetch succeeding"
    // against a future swap to `fetchQuery`.
    searchParams = new URLSearchParams("new=1");
    queryClientSpies.prefetchQuery.mockRejectedValue(new Error("network down"));
    mockQueryKnowledgeWithAsyncSubmit(ANSWER);

    render(<ChatPage />);
    await submitQuestion("¿qué es un acorde?");

    await waitFor(() =>
      expect(routerSpies.replace).toHaveBeenCalledWith(
        `/chat/${ANSWER.conversation_id}`
      )
    );
  });

  // chat-query §un-corte-del-stream-avisa-y-recarga-sin-navegar (RELIABILITY-002): a
  // FIRST question whose stream is cut AFTER `meta` canonicalizes to the conversation
  // `meta` announced — the stream is over, so the navigation unmounts nothing live, and
  // without it the next question would open a second conversation. Before `meta` there
  // is no conversation to adopt: no navigation.
  it("test_a_stream_cut_after_meta_canonicalizes_the_new_query_url", async () => {
    searchParams = new URLSearchParams("new=1");
    mockQueryKnowledgeWithInterruptedSubmit("conv-cut-1");

    render(<ChatPage />);
    await submitQuestion("¿qué es un acorde?");

    await waitFor(() => expect(routerSpies.replace).toHaveBeenCalledWith("/chat/conv-cut-1"));
    expect(routerSpies.replace).toHaveBeenCalledTimes(1);
    expect(queryClientSpies.prefetchQuery).toHaveBeenCalledWith(
      expect.objectContaining({ queryKey: ["conversation", "conv-cut-1"] })
    );
  });

  it("test_a_stream_cut_before_meta_does_not_navigate", async () => {
    searchParams = new URLSearchParams("new=1");
    const interrupted = mockQueryKnowledgeWithInterruptedSubmit(null);

    render(<ChatPage />);
    await submitQuestion("¿qué es un acorde?");

    // Non-vacuity: the cut WAS delivered to the panel, it just named no conversation.
    await waitFor(() => expect(interrupted.deliveries()).toBe(1));
    expect(routerSpies.replace).not.toHaveBeenCalled();
    expect(queryClientSpies.prefetchQuery).not.toHaveBeenCalled();
  });

  it("test_bare_chat_does_not_canonicalize_after_first_answer", async () => {
    // SCOPE BOUNDARY. Only the `?new=1` tab is canonicalized. Bare `/chat` is the
    // resume-latest intent (`bare-chat-resumes-latest-conversation`, untouched), and
    // its "Nueva consulta" already works: `/chat` -> `/chat?new=1` is a same-page-file
    // searchParams change, the prop goes `undefined` -> `null`, and the panel's
    // existing render-phase guard fires. NOTE the panel-side guard alone would NOT be
    // enough here: on a project with no conversations, bare `/chat` also adopts its
    // first id from the mutation response, so this page-side `isDetachedNewChat` check
    // is what actually keeps the resume-latest URL stable.
    searchParams = new URLSearchParams();
    mockQueryKnowledgeWithAsyncSubmit(ANSWER);

    render(<ChatPage />);
    await submitQuestion("¿qué es un acorde?");

    await waitFor(() =>
      expect(screen.getByText(ANSWER.answer as string)).toBeInTheDocument()
    );
    expect(routerSpies.replace).not.toHaveBeenCalled();
    expect(routerSpies.push).not.toHaveBeenCalled();
    expect(queryClientSpies.prefetchQuery).not.toHaveBeenCalled();
  });

  it("test_new_param_tab_renders_a_blank_composer_before_any_answer", async () => {
    // What survives of the retired test's intent: `?new=1` is the DETACHED state until
    // the first answer creates something to canonicalize to. Nothing is prefetched and
    // nothing is navigated on a mount that never answered.
    searchParams = new URLSearchParams("new=1");

    render(<ChatPage />);

    expect(useConversationTurns).not.toHaveBeenCalledWith(
      expect.anything(),
      "c-latest"
    );
    expect(screen.getByRole("textbox", { name: /pregunta/i })).toHaveValue("");
    expect(routerSpies.replace).not.toHaveBeenCalled();
    expect(queryClientSpies.prefetchQuery).not.toHaveBeenCalled();
  });

  // -------------------------------------------------------------------------
  // Abandonment contract (correction transaction over chat-url-canonicalization)
  //
  // The canonicalizing handler acts on state read when the `/query` mutation
  // RESOLVES, and nothing about resolution proves the context that issued the query
  // is still on screen. `/query` runs an LLM pipeline, so the window is seconds wide.
  //
  // Why the mutation's own resolution is no protection: TanStack's HOOK-level
  // `onSuccess` (the one `useQueryKnowledge` forwards) is awaited inside
  // `Mutation.execute` with no observer or listener check at all
  // (`mutation.js:123`) — unlike the per-call flavour passed to `mutate(vars, {...})`,
  // which IS gated on `hasListeners()` (`mutationObserver.js:77`). So it fires after
  // unmount, with the latest render's closure. Before canonicalization existed, that
  // abandoned resolution was a harmless no-op `setState`; turning it into a
  // `router.replace` made it a navigation that yanks the user back from wherever they
  // went.
  //
  // Nothing the user needs is lost by bailing: the new conversation still reaches the
  // sidebar through `useQueryKnowledge`'s own `["conversations"]` prefix
  // invalidation, which does not depend on this navigation.
  // -------------------------------------------------------------------------

  it("test_no_canonicalizing_navigation_after_the_page_unmounts_before_the_answer", async () => {
    // THE CRITICAL. Submit on `?new=1`, then leave (another module, another
    // conversation, back) before `/query` returns. The mutation resolves into a page
    // that is gone; it MUST NOT navigate.
    searchParams = new URLSearchParams("new=1");
    const submit = mockQueryKnowledgeWithDeferredSubmit(ANSWER);

    const { unmount } = render(<ChatPage />);
    await submitQuestion("¿qué es un acorde?");

    unmount();

    await act(async () => {
      submit.resolve();
    });

    // Neither half of the sequence runs: no cross-page-file navigation, and no
    // request for a conversation nobody is looking at.
    expect(routerSpies.replace).not.toHaveBeenCalled();
    expect(routerSpies.push).not.toHaveBeenCalled();
    expect(queryClientSpies.prefetchQuery).not.toHaveBeenCalled();
  });

  it("test_no_canonicalizing_navigation_when_the_page_unmounts_during_the_prefetch", async () => {
    // The `await` on the prefetch is a SUSPENSION POINT: the user can leave DURING it,
    // so one check before the prefetch is not enough. The prefetch promise is held by
    // the test, which makes "unmounted while the prefetch is in flight" a state this
    // test fully controls rather than a race it hopes to win.
    searchParams = new URLSearchParams("new=1");
    const prefetch = deferred();
    queryClientSpies.prefetchQuery.mockReturnValue(prefetch.promise);
    const submit = mockQueryKnowledgeWithDeferredSubmit(ANSWER);

    const { unmount } = render(<ChatPage />);
    await submitQuestion("¿qué es un acorde?");

    await act(async () => {
      submit.resolve();
    });

    // Still mounted when the answer landed, so the prefetch DID start...
    await waitFor(() =>
      expect(queryClientSpies.prefetchQuery).toHaveBeenCalledTimes(1)
    );
    expect(routerSpies.replace).not.toHaveBeenCalled();

    // ...and the user leaves while it is in flight.
    unmount();

    await act(async () => {
      prefetch.resolve();
      await prefetch.promise;
    });

    expect(routerSpies.replace).not.toHaveBeenCalled();
    expect(routerSpies.push).not.toHaveBeenCalled();
  });

  it("test_no_canonicalizing_navigation_when_the_project_changed_mid_query", async () => {
    // Cross-context navigation, WITH A PROJECT SELECTED on both sides of the switch.
    // `ChatPanel` is re-rendered, not remounted, when only `collectionId` changes, so a
    // `/query` issued under `proj-test` resolves after the switch, and dragging the
    // URL to a conversation the user issued under another context is the same class
    // of yank the unmount guard prevents.
    //
    // CORRECTION A5 — the justification this comment used to carry was FALSE and is
    // retired: it said that without the comparison the page would prefetch
    // `["conversation", <new project>, <old project's conversation>]`. That key does
    // not exist. A3 made the key `["conversation", conversationId]` with no project
    // segment (asserted verbatim in
    // `test_turns_are_prefetched_before_the_canonicalizing_navigation`), so the
    // "cross-project lookup" the paragraph described is UNCONSTRUCTIBLE. A false
    // reason is worse than none here, because it argues for putting the project back
    // into the cache key. The MUST is kept; only the reason changed.
    searchParams = new URLSearchParams("new=1");
    const submit = mockQueryKnowledgeWithDeferredSubmit(ANSWER);

    const { rerender } = render(<ChatPage />);
    await submitQuestion("¿qué es un acorde?");

    // What a collection switch did (the dropdown was removed by
    // hide-chat-collection-selector), minus the click: the store hook now returns a
    // different id and the page re-renders.
    activeCollectionId = "proj-switched";
    rerender(<ChatPage />);

    await act(async () => {
      submit.resolve();
    });

    expect(queryClientSpies.prefetchQuery).not.toHaveBeenCalled();
    expect(routerSpies.replace).not.toHaveBeenCalled();
    expect(routerSpies.push).not.toHaveBeenCalled();
  });

  // -------------------------------------------------------------------------
  // A5 — las-rutas-de-chat-no-se-gatean-con-una-coleccion-seleccionada
  //
  // The empty-set titleholder: a Member whose Level enables no folder gets `[]` from
  // `GET /collections` FOR EVER, so `activeCollectionId` is `null` for ever. Both chat
  // routes used to render "Seleccioná un proyecto para comenzar." instead of the
  // panel — an instruction that names a control with no options, on a screen whose
  // sidebar already lists the very conversation the page refuses to open.
  //
  // These are PAGE tests on purpose. `ChatPanel.test.tsx`'s own
  // `test_chat_panel_loads_the_transcript_with_no_active_project` mounts the panel by
  // hand, and a test that mounts the panel itself cannot see a page that never mounts
  // it: that scenario stayed green with the whole defect standing.
  // -------------------------------------------------------------------------

  it("test_chat_page_renders_the_composer_with_an_empty_project_catalogue", async () => {
    projects = [];
    activeCollectionId = null;

    render(<ChatPage />);

    // In the DOM...
    const question = screen.getByRole("textbox", { name: /pregunta/i });
    expect(question).toBeInTheDocument();
    // ...and ENABLED, which is the half that a mounted-but-inert composer would fail.
    // Submit is gated on a non-empty question by
    // `composer-submit-disabled-while-question-is-empty`, so "enabled" is only
    // observable after typing — asserting the button while the field is empty would
    // assert the wrong requirement.
    expect(question).toBeEnabled();
    await userEvent.setup().type(question, "¿qué es un acorde?");
    expect(screen.getByRole("button", { name: /enviar/i })).toBeEnabled();
  });

  it("test_neither_chat_route_asks_the_user_to_select_a_project", () => {
    // NEGATIVE CONTROL of the scope. Without it, mounting the panel AND leaving the
    // banner somewhere else on the page passes every positive scenario while the user
    // still reads an instruction they cannot carry out.
    //
    // THE REGEX COVERS BOTH FORMS BECAUSE THIS CYCLE RENAMED THE COPY
    // (chat-query §los-controles-negativos-de-copy-cubren-tambien-el-texto-renombrado).
    // A negative control written against a LITERAL goes blind the moment that
    // literal is renamed: matching only "Seleccioná un proyecto" would have stayed
    // green while a chat route rendered "Seleccioná una colección", i.e. it would
    // protect a dead string. Widening it was proven falsifiable by INJECTION --
    // a banner with the NEW copy added to chat/page.tsx turns this red -- because
    // widening a regex against a page that renders neither form is otherwise
    // indistinguishable from doing nothing.
    projects = [];
    activeCollectionId = null;
    const PROMPT = /Seleccioná (un proyecto|una colección)/i;

    const bare = render(<ChatPage />);
    expect(screen.queryByText(PROMPT)).not.toBeInTheDocument();
    bare.unmount();

    render(<ChatConversationPage params={{ conversationId: "conv-adopted-1" }} />);
    expect(screen.queryByText(PROMPT)).not.toBeInTheDocument();
  });

  // hide-chat-collection-selector: `test_chat_pages_populate_the_selector_from_the_projects_endpoint`
  // was DELETED with the selector it asserted (its options no longer exist anywhere in chat).
  // Its inverse is `test_chat_renders_no_collection_selector`.

  it("test_new_param_url_is_canonicalized_with_no_project_selected", async () => {
    // THE SECOND ORDER, and the half that keeps the fix from being half a fix.
    //
    // Retiring the mount gate alone leaves the empty-set titleholder with a `?new=1`
    // tab that ANSWERS and NEVER canonicalizes: `handleConversationAdopted` used to
    // start with `if (!isDetachedNewChat || !activeProjectId) return`, so it bailed on
    // exactly the user the gate removal was for — stranding them on the stale URL
    // whose primary control is dead, which is the very defect
    // `new-chat-url-is-canonicalized-after-first-answer` exists to close.
    //
    // NONE of the three abandonment tests above can see this: all three run WITH a
    // project selected, so a guard written as "there is a project AND it matches"
    // passes all three and fails only here. Having no project selected is not an
    // abandoned issuing context — there is nothing to have changed.
    searchParams = new URLSearchParams("new=1");
    projects = [];
    activeCollectionId = null;
    mockQueryKnowledgeWithAsyncSubmit(ANSWER);

    render(<ChatPage />);
    await submitQuestion("¿qué es un acorde?");

    await waitFor(() =>
      expect(queryClientSpies.prefetchQuery).toHaveBeenCalledWith(
        expect.objectContaining({
          queryKey: ["conversation", ANSWER.conversation_id],
        })
      )
    );
    await waitFor(() =>
      expect(routerSpies.replace).toHaveBeenCalledWith(
        `/chat/${ANSWER.conversation_id}`
      )
    );
  });

  it("test_canonicalization_is_not_blocked_when_the_project_selection_clears_mid_query", async () => {
    // The MIRROR of `test_no_canonicalizing_navigation_when_the_project_changed_mid_
    // query`, and the only shape that distinguishes the guard the spec asks for from a
    // bare equality. "Having NO project selected is not an abandoned context — there
    // is nothing that could have changed", so the issuing-context check MUST NOT
    // apply at all when the current selection is `null`.
    //
    // Bare `issuingProjectId !== activeCollectionId` passes both empty-catalogue tests by
    // accident (`null !== null` is false), so without this case that guard is
    // untested. It matters ahead of PR6a, which replaces this selector with "Área de
    // consulta": the moment the selection can be CLEARED, equality alone starts
    // bailing again and silently re-strands `?new=1` tabs.
    searchParams = new URLSearchParams("new=1");
    const submit = mockQueryKnowledgeWithDeferredSubmit(ANSWER);

    const { rerender } = render(<ChatPage />);
    await submitQuestion("¿qué es un acorde?");

    // The selection clears while `/query` is in flight.
    activeCollectionId = null;
    projects = [];
    rerender(<ChatPage />);

    await act(async () => {
      submit.resolve();
    });

    await waitFor(() =>
      expect(routerSpies.replace).toHaveBeenCalledWith(
        `/chat/${ANSWER.conversation_id}`
      )
    );
  });

  // -------------------------------------------------------------------------
  // nueva-consulta-en-proyecto-personal (chat-query)
  // §attach-project-id-se-captura-al-emitir-la-consulta-no-al-resolverla
  //
  // `?new=1&attach_project_id={id}` is the URL the personal-project detail
  // screen's "Nueva consulta para este proyecto" bar navigates to. The intent MUST
  // be captured into the `/query` mutation's issued VARIABLES, never re-read from
  // `searchParams` inside `handleConversationAdopted` at resolve time — the same
  // mechanism `variables.collection_id` already uses above.
  // -------------------------------------------------------------------------

  it("test_query_variables_capture_attach_project_id_at_issue_time_not_at_resolve_time", async () => {
    // THE mid-flight swap. Project A's bar is activated, a question is asked, and
    // — before /query resolves — project B's bar is activated. Both land on
    // `/chat?new=1&...`, so this is a same-page-file re-render, not a remount
    // (mirrors `test_no_canonicalizing_navigation_when_the_project_changed_mid_
    // query` above). If the page re-read `attach_project_id` from `searchParams`
    // at resolve time, the conversation issued under A would attach to B.
    searchParams = new URLSearchParams("new=1&attach_project_id=proj-A");
    const submit = mockQueryKnowledgeWithDeferredSubmit(ANSWER);

    const { rerender } = render(<ChatPage />);
    await submitQuestion("¿qué es un acorde?");

    searchParams = new URLSearchParams("new=1&attach_project_id=proj-B");
    rerender(<ChatPage />);

    await act(async () => {
      submit.resolve();
    });

    await waitFor(() =>
      expect(assignConversationToProjectMutate).toHaveBeenCalled()
    );
    // RELI correction: the call now also carries a per-call `onError` (second
    // argument), so the variables are asserted off the recorded call's first
    // argument instead of `toHaveBeenCalledWith`, which requires an exact match
    // of ALL arguments.
    expect(assignConversationToProjectMutate.mock.calls[0][0]).toEqual({
      projectId: "proj-A",
      conversationId: ANSWER.conversation_id,
    });
    expect(assignConversationToProjectMutate).toHaveBeenCalledTimes(1);
  });

  it("test_no_attach_project_id_in_url_emits_no_grouping_put", async () => {
    // Bare `?new=1`, no `attach_project_id` — the ordinary "Nueva consulta" path
    // (sidebar/home), untouched by this change. No grouping PUT may fire.
    searchParams = new URLSearchParams("new=1");
    mockQueryKnowledgeWithAsyncSubmit(ANSWER);

    render(<ChatPage />);
    await submitQuestion("¿qué es un acorde?");

    await waitFor(() =>
      expect(routerSpies.replace).toHaveBeenCalledWith(
        `/chat/${ANSWER.conversation_id}`
      )
    );
    expect(assignConversationToProjectMutate).not.toHaveBeenCalled();
  });

  it("test_grouping_is_skipped_silently_when_page_unmounts_before_resolve", async () => {
    // Same abandonment shape as `test_no_canonicalizing_navigation_after_the_
    // page_unmounts_before_the_answer` above: the hook-level `onSuccess` still
    // fires after unmount (no listener check), so the mounted guard is what
    // must stop the PUT — and it must do so WITHOUT throwing or surfacing any
    // visible error.
    searchParams = new URLSearchParams("new=1&attach_project_id=proj-A");
    const submit = mockQueryKnowledgeWithDeferredSubmit(ANSWER);

    const { unmount } = render(<ChatPage />);
    await submitQuestion("¿qué es un acorde?");

    unmount();

    await act(async () => {
      submit.resolve();
    });

    expect(assignConversationToProjectMutate).not.toHaveBeenCalled();
    expect(routerSpies.replace).not.toHaveBeenCalled();
    expect(routerSpies.push).not.toHaveBeenCalled();
  });

  // RELI correction (reliability lens, CRITICAL): a failed grouping PUT left the
  // conversation ungrouped with ZERO visible indication -- no toast, no inline
  // error, no retry. `assignConversationToProjectMutate` is a `vi.fn()` here (the
  // whole hook is mocked, per the `vi.mock` at the top of this file), so this test
  // does not exercise a real rejected PUT -- it exercises the CONTRACT: the page
  // must pass a per-call `onError` to `mutate()`, and that callback must show a
  // toast. Simulating a real network rejection through TanStack is
  // `ConversationProjectPickerFlow.test.tsx`'s job (it mounts a real QueryClient);
  // here the mutation hook itself is a mock, so the ONLY way this test can fail is
  // if the page stops wiring `onError` or stops calling the toast from it -- it
  // cannot pass by coincidence the way a `vi.fn()`-based test can when it never
  // invokes the callback it captured.
  it("test_assign_conversation_to_project_error_shows_toast", async () => {
    toastStore.setState({ message: null, shownAt: 0 });
    searchParams = new URLSearchParams("new=1&attach_project_id=proj-A");
    mockQueryKnowledgeWithAsyncSubmit(ANSWER);

    render(<ChatPage />);
    await submitQuestion("¿qué es un acorde?");

    await waitFor(() =>
      expect(assignConversationToProjectMutate).toHaveBeenCalled()
    );

    // The second argument `mutate()` was called with -- this page's per-call
    // options object. Invoked here to simulate the PUT rejecting (project deleted
    // in another tab, network error, 500).
    const options = assignConversationToProjectMutate.mock.calls[0][1] as
      | { onError?: (err: unknown) => void }
      | undefined;
    act(() => {
      options?.onError?.(new Error("boom"));
    });

    expect(toastStore.getState().message).toMatch(
      /no se pudo agregar la conversación al proyecto/i
    );
  });
});

// ---------------------------------------------------------------------------
// consulta-multi-area-coleccion B4b — the "Área de consulta" selector on both chat
// routes, multi-select and two-level (`AreaFolderScopeSelector`).
//
// chat-query §selector-area-de-consulta-en-una-consulta-nueva,
// §selector-area-de-consulta-en-una-conversacion-existente,
// §la-seleccion-de-una-consulta-nueva-se-reinicia-por-intencion-de-navegacion and
// §la-respuesta-del-primer-turno-no-escribe-la-seleccion-de-otra-pantalla. The router
// is a spy: a selection change MUST NOT reach it at all (P9 — the URL keeps only the
// entry area), so every test below asserts it stayed silent.
//
// "+ Nueva consulta" and the home cards are `<Link>`s, and a `<Link>` to the URL the
// tab is already on produces NO route change for this page to react to. Their
// `onClick` is the intent: it calls `chatQueryDraftStore.startNewQuery` (pinned by
// `AppSidebar.test.tsx` and `HomeClient.test.tsx`). Here that click is reproduced by
// calling the store directly, on a page whose URL never changes.
// ---------------------------------------------------------------------------

const TWO_AREAS = [
  { area_id: "a-1", area_name: "Tecnología", sensitivities: ["publico_interno"], is_own_area: true },
  {
    area_id: "a-2",
    area_name: "Marketing",
    sensitivities: ["publico_interno", "confidencial"],
    is_own_area: false,
  },
];

const WHOLE_TECH: ConversationDetailScopeEntry = {
  area_id: "a-1",
  area_name: "Tecnología",
  sensitivities: null,
  available: true,
};
const WHOLE_MARKETING: ConversationDetailScopeEntry = {
  area_id: "a-2",
  area_name: "Marketing",
  sensitivities: null,
  available: true,
};
const MARKETING_CONFIDENCIAL: ConversationDetailScopeEntry = {
  area_id: "a-2",
  area_name: "Marketing",
  sensitivities: ["confidencial"],
  available: true,
};

/** The P4 copy shown when no entry of a persisted selection is available any more. */
const NO_AVAILABLE_SCOPE = es.chat.access.noAvailableScope;
const HIDDEN_NOTICE = es.chat.access.hiddenTurn;

function conversation(
  entries: ConversationDetailScopeEntry[] | "general",
  accessState: AccessState = "ok",
  id = "c-1"
): ConversationDetail {
  const blocked = accessState === "blocked";
  return {
    id,
    title: "conversación persistida",
    updated_at: "2026-09-30T00:00:00Z",
    access_state: accessState,
    scope: entries === "general" ? { kind: "general", entries: [] } : { kind: "selection", entries },
    turns: [
      blocked
        ? {
            id: `${id}-turn-1`,
            hidden: true,
            feedback: null,
            turn_index: 0,
            question: null,
            answer: null,
            confidence: null,
            retrieval_agreement: null,
            sources: null,
            usage: null,
            created_at: "2026-09-30T00:00:00Z",
          }
        : {
            id: `${id}-turn-1`,
            hidden: false,
            feedback: null,
            turn_index: 0,
            question: "pregunta persistida",
            answer: "respuesta persistida",
            confidence: 0.9,
            retrieval_agreement: 0.9,
            sources: [],
            usage: null,
            created_at: "2026-09-30T00:00:00Z",
          },
    ],
  };
}

function mockPersistedConversation(
  entries: ConversationDetailScopeEntry[] | "general",
  accessState: AccessState = "ok"
) {
  vi.mocked(useConversationTurns).mockReturnValue({
    data: conversation(entries, accessState),
    isLoading: false,
    isError: false,
    refetch: vi.fn(),
  } as unknown as ReturnType<typeof useConversationTurns>);
}

/**
 * Bare `/chat` resuming the latest conversation. The LISTING row names it and carries
 * its scope WITHOUT `available` (the real `Conversation` shape — availability is not
 * computed for a list); the DETAIL for that same id, the only source of `available`,
 * is loaded. Anything read off the row for availability reads `undefined`.
 */
function mockResumedLatestConversation(
  entries: ConversationDetailScopeEntry[] | "general",
  accessState: AccessState
) {
  const detail = conversation(entries, accessState);
  const row: Conversation = {
    id: detail.id,
    title: detail.title,
    updated_at: detail.updated_at,
    message_count: detail.turns.length,
    project_id: null,
    scope_kind: detail.scope.kind,
    scope_entries: detail.scope.entries.map(({ area_id, area_name, sensitivities }) => ({
      area_id,
      area_name,
      sensitivities,
    })),
    access_state: accessState,
  };
  vi.mocked(useLatestConversation).mockReturnValue({
    data: row,
    isLoading: false,
    isError: false,
  } as unknown as ReturnType<typeof useLatestConversation>);
  vi.mocked(useConversationTurns).mockImplementation(
    (id) =>
      ({
        data: id === detail.id ? detail : undefined,
        isLoading: false,
        isError: false,
        refetch: vi.fn(),
      }) as unknown as ReturnType<typeof useConversationTurns>
  );
}

function scopeTrigger() {
  return screen.getByRole("button", { name: /Área de consulta/ });
}

/** Opens the selector if it is closed, then clicks the option with that exact name. */
async function toggleOption(name: string) {
  const user = userEvent.setup();
  if (!screen.queryByRole("listbox")) await user.click(scopeTrigger());
  await user.click(within(screen.getByRole("listbox")).getByRole("option", { name }));
}

const WHOLE_A1 = { kind: "selection", entries: [{ areaId: "a-1", sensitivities: "all" }] };

describe("chat routes — Área de consulta selector (consulta-multi-area-coleccion)", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    searchParams = new URLSearchParams();
    activeCollectionId = "proj-test";
    projects = [{ id: "proj-test", name: "Test Project" }];
    areaAccess = TWO_AREAS;
    queryClientSpies.prefetchQuery.mockResolvedValue(undefined);
    mockQueryKnowledge();
    mockAuth();
    mockConversationHistoryHooks();
    vi.mocked(useAssignConversationToProject).mockReturnValue({
      mutate: vi.fn(),
      isPending: false,
    } as unknown as ReturnType<typeof useAssignConversationToProject>);
  });

  // --- 4.7: a NEW query -----------------------------------------------------

  // Scenario: la tarjeta de área llega preseleccionada
  it("test_area_selector_reflects_the_scope_from_the_home_card_url", () => {
    searchParams = new URLSearchParams("new=1&scope=area&area_id=a-1");
    render(<ChatPage />);
    expect(scopeTrigger()).toHaveTextContent("Tecnología");
    expect(scopeTrigger()).not.toHaveTextContent("Todas");
  });

  // Scenario: sumar áreas antes de preguntar no toca la URL y la primera pregunta las usa
  it("test_adding_areas_on_a_new_chat_keeps_the_url_and_scopes_the_first_query", async () => {
    searchParams = new URLSearchParams("new=1&scope=area&area_id=a-1&attach_project_id=p-9");
    const mutate = vi.fn();
    mockQueryKnowledge({ mutate });
    render(<ChatPage />);

    await toggleOption("Marketing · Confidencial");
    expect(routerSpies.replace).not.toHaveBeenCalled();
    expect(routerSpies.push).not.toHaveBeenCalled();

    await submitQuestion("¿qué cubre marketing?");
    expect(mutate).toHaveBeenCalledExactlyOnceWith(
      expect.objectContaining({
        conversation_id: null,
        selection: {
          kind: "selection",
          entries: [
            { areaId: "a-1", sensitivities: "all" },
            { areaId: "a-2", sensitivities: ["confidencial"] },
          ],
        },
        attach_project_id: "p-9",
      })
    );
  });

  // Scenario: la consulta de la barra no lleva el proyecto en su alcance (personal-projects)
  //
  // Two halves, because the project id has two places it could leak from. The page's
  // `mutate` variables carry `attach_project_id` ON PURPOSE (the grouping PUT reads it
  // back), so asserting on them alone could not tell "kept client-side" from "sent".
  // The second half therefore runs the REAL `useQueryKnowledge` on exactly the
  // variables the bar flow emitted, and reads the bytes `fetch` received for
  // `POST /query`. A body that gained a project id — under any key — fails here.
  it("test_project_bar_query_carries_no_project_in_its_scope", async () => {
    // The URL the project detail's new-query bar navigates to.
    searchParams = new URLSearchParams("new=1&attach_project_id=p-9");
    const mutate = vi.fn();
    mockQueryKnowledge({ mutate });
    render(<ChatPage />);

    await toggleOption("Tecnología");
    await submitQuestion("¿qué cubre tecnología?");
    expect(mutate).toHaveBeenCalledTimes(1);
    const [variables] = mutate.mock.calls[0] as [QueryInput];
    // The scope is the draft's selection only: nothing project-shaped inside it.
    expect(variables.selection).toEqual({
      kind: "selection",
      entries: [{ areaId: "a-1", sensitivities: "all" }],
    });
    // Non-vacuity of the second half: the id IS present client-side, so its absence
    // from the body below is a real filtering, not a value that was never there.
    expect(variables.attach_project_id).toBe("p-9");

    const actualHook = await vi.importActual<typeof import("@/lib/api/useQueryKnowledge")>(
      "@/lib/api/useQueryKnowledge"
    );
    const actualQuery = await vi.importActual<typeof import("@tanstack/react-query")>(
      "@tanstack/react-query"
    );
    const client = new actualQuery.QueryClient({
      defaultOptions: { mutations: { retry: false } },
    });
    const fetchSpy = vi.spyOn(globalThis, "fetch").mockResolvedValue(
      new Response(JSON.stringify({ conversation_id: "conv-bar" }), {
        status: 200,
        headers: { "Content-Type": "application/json" },
      })
    );
    try {
      const { result } = renderHook(() => actualHook.useQueryKnowledge(), {
        wrapper: ({ children }: { children: React.ReactNode }) => (
          <actualQuery.QueryClientProvider client={client}>{children}</actualQuery.QueryClientProvider>
        ),
      });
      act(() => {
        result.current.mutate(variables);
      });
      await waitFor(() => expect(fetchSpy).toHaveBeenCalledTimes(1));

      const [url, init] = fetchSpy.mock.calls[0] as [string, RequestInit];
      // The query request on either endpoint (streaming-e-hilo-de-conversacion: the
      // stream by default, the JSON one when streaming is off); the body is the same.
      expect(url).toMatch(/\/query(\/stream)?$/);
      const raw = String(init.body);
      expect(JSON.parse(raw)).toEqual({
        scope_kind: "selection",
        entries: [{ area_id: "a-1", sensitivities: null }],
        question: "¿qué cubre tecnología?",
        top_k: 10,
        conversation_id: null,
      });
      // Belt and braces against a renamed key: neither id appears anywhere in the bytes.
      expect(raw).not.toContain("p-9");
      expect(raw).not.toContain("proj-test");
      expect(raw).not.toMatch(/project|collection/);
    } finally {
      fetchSpy.mockRestore();
    }
  });

  // Scenario: la URL de una tarjeta no cambia al sumar áreas (frontend-home)
  it("test_home_card_url_stays_on_the_entry_area_after_adding_areas", async () => {
    searchParams = new URLSearchParams("new=1&scope=area&area_id=a-1");
    render(<ChatPage />);

    await toggleOption("Marketing");
    expect(scopeTrigger()).toHaveTextContent("Tecnología + 1");
    expect(routerSpies.replace).not.toHaveBeenCalled();
    expect(routerSpies.push).not.toHaveBeenCalled();
  });

  // Scenario: con una consulta en vuelo, el selector no cambia
  it("test_area_selector_is_disabled_while_a_query_is_in_flight", async () => {
    searchParams = new URLSearchParams("new=1&scope=general");
    mockQueryKnowledge({ isPending: true });
    render(<ChatPage />);

    expect(scopeTrigger()).toBeDisabled();
    await userEvent.setup().click(scopeTrigger());
    expect(screen.queryByRole("listbox")).not.toBeInTheDocument();
    expect(scopeTrigger()).toHaveTextContent("Todas");
    expect(routerSpies.replace).not.toHaveBeenCalled();
    expect(routerSpies.push).not.toHaveBeenCalled();
  });

  // Scenario: un area_id fuera de area_access no se rotula como Todas
  it("test_area_selector_does_not_label_an_unknown_area_as_todas", () => {
    searchParams = new URLSearchParams("new=1&scope=area&area_id=a-9");
    render(<ChatPage />);
    expect(scopeTrigger()).not.toHaveTextContent("Todas");
    expect(scopeTrigger()).toHaveTextContent("Área no disponible");
  });

  // --- 4.8: an EXISTING conversation ----------------------------------------

  // Scenario: el selector muestra el alcance persistido
  it("test_area_selector_shows_the_persisted_scope_of_an_existing_conversation", async () => {
    mockPersistedConversation([WHOLE_TECH, MARKETING_CONFIDENCIAL]);
    render(<ChatConversationPage params={{ conversationId: "c-1" }} />);

    expect(scopeTrigger()).toHaveTextContent("Tecnología + 1");
    expect(screen.getByText("Tecnología + 1")).toHaveClass("text-input");
    await userEvent.setup().click(scopeTrigger());
    const listbox = within(screen.getByRole("listbox"));
    expect(listbox.getAllByRole("option")).toHaveLength(2);
    expect(listbox.getByRole("option", { name: "Tecnología" })).toBeInTheDocument();
    expect(listbox.getByRole("option", { name: "Marketing · Confidencial" })).toBeInTheDocument();
  });

  // Scenario: el selector de una conversación existente es de solo lectura
  it("test_area_selector_is_read_only_in_an_existing_conversation", async () => {
    mockPersistedConversation([WHOLE_TECH]);
    const mutate = vi.fn();
    mockQueryKnowledge({ mutate });
    render(<ChatConversationPage params={{ conversationId: "c-1" }} />);

    const user = userEvent.setup();
    await user.click(scopeTrigger());
    const listbox = within(screen.getByRole("listbox"));
    const options = listbox.getAllByRole("option");
    expect(options.length).toBeGreaterThan(0);
    for (const option of options) expect(option).toHaveAttribute("aria-disabled", "true");
    // Nothing to mark: the granted area that is NOT persisted is not even offered.
    expect(listbox.queryByRole("option", { name: "Marketing" })).not.toBeInTheDocument();

    await user.click(options[0]);
    expect(scopeTrigger()).toHaveTextContent("Tecnología");
    expect(routerSpies.push).not.toHaveBeenCalled();
    expect(routerSpies.replace).not.toHaveBeenCalled();
    expect(mutate).not.toHaveBeenCalled();
  });

  // Scenario: un seguimiento no envía alcance
  it("test_follow_up_in_existing_conversation_sends_no_scope", async () => {
    mockPersistedConversation("general");
    // The URL names an area: a follow-up MUST ignore it, and send no scope at all.
    searchParams = new URLSearchParams("scope=area&area_id=a-2");
    const mutate = vi.fn();
    mockQueryKnowledge({ mutate });
    render(<ChatConversationPage params={{ conversationId: "c-1" }} />);

    expect(scopeTrigger()).toHaveTextContent("Todas");
    await submitQuestion("una de seguimiento");
    const [body] = mutate.mock.calls[0] as [Record<string, unknown>];
    expect(body.conversation_id).toBe("c-1");
    expect(body.question).toBe("una de seguimiento");
    expect(body).not.toHaveProperty("selection");
    expect(body).not.toHaveProperty("scope_kind");
    expect(body).not.toHaveProperty("area_id");
    expect(body).not.toHaveProperty("issuing_draft_id");
  });

  // Scenario: una entrada no disponible se marca como tal
  it("test_read_only_selector_marks_unavailable_entries_from_the_detail", async () => {
    // A revoked area is no longer in `area_access`: its name comes from the detail.
    areaAccess = [TWO_AREAS[0]];
    mockAuth();
    mockPersistedConversation([WHOLE_TECH, { ...WHOLE_MARKETING, available: false }], "partial");
    render(<ChatConversationPage params={{ conversationId: "c-1" }} />);

    expect(scopeTrigger()).toHaveTextContent("Tecnología + 1");
    expect(scopeTrigger()).not.toHaveTextContent("Todas");
    await userEvent.setup().click(scopeTrigger());
    const listbox = within(screen.getByRole("listbox"));
    expect(listbox.getByRole("option", { name: "Tecnología" })).toBeInTheDocument();
    expect(listbox.getByRole("option", { name: "Marketing (no disponible)" })).toBeInTheDocument();
    expect(screen.getByLabelText("Pregunta")).toBeEnabled();
    expect(screen.queryByText(NO_AVAILABLE_SCOPE)).not.toBeInTheDocument();
  });

  // Scenario: sin ninguna entrada disponible el composer se deshabilita
  it("test_composer_is_disabled_when_no_scope_entry_is_available", () => {
    const mutate = vi.fn();
    mockQueryKnowledge({ mutate });
    mockPersistedConversation(
      [
        { ...WHOLE_TECH, available: false },
        { ...MARKETING_CONFIDENCIAL, available: false },
      ],
      "blocked"
    );
    const view = render(<ChatConversationPage params={{ conversationId: "c-1" }} />);
    expect(screen.getByLabelText("Pregunta")).toBeDisabled();
    expect(screen.getByText(NO_AVAILABLE_SCOPE)).toBeInTheDocument();
    view.unmount();

    // General re-authorizes on every question: enabled even when the reader is blocked.
    mockPersistedConversation("general", "blocked");
    render(<ChatConversationPage params={{ conversationId: "c-1" }} />);
    expect(screen.getByLabelText("Pregunta")).toBeEnabled();
    expect(screen.queryByText(NO_AVAILABLE_SCOPE)).not.toBeInTheDocument();
    expect(mutate).not.toHaveBeenCalled();
  });

  // The same two scenarios on bare `/chat` resuming the latest conversation (spec:
  // "`/chat/{id}`, o `/chat` reanudando la última" — availability is read from
  // `detail.scope`). The listing row that names the conversation has no `available`,
  // so reading it from the row would never mark an entry nor shut the composer.

  // Scenario: sin ninguna entrada disponible el composer se deshabilita (reanudando)
  it("test_resuming_the_latest_conversation_disables_the_composer_when_no_entry_is_available", async () => {
    const mutate = vi.fn();
    mockQueryKnowledge({ mutate });
    mockResumedLatestConversation(
      [
        { ...WHOLE_TECH, available: false },
        { ...MARKETING_CONFIDENCIAL, available: false },
      ],
      "blocked"
    );
    render(<ChatPage />);

    // Anchor: the latest conversation WAS adopted and its detail read.
    expect(vi.mocked(useConversationTurns)).toHaveBeenLastCalledWith("c-1");
    expect(screen.getByLabelText("Pregunta")).toBeDisabled();
    expect(screen.getByText(NO_AVAILABLE_SCOPE)).toBeInTheDocument();
    await userEvent.setup().click(scopeTrigger());
    const listbox = within(screen.getByRole("listbox"));
    expect(listbox.getByRole("option", { name: "Tecnología (no disponible)" })).toBeInTheDocument();
    expect(
      listbox.getByRole("option", { name: "Marketing · Confidencial (no disponible)" })
    ).toBeInTheDocument();
    expect(mutate).not.toHaveBeenCalled();
  });

  // Scenario: una entrada no disponible se marca como tal (reanudando)
  it("test_resuming_the_latest_conversation_marks_only_the_revoked_entry", async () => {
    areaAccess = [TWO_AREAS[0]];
    mockResumedLatestConversation(
      [WHOLE_TECH, { ...WHOLE_MARKETING, available: false }],
      "partial"
    );
    render(<ChatPage />);

    expect(vi.mocked(useConversationTurns)).toHaveBeenLastCalledWith("c-1");
    expect(scopeTrigger()).toHaveTextContent("Tecnología + 1");
    await userEvent.setup().click(scopeTrigger());
    const listbox = within(screen.getByRole("listbox"));
    expect(listbox.getByRole("option", { name: "Tecnología" })).toBeInTheDocument();
    expect(listbox.getByRole("option", { name: "Marketing (no disponible)" })).toBeInTheDocument();
    expect(screen.getByLabelText("Pregunta")).toBeEnabled();
    expect(screen.queryByText(NO_AVAILABLE_SCOPE)).not.toBeInTheDocument();
  });

  // General re-authorizes on every question: enabled even when the reader is blocked.
  it("test_resuming_the_latest_general_conversation_keeps_the_composer_enabled_when_blocked", () => {
    mockResumedLatestConversation("general", "blocked");
    render(<ChatPage />);

    expect(vi.mocked(useConversationTurns)).toHaveBeenLastCalledWith("c-1");
    // The blocked detail IS on screen, so the enabled composer is not a pre-load state.
    expect(screen.getByText(HIDDEN_NOTICE)).toBeInTheDocument();
    expect(screen.getByLabelText("Pregunta")).toBeEnabled();
    expect(screen.queryByText(NO_AVAILABLE_SCOPE)).not.toBeInTheDocument();
  });

  // --- 4.9: reset by navigation INTENT, and the late first-turn answer -------

  // Scenario: Nueva consulta sobre la misma URL reinicia la selección
  it("test_new_query_on_the_same_url_resets_the_selection_to_todas", async () => {
    searchParams = new URLSearchParams("new=1");
    const mutate = vi.fn();
    mockQueryKnowledge({ mutate });
    render(<ChatPage />);

    await toggleOption("Tecnología");
    await toggleOption("Marketing · Confidencial");
    expect(scopeTrigger()).toHaveTextContent("Tecnología + 1");
    await userEvent.setup().type(screen.getByLabelText("Pregunta"), "texto sin enviar");

    // "+ Nueva consulta" activated: its destination is THIS url, so only its onClick runs.
    act(() => chatQueryDraftStore.getState().startNewQuery(GENERAL_SCOPE));
    expect(scopeTrigger()).toHaveTextContent("Todas");
    // A new intent is a new panel (`key={draftId}`): the unsent text goes with the old one.
    expect(screen.getByLabelText("Pregunta")).toHaveValue("");

    await submitQuestion("¿qué es un acorde?");
    expect(mutate).toHaveBeenCalledExactlyOnceWith(
      expect.objectContaining({ selection: { kind: "general" } })
    );
  });

  // Scenario: una tarjeta de área sobre la misma URL reinicia a su área
  it("test_home_card_resets_the_selection_to_its_area_even_on_the_same_url", async () => {
    searchParams = new URLSearchParams("new=1&scope=area&area_id=a-1");
    const mutate = vi.fn();
    mockQueryKnowledge({ mutate });
    render(<ChatPage />);

    await toggleOption("Marketing");
    expect(scopeTrigger()).toHaveTextContent("Tecnología + 1");

    act(() => chatQueryDraftStore.getState().startNewQuery({ scopeKind: "area", areaId: "a-1" }));
    expect(scopeTrigger()).toHaveTextContent("Tecnología");
    expect(scopeTrigger()).not.toHaveTextContent("+ 1");

    await submitQuestion("¿qué es un acorde?");
    expect(mutate).toHaveBeenCalledExactlyOnceWith(expect.objectContaining({ selection: WHOLE_A1 }));
  });

  // Scenario: recargar pierde lo sumado y conserva el área de entrada
  it("test_reload_restores_only_the_entry_area_from_the_url", async () => {
    searchParams = new URLSearchParams("new=1&scope=area&area_id=a-1");
    const first = render(<ChatPage />);
    await toggleOption("Marketing");
    expect(scopeTrigger()).toHaveTextContent("Tecnología + 1");
    first.unmount();

    // A reload, a bookmark or back/forward mounts the page again on the same URL.
    render(<ChatPage />);
    expect(scopeTrigger()).toHaveTextContent("Tecnología");
    expect(scopeTrigger()).not.toHaveTextContent("+ 1");
  });

  // Scenario: la respuesta tardía no pisa la selección de la consulta nueva
  it("test_a_late_first_turn_answer_does_not_overwrite_the_new_screen_selection", async () => {
    searchParams = new URLSearchParams("new=1&scope=area&area_id=a-1");
    const query = mockQueryKnowledgeWithDeferredSubmit(ANSWER);
    render(<ChatPage />);
    await submitQuestion("¿qué es un acorde?");

    act(() => chatQueryDraftStore.getState().startNewQuery(GENERAL_SCOPE));
    await toggleOption("Marketing");
    await act(async () => {
      query.resolve();
    });

    expect(scopeTrigger()).toHaveTextContent("Marketing");
    expect(screen.queryByText(ANSWER.answer as string)).not.toBeInTheDocument();
    expect(routerSpies.replace).not.toHaveBeenCalled();
    expect(queryClientSpies.prefetchQuery).not.toHaveBeenCalled();
    // Still the editable selector of a new query, not the read-only one of an adopted id.
    const marketing = within(screen.getByRole("listbox")).getByRole("option", { name: "Marketing" });
    expect(marketing).not.toHaveAttribute("aria-disabled");
    expect(marketing).toHaveAttribute("aria-selected", "true");
  });

  // D14, the page side: the draft is re-checked AFTER the prefetch `await` too. A
  // "Nueva consulta" activated while the turns were being warmed must not be yanked
  // onto the conversation the previous intent created.
  it("test_a_draft_started_during_the_prefetch_cancels_the_canonicalization", async () => {
    searchParams = new URLSearchParams("new=1");
    const prefetch = deferred();
    queryClientSpies.prefetchQuery.mockReturnValue(prefetch.promise);
    mockQueryKnowledgeWithAsyncSubmit(ANSWER);
    render(<ChatPage />);
    await submitQuestion("¿qué es un acorde?");
    await waitFor(() => expect(queryClientSpies.prefetchQuery).toHaveBeenCalledTimes(1));

    act(() => chatQueryDraftStore.getState().startNewQuery(GENERAL_SCOPE));
    await act(async () => {
      prefetch.resolve();
      await prefetch.promise;
    });

    expect(routerSpies.replace).not.toHaveBeenCalled();
  });

  // Scenario: la respuesta tardía no navega desde otra conversación
  it("test_a_late_first_turn_answer_does_not_navigate_away_from_another_conversation", async () => {
    searchParams = new URLSearchParams("new=1");
    const query = mockQueryKnowledgeWithDeferredSubmit(ANSWER);
    // ONE object per conversation: a fresh detail on every render would re-seed the
    // transcript on every render (the panel's seeding effect keys on its identity).
    const c2 = conversation([WHOLE_MARKETING], "ok", "c-2");
    vi.mocked(useConversationTurns).mockImplementation(
      (id) =>
        ({
          data: id === "c-2" ? c2 : undefined,
          isLoading: false,
          isError: false,
          refetch: vi.fn(),
        }) as unknown as ReturnType<typeof useConversationTurns>
    );
    const first = render(<ChatPage />);
    await submitQuestion("¿qué es un acorde?");
    first.unmount();

    searchParams = new URLSearchParams();
    render(<ChatConversationPage params={{ conversationId: "c-2" }} />);
    await act(async () => {
      query.resolve();
    });

    expect(routerSpies.replace).not.toHaveBeenCalled();
    expect(vi.mocked(useConversationTurns)).toHaveBeenLastCalledWith("c-2");
    expect(scopeTrigger()).toHaveTextContent("Marketing");
    expect(screen.getByText("respuesta persistida")).toBeInTheDocument();
  });

  // Scenario: una lectura bloqueada tardía no reemplaza la pantalla vigente
  it("test_a_late_blocked_detail_does_not_replace_the_current_screen", () => {
    // Positive control first: a blocked c-1 on screen DOES show the notice, so the
    // negative half below cannot pass merely because no notice exists anywhere.
    mockPersistedConversation([{ ...WHOLE_TECH, available: false }], "blocked");
    const control = render(<ChatConversationPage params={{ conversationId: "c-1" }} />);
    expect(screen.getByText(HIDDEN_NOTICE)).toBeInTheDocument();
    control.unmount();

    // A holder, not a `let`: the mock reads it before the late read lands.
    const late: { c1?: ConversationDetail } = {};
    const c2 = conversation([WHOLE_MARKETING], "ok", "c-2");
    vi.mocked(useConversationTurns).mockImplementation(
      (id) =>
        ({
          data: id === "c-1" ? late.c1 : c2,
          isLoading: id === "c-1" && late.c1 === undefined,
          isError: false,
          refetch: vi.fn(),
        }) as unknown as ReturnType<typeof useConversationTurns>
    );
    const view = render(<ChatConversationPage params={{ conversationId: "c-1" }} />);
    view.rerender(<ChatConversationPage params={{ conversationId: "c-2" }} />);
    // c-1's read lands, blocked, after the person already moved on to c-2.
    late.c1 = conversation([{ ...WHOLE_TECH, available: false }], "blocked");
    view.rerender(<ChatConversationPage params={{ conversationId: "c-2" }} />);

    expect(screen.queryByText(HIDDEN_NOTICE)).not.toBeInTheDocument();
    expect(screen.getByText("respuesta persistida")).toBeInTheDocument();
    expect(scopeTrigger()).toHaveTextContent("Marketing");
  });

  // hide-chat-collection-selector: `test_chat_collection_and_area_selectors_coexist_independently`
  // was DELETED: one of the two "coexisting" controls no longer exists.

  // -------------------------------------------------------------------------
  // hide-chat-collection-selector (chat-query
  // §el-chat-no-ofrece-ningun-control-de-coleccion). `collection_id` never leaves
  // the client (`useQueryKnowledge.ts`), so a "Colección" control next to "Área de
  // consulta" looked like a retrieval filter and was not one.
  // -------------------------------------------------------------------------

  // Scenario: el chat no renderiza ningún control de colección
  it("test_chat_renders_no_collection_selector", () => {
    // Two collections is the shape that rendered the dropdown; one is the shape that
    // rendered the plain "Colección: {name}" label. Both routes, both shapes.
    const catalogues = [
      [
        { id: "proj-1", name: "Catálogo Uno" },
        { id: "proj-2", name: "Catálogo Dos" },
      ],
      [{ id: "proj-1", name: "Catálogo Uno" }],
    ];
    for (const catalogue of catalogues) {
      projects = catalogue;
      activeCollectionId = "proj-1";
      for (const route of ["bare", "detail"] as const) {
        const view = render(
          route === "bare" ? (
            <ChatPage />
          ) : (
            <ChatConversationPage params={{ conversationId: "c-1" }} />
          )
        );
        // Anchor: the scope bar IS on screen, so the negatives are not vacuous.
        const bar = screen.getByTestId("chat-scope-bar");
        expect(within(bar).getByRole("button", { name: /Área de consulta/ })).toBeInTheDocument();
        expect(screen.queryAllByRole("combobox", { name: /colecci/i })).toHaveLength(0);
        expect(screen.queryAllByText(/Colección/i)).toHaveLength(0);
        expect(screen.queryAllByText(/Catálogo Uno|Catálogo Dos/)).toHaveLength(0);
        view.unmount();
      }
    }
  });

  // Scenario: el chat no escribe la colección activa
  it("test_chat_pages_never_write_the_active_collection", async () => {
    // The auto-select of the first collection existed to feed the dropdown. With the
    // dropdown gone its only remaining effect was harmful: a question issued while the
    // selection was still `null` resolved AFTER the auto-select wrote the first id, the
    // issuing-context check saw `null !== "proj-1"`, and the `?new=1` tab never
    // canonicalized.
    projects = [
      { id: "proj-1", name: "Catálogo Uno" },
      { id: "proj-2", name: "Catálogo Dos" },
    ];
    activeCollectionId = null;
    const setActiveCollectionId = vi.fn();
    const store = await import("@/stores/collectionStore");
    const spy = vi.spyOn(store.collectionStore, "getState").mockReturnValue({
      setActiveCollectionId,
    } as unknown as ReturnType<typeof store.collectionStore.getState>);
    try {
      const bare = render(<ChatPage />);
      expect(screen.getByTestId("chat-scope-bar")).toBeInTheDocument();
      bare.unmount();
      render(<ChatConversationPage params={{ conversationId: "c-1" }} />);
      expect(screen.getByTestId("chat-scope-bar")).toBeInTheDocument();

      expect(setActiveCollectionId).not.toHaveBeenCalled();
    } finally {
      spy.mockRestore();
    }
  });
});
