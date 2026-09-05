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
 *       single-query-client-for-app
 */

import { readFileSync, existsSync } from "fs";
import { resolve } from "path";
import { describe, it, expect, vi, beforeEach } from "vitest";
import { act, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import React from "react";
import { ROOT } from "@/tests/unit/helpers/tsxScan";
import type { QueryResponse } from "@/types/api";

// Mock dependencies that are organisms with side effects — same shape as the retired
// ChatPageLayout.test.tsx, minus `useSources` (ChatPanel never called it; that hook
// belonged to the now-deleted DocumentsSidebar).
vi.mock("@/lib/api/useQueryKnowledge");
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
// `searchParams` above. A real `ProjectSelector` switch ends in exactly this: the
// store hook returns a different id and the page re-renders. It does NOT remount
// `ChatPanel` (the page puts no `key` on it), which is what makes an in-flight
// `/query` outlive the switch.
let activeProjectId = "proj-test";
vi.mock("@/stores/projectStore", () => ({
  useActiveProjectId: () => activeProjectId,
  projectStore: { getState: () => ({ setActiveProjectId: vi.fn() }) },
}));
vi.mock("@/lib/api/useProjects", () => ({
  useProjects: () => ({ data: [{ id: "proj-test", name: "Test Project" }] }),
}));
// chat-url-canonicalization: the page reads the ROOT client via `useQueryClient` (never
// a second instance — `single-query-client-for-app`). This file renders `ChatPage`
// without a real provider, so `useQueryClient` is stubbed to one spy object whose
// `prefetchQuery` the tests below drive.
const queryClientSpies = { prefetchQuery: vi.fn(), setQueryData: vi.fn() };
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
import ChatPage from "@/app/(app)/chat/page";

type UseQueryKnowledgeReturn = ReturnType<typeof useQueryKnowledge>;

function mockQueryKnowledge(overrides: Partial<UseQueryKnowledgeReturn> = {}) {
  vi.mocked(useQueryKnowledge).mockReturnValue({
    mutate: vi.fn(),
    isPending: false,
    isSuccess: false,
    data: undefined,
    error: null,
    reset: vi.fn(),
    ...overrides,
  } as UseQueryKnowledgeReturn);
}

function mockAuth() {
  vi.mocked(useAuth).mockReturnValue({
    claims: {
      sub: "user-1",
      org_id: "org-1",
      jti: "jti-1",
      exp: 9999999999,
    },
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
      } as unknown as UseQueryKnowledgeReturn;
    }
  );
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
}

describe("chat/page.tsx — single-column layout (Fase 8/WU-8)", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    searchParams = new URLSearchParams();
    activeProjectId = "proj-test";
    // Default: a resolved prefetch, so tests that only care about the navigation do
    // not have to drive the promise themselves.
    queryClientSpies.prefetchQuery.mockResolvedValue(undefined);
    mockQueryKnowledge();
    mockAuth();
    mockConversationHistoryHooks();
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
    // Cross-project navigation. `ChatPanel` is re-rendered, not remounted, when only
    // `projectId` changes, so a `/query` issued under `proj-test` resolves after the
    // switch. Without the comparison the page would prefetch
    // `["conversation", <new project>, <old project's conversation>]` — a cross-project
    // lookup whose failure `prefetchQuery` swallows — and then navigate to a
    // conversation under the wrong project context.
    searchParams = new URLSearchParams("new=1");
    const submit = mockQueryKnowledgeWithDeferredSubmit(ANSWER);

    const { rerender } = render(<ChatPage />);
    await submitQuestion("¿qué es un acorde?");

    // What a `ProjectSelector` switch does, minus the click: the store hook now
    // returns a different id and the page re-renders.
    activeProjectId = "proj-switched";
    rerender(<ChatPage />);

    await act(async () => {
      submit.resolve();
    });

    expect(queryClientSpies.prefetchQuery).not.toHaveBeenCalled();
    expect(routerSpies.replace).not.toHaveBeenCalled();
    expect(routerSpies.push).not.toHaveBeenCalled();
  });
});
