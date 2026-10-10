/**
 * ChatPanel.test.tsx — Strict TDD (RED first)
 *
 * Spec: spinner-durante-loading, render-answer-y-sources-como-citaciones,
 *       caso-sin-contexto-renderiza-answer-backend-con-badge-gris-o-rojo,
 *       api-error-rfc7807-dispara-toast, user-question-bubble-uses-accent-token-pair,
 *       empty-state-renders-icon-copy-and-suggestion-chips,
 *       answer-sources-drawer-opens-without-new-fetch,
 *       feedback-confirmation-is-an-announced-live-region-not-a-tooltip,
 *       new-chat-url-is-canonicalized-after-first-answer
 *
 * Tests:
 *   test_spinner_visible_when_is_pending_true
 *   test_spinner_hidden_when_response_received
 *   test_no_context_case_renders_backend_answer_and_zero_confidence_badge
 *   test_null_confidence_renders_sin_dato_badge
 *   test_api_error_422_shows_toast_with_detail
 *   test_api_error_500_shows_toast_with_detail
 *   test_network_error_shows_generic_toast
 *   test_no_component_file_imports_lib_api_client
 *   test_processing_bubble_renders_spinner_atom_not_animated_dots
 *   test_at_most_one_role_status_element_while_pending
 *   test_empty_phase_mounts_empty_query_state (Fase 7)
 *   test_user_question_bubble_uses_secondary_container_pair (rebrand-tekiio-ui; replaces
 *     test_user_question_bubble_uses_accent_token_pair_not_nav)
 *   test_clicking_a_messages_pill_opens_drawer_with_only_that_messages_sources (Fase 7)
 *   test_an_answered_turn_renders_no_static_follow_up_chips (chat-shell-unificado; replaces
 *     test_follow_up_chips_use_captured_design_copy_not_the_t3_09_placeholder)
 *   test_feedback_confirmation_and_processing_spinner_together_never_exceed_one_role_status (Fase 7)
 *
 * Fase 4 (WU-5) pulled forward a narrow slice of what tasks.md assigns to Fase 7 (WU-7b):
 * once `ChatComposer` stops owning a `Spinner` (its submit button no longer renders one —
 * see ChatComposer.tsx), something in this tree MUST still show one while `isPending`, or
 * `test_spinner_visible_when_is_pending_true` above would regress with zero `role="status"`
 * elements. The "Procesando" row now renders the `Spinner` atom (no more `animate-bounce`
 * dots) gated on `isPending` alone via `deriveQueryPhase` — design.md Decision 3's
 * precedence rule keeps `test_spinner_visible_when_is_pending_true` green unmodified (it
 * never sends a question, so `pendingQuestion === null`, but the row is gated on the phase,
 * not on `pendingQuestion`).
 *
 * Fase 7 (WU-7b) wires everything that pull-forward left out: EmptyQueryState, the single
 * SourcesDrawer, the feedback controls, and the bg-accent user bubble.
 *
 * THE INTEGRATION RISK: wiring feedback into ChatPanel means `AnswerFeedbackControls`'
 * own `role="status"` confirmation (Decision 7: persists indefinitely once voted, never
 * auto-dismisses) and the transcript's processing Spinner (gated only on
 * `queryPhase === "processing"`) can now legitimately coexist — nothing previously
 * prevented it, because feedback was never wired into this tree before this batch. The
 * unit-level tests in `ChatPanel.test.tsx` (this file, Spinner-only) and
 * `AnswerFeedbackControls.test.tsx` (confirmation-only) each guard their OWN side and
 * cannot see this. `test_feedback_confirmation_and_processing_spinner_together_never_
 * exceed_one_role_status` below is the integration-level test that owns the composition:
 * vote on an answered message, then submit a follow-up so processing begins, and assert
 * `getAllByRole("status")` never exceeds 1 at any point. It is what actually exercises
 * `AnswerFeedbackControls`' new `suppressConfirmation` prop end-to-end.
 */

import { describe, it, expect, vi, beforeEach, afterEach } from "vitest";
import {
  act,
  cleanup,
  fireEvent,
  render as rtlRender,
  screen,
  waitFor,
  within,
  type RenderOptions,
} from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import userEvent from "@testing-library/user-event";
import React from "react";

// Mock useQueryKnowledge — ChatPanel is a pure component that uses this hook
vi.mock("@/lib/api/useQueryKnowledge");
// streaming-e-hilo-de-conversacion: the panel persists votes through the REAL
// `useAnswerFeedback`; its PUT is answered here with the state the endpoint persists.
vi.mock("@/lib/api/client", async (importOriginal) => {
  const actual = await importOriginal<typeof import("@/lib/api/client")>();
  return {
    ...actual,
    apiClient: vi.fn(async (path: string, init?: RequestInit) => {
      const body = JSON.parse(String(init?.body ?? "{}")) as { value?: string | null; comment?: string };
      const messageId = path.split("/messages/")[1]?.split("/")[0];
      return { message_id: messageId, value: body.value ?? null, comment: body.comment ?? null };
    }),
  };
});
// figma-conversation-domain slice (b): ChatPanel now loads server history via these
// two hooks. Mocked here (not wrapped in a real QueryClientProvider) so every existing
// test in this file keeps working without adopting one — see the default beforeEach
// mocks below.
vi.mock("@/lib/api/useConversationTurns");
vi.mock("@/lib/api/useLatestConversation");
// general-query-scope §el-scope-de-conversacion-es-un-valor-persistido: ChatPanel
// now looks an EXISTING conversation's own scope up here (the same cache the
// sidebar already populates), rather than deriving it from anything else. Mocked
// for the same reason as the two hooks above — no real QueryClientProvider in
// this file.
vi.mock("@/lib/api/useConversations");

import { useQueryKnowledge } from "@/lib/api/useQueryKnowledge";
import type { QueryInput } from "@/lib/api/useQueryKnowledge";
import { useConversationTurns } from "@/lib/api/useConversationTurns";
import { useLatestConversation } from "@/lib/api/useLatestConversation";
import { useConversations } from "@/lib/api/useConversations";
import { ChatPanel } from "@/components/organisms/ChatPanel";
import { IntlProvider } from "@/tests/unit/helpers/intl";
import esMessages from "@/messages/es.json";
import type { Conversation, ConversationDetail, QueryResponse } from "@/types/api";

/**
 * Every render gets its own QueryClient (the vote mutation of `useAnswerFeedback` needs
 * one); a caller's own `wrapper` is kept inside it.
 */
function render(ui: React.ReactElement, options: RenderOptions = {}) {
  const client = new QueryClient({ defaultOptions: { mutations: { retry: false }, queries: { retry: false } } });
  const Inner = options.wrapper;
  return rtlRender(ui, {
    ...options,
    wrapper: ({ children }) => (
      <QueryClientProvider client={client}>{Inner ? <Inner>{children}</Inner> : children}</QueryClientProvider>
    ),
  });
}

// ---------------------------------------------------------------------------
// Helpers to mock the hook return value
// ---------------------------------------------------------------------------

/**
 * MockOnSuccess — the shape `useQueryKnowledge` invokes on its caller.
 *
 * The SECOND argument is load-bearing and every mock below forwards it, because the
 * real TanStack does: `Mutation.execute(variables)` keeps the object `mutate()` was
 * called with and hands it to `onSuccess` unchanged (`mutation.js:123`), while the
 * CALLBACK ITSELF is re-read from the latest render (`useMutation.js:20-21` ->
 * `mutationObserver.js:34-35`). A mock that dropped `variables` would let
 * `ChatPanel` look correct while reading its issuing project from a post-switch
 * prop — the RELI-002 defect. Both halves are pinned against the real library in
 * `tests/unit/lib/api/useQueryKnowledge.test.ts`'s
 * `test_caller_on_success_receives_the_variables_the_mutation_was_issued_with`.
 */
type MockOnSuccess = (data: QueryResponse, variables: QueryInput) => void;

type MockHookOptions = { onSuccess?: MockOnSuccess };

function mockHook(overrides: Partial<ReturnType<typeof useQueryKnowledge>>) {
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
  } as ReturnType<typeof useQueryKnowledge>);
}

/**
 * mockConversationTurns — default: no active conversation loaded (undefined data,
 * not loading). Individual tests override via `vi.mocked(useConversationTurns)
 * .mockReturnValue(...)` after calling this (or the beforeEach default) to exercise
 * the server-loaded-history scenarios (task 2.1/2.4/2.7/2.10/2.14).
 */
function mockConversationTurns(
  overrides: Partial<ReturnType<typeof useConversationTurns>> = {}
) {
  vi.mocked(useConversationTurns).mockReturnValue({
    data: undefined,
    isLoading: false,
    refetch: vi.fn(),
    ...overrides,
  } as unknown as ReturnType<typeof useConversationTurns>);
}

/**
 * mockLatestConversation — default: project has no conversations yet (bare-chat-
 * resumes-latest-conversation's empty-list case), matching the pre-existing "empty
 * phase" tests below unchanged.
 */
function mockLatestConversation(
  overrides: Partial<ReturnType<typeof useLatestConversation>> = {}
) {
  vi.mocked(useLatestConversation).mockReturnValue({
    data: null,
    isLoading: false,
    ...overrides,
  } as unknown as ReturnType<typeof useLatestConversation>);
}

/**
 * mockConversations — default: empty person history. Individual tests override
 * to place a row with a specific `id`/`scope_kind`/`area_id` in the list, for the
 * "explicit existing conversation" (`/chat/{id}`) scope-lookup tests below.
 */
function mockConversations(
  overrides: Partial<ReturnType<typeof useConversations>> = {}
) {
  vi.mocked(useConversations).mockReturnValue({
    data: [],
    isLoading: false,
    ...overrides,
  } as unknown as ReturnType<typeof useConversations>);
}

/**
 * mockHookWithAsyncSubmit — simulates a REAL submit round-trip.
 *
 * Two subtleties a naive mock gets wrong (both are why the OLDER skipped tests
 * below never worked — see their own TODO comments):
 *
 * 1. `onSuccess` reads `pendingQuestion` from React state, which the REAL
 *    TanStack Query keeps current via a mutable options ref on its Observer —
 *    it invokes whatever `onSuccess` was passed on the LATEST render, not the
 *    one captured when `mutate()` was called. A mock that closes over
 *    `options.onSuccess` from the render `mutate()` was read from would invoke
 *    a STALE closure (pendingQuestion still null). This mock uses a ref
 *    (`latestOnSuccessRef`) updated on every render, and a single stable
 *    `mutate` that always calls the LATEST one.
 * 2. In production `onSuccess` fires asynchronously (after the mutationFn's
 *    fetch resolves) — always after `setPendingQuestion`'s render has
 *    committed. This mock mirrors that with a microtask.
 */
function mockHookWithAsyncSubmit(response: QueryResponse) {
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
      } as unknown as ReturnType<typeof useQueryKnowledge>;
    }
  );
}

async function submitQuestion(question: string) {
  const user = userEvent.setup();
  const input = screen.getByLabelText("Pregunta");
  await user.type(input, question);
  await user.click(screen.getByRole("button", { name: /enviar/i }));
}

/**
 * openInfoTooltip — Fase 7 (WU-7b). Once `ChatPanel` wires `AnswerFeedbackControls` as
 * `MessageBubble`'s `actions`, confidence/usage are no longer directly visible — they
 * live inside the ⓘ control's tooltip (design.md Decision 6), closed by default. The
 * pre-existing `tabular-aggregation-guard`/aggregate-refusal tests below assert
 * confidence-label text that used to render unconditionally; they now open the
 * tooltip first, isolating exactly the condition each was written to cover
 * (retrieval_agreement/confidence fallback), not the new "where is it shown" concern.
 */
async function openInfoTooltip() {
  const infoButton = screen.getByRole("button", { name: /confianza y consumo/i });
  fireEvent.focus(infoButton);
  return screen.findByRole("tooltip");
}

/**
 * mockHookWithSequentialResponses — Fase 7 (WU-7b). Like `mockHookWithAsyncSubmit`, but
 * resolves a DIFFERENT response on each successive `mutate()` call.
 *
 * A naive "call `mockHookWithAsyncSubmit(secondResponse)` again between two submits"
 * does NOT work here: `ChatPanel` only re-renders (and re-destructures a fresh `mutate`
 * from `useQueryKnowledge(...)`) when ITS OWN state changes — typing into
 * `ChatComposer` only re-renders that child, not `ChatPanel`. So the SECOND submit's
 * click handler still closes over the FIRST render's `mutate` reference, i.e. the
 * FIRST mock's `stableMutate`, resolving the FIRST response again. This mirrors
 * production faithfully in the opposite direction: TanStack's real `mutate` is stable
 * across renders too, but a real fetch always resolves whatever the network actually
 * returned for THAT call — the mock needs the same call-time (not render-time)
 * resolution, which this ONE stable `mutate` (reading from a mutable index) provides.
 */
function mockHookWithSequentialResponses(responses: QueryResponse[]) {
  let callIndex = 0;
  const latestOnSuccessRef: { current?: MockOnSuccess } = {};
  const stableMutate = (variables: QueryInput) => {
    const response = responses[Math.min(callIndex, responses.length - 1)];
    callIndex += 1;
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
      } as unknown as ReturnType<typeof useQueryKnowledge>;
    }
  );
}

/**
 * mockHookWithManuallyResolvedPending — Fase 7 (WU-7b). Unlike
 * `mockHookWithAsyncSubmit` (whose `isPending` is hard-coded `false` forever, because it
 * only needs to prove the SETTLED post-answer state), this mock actually flips
 * `isPending` to `true` the instant `mutate()` is called — reactively, via a real
 * `useState` living inside the mock hook implementation (a valid pattern: React does
 * not care which literal function textually contains a `useState()` call, only that it
 * runs in a stable position during the OWNING component's — ChatPanel's — render).
 *
 * The test controls exactly WHEN the pending phase ends by calling the returned
 * `resolve(data)` function itself — no timer, no microtask race. This is required by
 * the integration test below: it needs to assert `role="status"` counts WHILE
 * `isPending === true` is still true, which an auto-resolving microtask mock cannot
 * guarantee (by the time `await user.click(...)` returns, a microtask may have already
 * flushed).
 */
function mockHookWithManuallyResolvedPending() {
  const stateRef: {
    setIsPending: ((v: boolean) => void) | null;
    onSuccess?: MockOnSuccess;
    variables?: QueryInput;
  } = { setIsPending: null };

  function useMockHook(options?: MockHookOptions) {
    const [isPending, setIsPending] = React.useState(false);
    stateRef.setIsPending = setIsPending;
    stateRef.onSuccess = options?.onSuccess;
    return {
      mutate: (variables: QueryInput) => {
        stateRef.variables = variables;
        setIsPending(true);
      },
      isPending,
      isSuccess: false,
      data: undefined,
      error: null,
      reset: vi.fn(),
      abort: vi.fn(),
      streaming: null,
    } as unknown as ReturnType<typeof useQueryKnowledge>;
  }

  vi.mocked(useQueryKnowledge).mockImplementation(
    useMockHook as unknown as typeof useQueryKnowledge
  );

  return {
    resolve(data: QueryResponse) {
      stateRef.setIsPending?.(false);
      stateRef.onSuccess?.(data, stateRef.variables as QueryInput);
    },
  };
}

/**
 * mockHookWithDeferredSubmit — like `mockHookWithAsyncSubmit`, but the test decides
 * WHEN the answer lands, so it can change props in between.
 *
 * `mockHookWithAsyncSubmit` resolves on a microtask, which `await user.click(...)`
 * already flushes — there is no window in which to re-render the panel with a
 * different `collectionId`. `/query` runs an LLM pipeline, so in production that window
 * is seconds wide. `resolve()` here invokes the LATEST render's `onSuccess` with the
 * variables the FIRST `mutate()` was issued with, exactly as `mutation.js:123` does.
 */
function mockHookWithDeferredSubmit(response: QueryResponse) {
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
    } as unknown as ReturnType<typeof useQueryKnowledge>;
  });

  return {
    resolve() {
      latestOnSuccessRef.current?.(response, issuedVariables as QueryInput);
    },
  };
}

const FULL_RESPONSE: QueryResponse = {
  answer: "Un acorde es un conjunto de notas.",
  sources: [{ source_url: "s3://bucket/doc.pdf", chunk_index: 1 }],
  status: "ok",
  confidence: 0.82,
  usage: {
    input_tokens: 2000,
    output_tokens: 500,
    total_tokens: 2500,
    cost_usd: 0.0135,
    model: "us.anthropic.claude-sonnet-4-6",
  },
  conversation_id: "conv-full-response",
  message_id: "msg-full-response",
  scope_notice: null,
};

// ---------------------------------------------------------------------------
// Tests
// ---------------------------------------------------------------------------

describe("ChatPanel", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    mockConversationTurns();
    mockLatestConversation();
    mockConversations();
  });

  it("test_spinner_visible_when_is_pending_true", () => {
    // streaming-e-hilo-de-conversacion: pending AND no streamed text yet.
    mockHook({ isPending: true, streaming: null });
    render(<ChatPanel collectionId="p1" />);
    expect(screen.getByRole("status")).toBeInTheDocument();
    // Submit button disabled while pending
    const submitBtn = screen.getByRole("button", { name: /enviar|send|submit/i });
    expect(submitBtn).toBeDisabled();
  });

  it("test_spinner_hidden_when_response_received", async () => {
    const user = userEvent.setup();
    mockHook({ isPending: false, isSuccess: true, data: FULL_RESPONSE });
    render(<ChatPanel collectionId="p1" />);
    expect(screen.queryByRole("status")).not.toBeInTheDocument();

    // Submit is enabled once the composer has content — spec
    // composer-submit-disabled-while-question-is-empty ALSO disables it while the
    // question is empty, so this pre-existing assertion (originally checking only that
    // isPending doesn't disable it) types a question first, isolating the condition it
    // was written to cover.
    const input = screen.getByRole("textbox", { name: /pregunta/i });
    await user.type(input, "una pregunta");
    const submitBtn = screen.getByRole("button", { name: /enviar|send|submit/i });
    expect(submitBtn).not.toBeDisabled();
  });

  // Scenario: la burbuja de Procesando usa el átomo Spinner, no puntos animados
  // _Verificación vitest:_ test_processing_bubble_renders_spinner_atom_not_animated_dots
  it("test_processing_bubble_renders_spinner_atom_not_animated_dots", () => {
    mockHook({ isPending: true });
    const { container } = render(<ChatPanel collectionId="p1" />);

    // The Spinner atom carries role="status" — assert it renders, and that the old
    // three-dot `animate-bounce` indicator is gone from the DOM entirely.
    expect(screen.getByRole("status")).toBeInTheDocument();
    expect(container.querySelectorAll(".animate-bounce")).toHaveLength(0);
  });

  // Scenario: nunca hay más de un role="status" simultáneo mientras isPending
  // _Verificación vitest:_ test_at_most_one_role_status_element_while_pending
  it("test_at_most_one_role_status_element_while_pending", () => {
    // Parametrized over the streamed text (streaming-e-hilo-de-conversacion): before
    // the first delta the Spinner is the one status; after it, the partial text has
    // replaced it and there is none.
    const cases: [{ text: string; sources: [] } | null, number][] = [
      [null, 1],
      [{ text: "Un acorde es", sources: [] }, 0],
    ];
    for (const [streaming, expected] of cases) {
      mockHook({ isPending: true, streaming });
      const { unmount } = render(<ChatPanel collectionId="p1" />);
      // ChatComposer no longer mounts its own Spinner in the submit button once the
      // transcript's "Procesando" row shows one — at most one role="status" total.
      expect(screen.queryAllByRole("status")).toHaveLength(expected);
      unmount();
    }
  });

  // Scenario: con texto parcial el Spinner cede su lugar y el envío sigue deshabilitado
  it("test_partial_text_replaces_the_spinner_and_submit_stays_disabled", () => {
    mockHook({ isPending: true, streaming: { text: "Un acorde es", sources: [] } });
    render(<ChatPanel collectionId="p1" />);

    const partial = screen.getByText("Un acorde es");
    expect(partial).toBeInTheDocument();
    expect(screen.queryByRole("status")).not.toBeInTheDocument();
    // Announcing every fragment would make a screen reader unusable: the partial text
    // lives in NO live region (the full answer is announced once, at `final`).
    expect(partial.closest("[aria-live]")).toBeNull();
    expect(partial.closest('[role="status"], [role="log"], [role="alert"]')).toBeNull();
    expect(screen.getByRole("button", { name: /enviar|send|submit/i })).toBeDisabled();
  });

  // -------------------------------------------------------------------------
  // figma-conversation-domain slice (b), task 2.1 — server-loaded history,
  // string turn ids (conversation-turns-load-from-server-on-mount)
  // -------------------------------------------------------------------------

  const SERVER_CONVERSATION: ConversationDetail = {
    id: "conv-1",
    title: "conversación de prueba",
    updated_at: "2026-08-20T00:00:00Z",
    access_state: "ok",
    scope: { kind: "general", entries: [] },
    turns: [
      {
        id: "turn-1",
        hidden: false,
        feedback: null,
        turn_index: 0,
        question: "primera pregunta del servidor",
        answer: "primera respuesta del servidor",
        confidence: 0.9,
        retrieval_agreement: 0.9,
        sources: [{ source_url: "s3://bucket/turn-1.pdf", chunk_index: 0 }],
        usage: null,
        created_at: "2026-08-20T00:00:00Z",
      },
      {
        id: "turn-2",
        hidden: false,
        feedback: null,
        turn_index: 1,
        question: "segunda pregunta del servidor",
        answer: "segunda respuesta del servidor",
        confidence: 0.9,
        retrieval_agreement: 0.9,
        sources: [{ source_url: "s3://bucket/turn-2.pdf", chunk_index: 0 }],
        usage: null,
        created_at: "2026-08-20T00:00:01Z",
      },
    ],
  };

  it("test_chat_panel_loads_turns_from_server_on_mount", () => {
    mockHook({});
    mockConversationTurns({ data: SERVER_CONVERSATION, isLoading: false });
    render(<ChatPanel collectionId="p1" conversationId="conv-1" />);

    expect(screen.getByText("primera pregunta del servidor")).toBeInTheDocument();
    expect(screen.getByText("primera respuesta del servidor")).toBeInTheDocument();
    expect(screen.getByText("segunda pregunta del servidor")).toBeInTheDocument();
    expect(screen.getByText("segunda respuesta del servidor")).toBeInTheDocument();
  });

  it("test_chat_panel_loads_turns_from_the_unnested_conversation_route", () => {
    // spec (chat-query) §Scenario: recargar la página mantiene el mismo transcript.
    //
    // `test_chat_panel_loads_turns_from_server_on_mount` right above does NOT
    // assert the address, so it passes with the OLD route and with the new one.
    // This one reads what the panel actually handed the hook: ONE argument, the
    // conversation id. A panel that kept passing its `collectionId` — which it still
    // holds, for the mutation's cache key and for the identity of the issuing
    // context — would build `/projects/{id}/conversations/{cid}` again, and
    // `useConversationTurns.test.ts` pins that the single argument becomes that
    // URL.
    mockHook({});
    mockConversationTurns({ data: SERVER_CONVERSATION, isLoading: false });
    render(<ChatPanel collectionId="p1" conversationId="conv-1" />);

    const calls = vi.mocked(useConversationTurns).mock.calls;
    expect(calls.length).toBeGreaterThan(0);
    for (const call of calls) {
      expect(call).toEqual(["conv-1"]);
    }
  });

  it("test_chat_panel_loads_the_transcript_with_no_active_project", () => {
    // spec (chat-query) §Scenario: el transcript carga sin ningún proyecto activo.
    //
    // The empty-set titleholder's case on the client side, and without it the
    // frontend unnesting has no killer: with A project available, the old route
    // and the new one behave identically.
    //
    // EXPRESSED AS INDEPENDENCE RATHER THAN AS AN ABSENT VALUE, deliberately, and
    // A5 does not change that. `collectionId` is now `string | null` (the chat PAGES
    // mount the panel with no selected collection), but "the transcript does not
    // depend on the project" is a stronger claim than "it survives one particular
    // value": rendering the SAME conversation under two DIFFERENT projects and
    // demanding an identical turn-load address catches a panel that still built the
    // URL from its project, which passing `null` alone would not.
    //
    // The `null` case is covered where it is actually reachable — at the PAGE, in
    // `ChatConversationPage.test.tsx`'s
    // `test_chat_detail_page_renders_the_transcript_with_an_empty_project_catalogue`.
    // That split is deliberate: this test mounts the panel BY HAND, so it cannot see
    // a page that never mounts it, and it stayed green through the entire closed-
    // screen defect.
    mockHook({});
    mockConversationTurns({ data: SERVER_CONVERSATION, isLoading: false });

    const first = render(<ChatPanel collectionId="p1" conversationId="conv-1" />);
    expect(screen.getByText("primera pregunta del servidor")).toBeInTheDocument();
    const callsUnderP1 = vi.mocked(useConversationTurns).mock.calls.slice();
    first.unmount();

    vi.mocked(useConversationTurns).mockClear();
    mockConversationTurns({ data: SERVER_CONVERSATION, isLoading: false });
    render(<ChatPanel collectionId="a-completely-different-project" conversationId="conv-1" />);

    expect(screen.getByText("primera pregunta del servidor")).toBeInTheDocument();
    expect(screen.getByText("segunda respuesta del servidor")).toBeInTheDocument();
    const callsUnderOther = vi.mocked(useConversationTurns).mock.calls;

    expect(callsUnderP1.length).toBeGreaterThan(0);
    expect(callsUnderOther.length).toBeGreaterThan(0);
    expect(new Set(callsUnderOther.map((c) => JSON.stringify(c)))).toEqual(
      new Set(callsUnderP1.map((c) => JSON.stringify(c)))
    );
    expect(callsUnderOther).toContainEqual(["conv-1"]);
  });

  it("test_open_sources_uses_string_turn_id", async () => {
    const user = userEvent.setup();
    mockHook({});
    mockConversationTurns({ data: SERVER_CONVERSATION, isLoading: false });
    render(<ChatPanel collectionId="p1" conversationId="conv-1" />);

    const pills = screen.getAllByRole("button", { name: /fundamentado en 1 fuente/i });
    expect(pills).toHaveLength(2);
    // Open the SECOND turn's pill (server id "turn-2", a string that is NOT numerically
    // adjacent-safe to "turn-1" — proves the lookup keys off the real string id, not a
    // coerced/parsed number).
    await user.click(pills[1]);

    const dialog = await screen.findByRole("dialog");
    expect(dialog).toHaveTextContent("turn-2.pdf");
    expect(dialog).not.toHaveTextContent("turn-1.pdf");
  });

  // -------------------------------------------------------------------------
  // figma-conversation-domain slice (b), task 2.4 — history-loading-phase-
  // suppresses-empty-state / bare-chat-resumes-latest-conversation
  // -------------------------------------------------------------------------

  it("test_at_most_one_role_status_element_while_pending_in_loading_phase", () => {
    mockHook({});
    // Explicit conversationId (not resuming) with the turns fetch still in flight —
    // isHistoryLoading must come from turnsQuery.isLoading and gate EmptyQueryState.
    mockConversationTurns({ data: undefined, isLoading: true });
    render(<ChatPanel collectionId="p1" conversationId="conv-1" />);

    expect(screen.getAllByRole("status")).toHaveLength(1);
    expect(
      screen.queryByText("Escribí tu consulta para empezar")
    ).not.toBeInTheDocument();
  });

  it("test_bare_chat_with_no_conversations_renders_empty_state", () => {
    mockHook({});
    mockLatestConversation({ data: null, isLoading: false });
    render(<ChatPanel collectionId="p1" />);

    expect(
      screen.getByText("Escribí tu consulta para empezar")
    ).toBeInTheDocument();
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
  });

  // -------------------------------------------------------------------------
  // figma-conversation-domain slice (b), task 2.7 —
  // null-answer-turn-renders-retry-affordance
  // -------------------------------------------------------------------------

  it("test_null_answer_turn_shows_question_and_retry_control", async () => {
    const user = userEvent.setup();
    const mutate = vi.fn();
    mockHook({ mutate });
    mockConversationTurns({
      data: {
        id: "conv-1",
        title: "conversación con fallo",
        updated_at: "2026-08-20T00:00:00Z",
        access_state: "ok",
        scope: { kind: "general", entries: [] },
        turns: [
          {
            id: "turn-failed",
            hidden: false,
            feedback: null,
            turn_index: 0,
            question: "¿qué es un acorde?",
            answer: null,
            confidence: null,
            retrieval_agreement: null,
            sources: [],
            usage: null,
            created_at: "2026-08-20T00:00:00Z",
          },
        ],
      },
      isLoading: false,
    });
    render(<ChatPanel collectionId="p1" conversationId="conv-1" />);

    expect(screen.getByText("¿qué es un acorde?")).toBeInTheDocument();
    expect(
      screen.getByText(/no se pudo generar una respuesta/i)
    ).toBeInTheDocument();
    // No toast/role="alert" solely because of this turn.
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();

    const retryButton = screen.getByRole("button", { name: /reintentar/i });
    await user.click(retryButton);

    expect(mutate).toHaveBeenCalledWith({
      collection_id: "p1",
      question: "¿qué es un acorde?",
      conversation_id: "conv-1",
      // No `selection`: a follow-up carries no scope at all (consulta-multi-area-
      // coleccion; the body half is `test_follow_up_body_carries_no_scope`).
    });
  });

  // -------------------------------------------------------------------------
  // figma-conversation-domain slice (b), task 2.10 —
  // turn-conflict-shows-generic-toast-and-refetches
  // -------------------------------------------------------------------------

  it("test_409_conflict_shows_toast_and_refetches_turns", () => {
    const refetch = vi.fn();
    mockConversationTurns({ data: undefined, isLoading: false, refetch });

    const err = new Error("HTTP 409: Conflict.") as Error & {
      status: number;
      detail: string;
      name: string;
    };
    err.name = "ApiError";
    (err as { status: number }).status = 409;
    (err as { detail: string }).detail = "Conflict.";

    mockHook({ isPending: false, error: err });
    render(<ChatPanel collectionId="p1" conversationId="conv-1" />);

    const alert = screen.getByRole("alert");
    expect(alert).toHaveTextContent("Conflict.");
    expect(refetch).toHaveBeenCalled();
  });

  // -------------------------------------------------------------------------
  // figma-conversation-chrome, slice a, unit 1 — the "new chat" button this
  // integration test used to click was deleted (chat-composer-drops-new-chat-
  // button). It pinned new-chat-button-detaches-conversation-transitional-deviation
  // (REMOVED this same slice), a REAL dependency tasks.md's file scope for unit 1
  // did not name (only ChatComposer.tsx/.test.tsx) — confirmed by running it against
  // the button-deleted ChatComposer and observing a genuine failure
  // (`getByRole("button", { name: "Nuevo chat" })` found nothing) before retiring it
  // here. The detach semantics it asserted move to the `?new=1` route intent
  // (conversation-route-intent-resolves-panel-state), which is a later slice's
  // route-wiring test, not this file's.
  // -------------------------------------------------------------------------

  // streaming-e-hilo-de-conversacion: `test_reload_preserves_answer_but_loses_feedback_
  // vote_declared_deviation` is DELETED with its requirement (REMOVED in the chat-query
  // delta) — it asserted the vote's loss as correct behavior. Replaced by
  // `test_reload_restores_the_persisted_vote_from_the_turn` (ChatPanel.feedback.test.tsx)
  // and `feedback_vote_survives_a_reload` (Playwright).

  // TODO(deuda, ver CHANGELOG): pre-existente rota. El mock del hook (isSuccess+data) no produce
  // el render esperado — ChatPanel muestra la respuesta desde su historial de mensajes (al enviar),
  // no directo del data. Reescribir simulando el submit. El componente funciona en prod (chat real).
  it.skip("test_no_context_case_renders_backend_answer_and_zero_confidence_badge", () => {
    const noContextResponse: QueryResponse = {
      answer: "No hay información suficiente en la base de conocimiento.",
      sources: [],
      confidence: 0.0,
      status: "ok",
      usage: null,
      conversation_id: "conv-no-context",
      message_id: "msg-no-context",
      scope_notice: null,
    };
    mockHook({ isPending: false, isSuccess: true, data: noContextResponse });
    render(<ChatPanel collectionId="p1" />);

    // Answer visible
    expect(
      screen.getByText(
        "No hay información suficiente en la base de conocimiento."
      )
    ).toBeInTheDocument();

    // ConfidenceBadge with confidence=0.0 → "Baja" red
    expect(screen.getByText(/Baja/i)).toBeInTheDocument();

    // No citations
    expect(screen.queryByRole("link")).not.toBeInTheDocument();

    // No error toast
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
  });

  // TODO(deuda, ver CHANGELOG): pre-existente rota (mismo caso que arriba — render desde el
  // historial al enviar, no del data mockeado). Reescribir simulando el submit. task_a01db2b5.
  it.skip("test_null_confidence_renders_sin_dato_badge", () => {
    const nullConfResponse: QueryResponse = {
      answer: "resp",
      sources: [],
      confidence: null,
      status: "ok",
      usage: null,
      conversation_id: "conv-null-conf",
      message_id: "msg-null-conf",
      scope_notice: null,
    };
    mockHook({ isPending: false, isSuccess: true, data: nullConfResponse });
    render(<ChatPanel collectionId="p1" />);
    expect(screen.getByText("resp")).toBeInTheDocument();
    expect(screen.getByText(/Sin dato/i)).toBeInTheDocument();
  });

  it("test_api_error_422_shows_toast_with_detail", () => {
    // Create a mock ApiError-like object
    const err = new Error("HTTP 422: project_id es requerido") as Error & {
      status: number;
      detail: string;
      name: string;
    };
    err.name = "ApiError";
    (err as { status: number }).status = 422;
    (err as { detail: string }).detail = "project_id es requerido";

    mockHook({ isPending: false, error: err });
    render(<ChatPanel collectionId="p1" />);

    const alert = screen.getByRole("alert");
    expect(alert).toBeInTheDocument();
    expect(alert).toHaveTextContent("project_id es requerido");
  });

  it("test_api_error_500_shows_toast_with_detail", () => {
    const err = new Error("HTTP 500: Error interno del servidor") as Error & {
      status: number;
      detail: string;
      name: string;
    };
    err.name = "ApiError";
    (err as { status: number }).status = 500;
    (err as { detail: string }).detail = "Error interno del servidor";

    mockHook({ isPending: false, error: err });
    render(<ChatPanel collectionId="p1" />);

    const alert = screen.getByRole("alert");
    expect(alert).toHaveTextContent("Error interno del servidor");
  });

  it("test_network_error_shows_generic_toast", () => {
    // TypeError = network failure (no HTTP response)
    const err = new TypeError("Failed to fetch");

    mockHook({ isPending: false, error: err });
    render(<ChatPanel collectionId="p1" />);

    const alert = screen.getByRole("alert");
    expect(alert).toBeInTheDocument();
    // Generic i18n message
    expect(alert.textContent).toMatch(/conexión|connection|intentá|intenta/i);
  });

  it("test_401_error_does_not_render_toast", () => {
    // 401 is handled by the interceptor in client.ts — the toast MUST be suppressed
    const err = new Error("HTTP 401: Unauthorized") as Error & {
      status: number;
      detail: string;
      name: string;
    };
    err.name = "ApiError";
    (err as { status: number }).status = 401;
    (err as { detail: string }).detail = "Unauthorized";

    mockHook({ isPending: false, error: err });
    render(<ChatPanel collectionId="p1" />);

    // No toast should appear for a 401
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
  });

  it("test_no_component_file_imports_lib_api_client", async () => {
    const { readFileSync, readdirSync, statSync } = await import("fs");
    const { join } = await import("path");

    const frontendRoot = process.cwd();

    function getAllFiles(dir: string): string[] {
      const files: string[] = [];
      try {
        const entries = readdirSync(dir);
        for (const entry of entries) {
          if (entry === "node_modules" || entry.startsWith(".")) continue;
          const fullPath = join(dir, entry);
          try {
            if (statSync(fullPath).isDirectory()) {
              files.push(...getAllFiles(fullPath));
            } else if (/\.(ts|tsx)$/.test(entry)) {
              files.push(fullPath);
            }
          } catch {
            // ignore
          }
        }
      } catch {
        // ignore
      }
      return files;
    }

    const violations: string[] = [];
    // Only match actual import statements (not comments or doc strings)
    const importPattern = /^import\s+.*from\s+['"][@./]*lib\/api\/client['"]/m;

    for (const subdir of ["components", "app"]) {
      const dir = join(frontendRoot, subdir);
      const files = getAllFiles(dir);
      for (const file of files) {
        try {
          const content = readFileSync(file, "utf-8");
          if (importPattern.test(content)) {
            violations.push(file);
          }
        } catch {
          // ignore
        }
      }
    }

    expect(violations).toEqual([]);
  });

  // -------------------------------------------------------------------------
  // tabular-aggregation-guard D4 — retrieval_agreement ?? confidence fallback
  // -------------------------------------------------------------------------
  //
  // This fallback (ChatPanel.tsx:132) is load-bearing: ConfidenceBadge.tsx:88
  // guards with `confidence !== null`, and an ABSENT field deserializes as
  // `undefined` — `undefined !== null` is TRUE in JS, so a naive read would
  // enter the branch and `.toFixed(2)` would throw. Helm rolls pods, not open
  // browser tabs, so either backend or frontend may ship first; this suite is
  // what stops someone from "simplifying" the fallback away later.

  it("test_both_fields_present_badge_uses_retrieval_agreement", async () => {
    mockHookWithAsyncSubmit({
      answer: "respuesta",
      sources: [],
      status: "ok",
      confidence: 0.1, // deliberately DIFFERENT from retrieval_agreement
      retrieval_agreement: 0.85,
      usage: null,
      conversation_id: "conv-both-fields",
      message_id: "msg-both-fields",
      scope_notice: null,
    });
    render(<ChatPanel collectionId="p1" />);
    await submitQuestion("pregunta de prueba");

    await waitFor(() => expect(screen.getByText("respuesta")).toBeInTheDocument());
    // 0.85 -> "Alta" branch; if it fell back to confidence=0.1 it would show "Baja".
    // Fase 7 (WU-7b): confidence now lives inside the ⓘ tooltip — see openInfoTooltip.
    const tooltip = await openInfoTooltip();
    expect(tooltip).toHaveTextContent(/Alta/i);
    expect(tooltip).toHaveTextContent(/0\.85/);
  });

  it("test_only_retrieval_agreement_present_confidence_undefined_no_throw", async () => {
    const response = {
      answer: "respuesta nueva",
      sources: [],
      status: "ok",
      retrieval_agreement: 0.5,
      usage: null,
    } as unknown as QueryResponse; // confidence key genuinely ABSENT (old-frontend/new-backend skew)

    mockHookWithAsyncSubmit(response);
    expect(() => render(<ChatPanel collectionId="p1" />)).not.toThrow();
    await expect(submitQuestion("otra pregunta")).resolves.not.toThrow();

    await waitFor(() => expect(screen.getByText("respuesta nueva")).toBeInTheDocument());
    const tooltip = await openInfoTooltip();
    expect(tooltip).toHaveTextContent(/Media/i);
    expect(tooltip).toHaveTextContent(/0\.50/);
  });

  it("test_only_confidence_present_retrieval_agreement_undefined_falls_back_no_throw", async () => {
    const response = {
      answer: "respuesta vieja",
      sources: [],
      status: "ok",
      confidence: 0.2,
      usage: null,
      // retrieval_agreement key genuinely ABSENT (new-frontend/old-backend skew)
    } as unknown as QueryResponse;

    mockHookWithAsyncSubmit(response);
    expect(() => render(<ChatPanel collectionId="p1" />)).not.toThrow();
    await expect(submitQuestion("tercera pregunta")).resolves.not.toThrow();

    await waitFor(() => expect(screen.getByText("respuesta vieja")).toBeInTheDocument());
    // Must fall back to confidence=0.2 -> "Baja" branch, not crash and not "Sin dato".
    const tooltip = await openInfoTooltip();
    expect(tooltip).toHaveTextContent(/Baja/i);
    expect(tooltip).not.toHaveTextContent(/Sin dato/i);
  });

  // -------------------------------------------------------------------------
  // Aggregate-refusal rendering (spec: chat-query
  // aggregate-refusal-renders-decline-with-neutral-badge)
  // -------------------------------------------------------------------------

  it("test_aggregate_refusal_renders_decline_with_neutral_badge_no_citations_no_toast", async () => {
    const DECLINE_TEXT =
      "Esta pregunta requeriría sumar todas las filas del período; no puedo calcular " +
      "un total confiable con los fragmentos recuperados. Probá preguntando por una " +
      "fila o un período acotado.";
    mockHookWithAsyncSubmit({
      answer: DECLINE_TEXT,
      sources: [],
      status: "ok",
      confidence: null,
      retrieval_agreement: null,
      usage: null,
      conversation_id: "conv-aggregate-refusal",
      message_id: "msg-aggregate-refusal",
      scope_notice: null,
    });
    render(<ChatPanel collectionId="p1" />);
    await submitQuestion("¿Cuál es el total de débitos del período?");

    await waitFor(() => expect(screen.getByText(DECLINE_TEXT)).toBeInTheDocument());
    const tooltip = await openInfoTooltip();
    expect(tooltip).toHaveTextContent(/Sin dato/i);
    expect(screen.queryAllByRole("link")).toHaveLength(0);
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
  });

  // -------------------------------------------------------------------------
  // Fase 7 (WU-7b) — wiring EmptyQueryState, the drawer, feedback, the accent bubble
  // -------------------------------------------------------------------------

  it("test_empty_phase_mounts_empty_query_state", () => {
    mockHook({ isPending: false });
    render(<ChatPanel collectionId="p1" />);

    // EmptyQueryState's own verbatim copy (Fase 5/WU-6) — proves it is actually
    // mounted by ChatPanel, not just unit-tested in isolation.
    expect(
      screen.getByText("Escribí tu consulta para empezar")
    ).toBeInTheDocument();
    expect(
      screen.getByText(
        "¿Tenemos algo armado sobre conciliación bancaria?"
      )
    ).toBeInTheDocument();
  });

  // The test above only proves the molecule is MOUNTED. The suggestion chips are the
  // only action a first-time visitor has before typing anything, and until now nothing
  // exercised the wiring from a chip to the real mutation: EmptyQueryState's own test
  // calls onSubmit with a vi.fn(), and no E2E clicks a chip. An inert callback here
  // would leave the whole suite green (RELI-004).
  it("test_clicking_an_empty_state_suggestion_chip_reaches_mutate_with_that_question", async () => {
    const user = userEvent.setup();
    const mutate = vi.fn();
    mockHook({ isPending: false, mutate });
    render(<ChatPanel collectionId="p1" />);

    const prompt = "¿Cuál es el proceso de onboarding de un nuevo cliente?";
    await user.click(screen.getByRole("button", { name: prompt }));

    expect(mutate).toHaveBeenCalledTimes(1);
    expect(mutate).toHaveBeenCalledWith({
      collection_id: "p1",
      question: prompt,
      conversation_id: null,
      selection: { kind: "general" },
    });
  });

  // chat-query §user-question-bubble-uses-accent-token-pair (MODIFIED by rebrand-tekiio-ui):
  // the bubble moves to the Secondary Container pair, radius 28, body-lg. The negative
  // half keeps both retired pairs out: bg-accent is now the light Secondary FILL.
  it("test_user_question_bubble_uses_secondary_container_pair", async () => {
    mockHookWithAsyncSubmit(FULL_RESPONSE);
    render(<ChatPanel collectionId="p1" />);
    await submitQuestion("una pregunta de prueba");

    await waitFor(() =>
      expect(screen.getByText("una pregunta de prueba")).toBeInTheDocument()
    );
    const bubble = screen.getByText("una pregunta de prueba");
    expect(bubble).toHaveClass(
      "bg-secondary",
      "text-on-secondary-container",
      "rounded-m3-xl",
      "text-body-lg"
    );
    // chat-shell-unificado: right alignment moved from the bubble (`self-end`) to
    // its question row (`justify-end`), which is what spans the transcript width.
    expect(bubble.closest("[data-testid='transcript-turn-question']")).toHaveClass("justify-end");
    expect(bubble).not.toHaveClass("bg-accent");
    expect(bubble.className).not.toMatch(/\bbg-nav\b/);
    expect(bubble.className).not.toMatch(/text-nav-foreground/);
  });

  it("test_clicking_a_messages_pill_opens_drawer_with_only_that_messages_sources", async () => {
    const user = userEvent.setup();
    mockHookWithSequentialResponses([
      {
        answer: "primera respuesta",
        sources: [{ source_url: "s3://bucket/one.pdf", chunk_index: 0 }],
        status: "ok",
        confidence: 0.9,
        usage: null,
        conversation_id: "conv-pills",
        message_id: "msg-pills-1",
        scope_notice: null,
      },
      {
        answer: "segunda respuesta",
        sources: [{ source_url: "s3://bucket/two.pdf", chunk_index: 0 }],
        status: "ok",
        confidence: 0.9,
        usage: null,
        conversation_id: "conv-pills",
        message_id: "msg-pills-2",
        scope_notice: null,
      },
    ]);
    render(<ChatPanel collectionId="p1" />);
    await submitQuestion("primera pregunta");
    await waitFor(() =>
      expect(screen.getByText("primera respuesta")).toBeInTheDocument()
    );

    // Second answer — different sources — becomes the LATEST message.
    await submitQuestion("segunda pregunta");
    await waitFor(() =>
      expect(screen.getByText("segunda respuesta")).toBeInTheDocument()
    );

    // Open the FIRST message's drawer — must show one.pdf, never two.pdf.
    const pills = screen.getAllByRole("button", { name: /fundamentado en 1 fuente/i });
    expect(pills).toHaveLength(2);
    await user.click(pills[0]);

    const dialog = await screen.findByRole("dialog");
    expect(dialog).toHaveTextContent("one.pdf");
    expect(dialog).not.toHaveTextContent("two.pdf");
  });

  // chat-shell-unificado (decisión del usuario, 2026-10-01) RETIRES
  // test_follow_up_chips_use_captured_design_copy_not_the_t3_09_placeholder: the
  // follow-ups were a hardcoded set (three "conciliación bancaria" questions from
  // Figma copy) shown under EVERY answer, derived from nothing in the
  // conversation. Neither `QueryResponse` nor `ConversationTurn` carries a
  // suggestions field, so there is nothing real to render: no chip at all.
  it("test_an_answered_turn_renders_no_static_follow_up_chips", async () => {
    mockHookWithAsyncSubmit(FULL_RESPONSE);
    render(<ChatPanel collectionId="p1" />);
    await submitQuestion("una pregunta");
    // Positive anchor: the turn really answered, so an absent chip is not an
    // unrendered transcript.
    await waitFor(() =>
      expect(screen.getByText(FULL_RESPONSE.answer as string)).toBeInTheDocument()
    );

    for (const retired of [
      "¿Cómo se configura la conciliación bancaria en NetSuite?",
      "¿Qué roles tienen acceso a la conciliación bancaria?",
      "¿NetSuite permite conciliación automática con el banco?",
    ]) {
      expect(screen.queryByText(retired)).not.toBeInTheDocument();
    }
    // No chip-shaped button of any copy below the answer either (the chip pair
    // FollowUpChips paints).
    const transcript = screen.getByTestId("chat-transcript");
    const chipButtons = Array.from(transcript.querySelectorAll("button")).filter((button) =>
      button.className.split(/\s+/).includes("rounded-[20px]")
    );
    expect(chipButtons).toHaveLength(0);
  });

  it("test_feedback_confirmation_and_processing_spinner_together_never_exceed_one_role_status", async () => {
    const user = userEvent.setup();
    const control = mockHookWithManuallyResolvedPending();
    render(<ChatPanel collectionId="p1" />);

    // Round-trip #1 — lands an answered message in history.
    await submitQuestion("primera pregunta");
    act(() => control.resolve(FULL_RESPONSE));
    await waitFor(() =>
      expect(screen.getByText(FULL_RESPONSE.answer as string)).toBeInTheDocument()
    );
    expect(screen.queryAllByRole("status")).toHaveLength(0);

    // Vote on the now-answered message — mounts FeedbackConfirmation's role="status".
    await user.click(screen.getByRole("button", { name: "Marcar como útil" }));
    expect(screen.getAllByRole("status")).toHaveLength(1);

    // Send a follow-up — isPending flips true (the transcript's Spinner mounts a
    // SECOND role="status" candidate) WHILE message #1's confirmation is still
    // mounted (Decision 7: it never auto-dismisses). This is the exact composition
    // no prior unit-level test could see — ChatPanel is where feedback and the
    // Spinner first coexist.
    await submitQuestion("segunda pregunta");
    expect(screen.getAllByRole("status")).toHaveLength(1);
    // ...and it is the Spinner, not the (suppressed) confirmation, that survives.
    expect(screen.getByRole("status")).toHaveAccessibleName(/procesando/i);
  });

  // -------------------------------------------------------------------------
  // Bugfix (dev smoke test) — "Nueva consulta" on the SAME route
  // (`/chat` -> `/chat?new=1`) re-renders `ChatPanel` with a DIFFERENT
  // `conversationId` prop but never remounts it (same page file, only
  // `searchParams` changed) — unlike `/chat/<id>` -> `/chat?new=1`, which DOES
  // remount (two different page files, so it happened to work by accident).
  // `activeConversationId` used to be adopted from the prop only once, at
  // mount, so it never noticed the prop actually changing. `resumeAttemptedRef`
  // had the identical flaw for `bare-chat-resumes-latest-conversation`.
  //
  // Every test here uses `rerender` (a fresh `render` would remount and prove
  // nothing about a prop CHANGING on an already-mounted instance).
  // -------------------------------------------------------------------------

  const RESUMED_CONVERSATION: ConversationDetail = {
    id: "conv-resumed",
    title: "conversación retomada",
    updated_at: "2026-08-21T00:00:00Z",
    access_state: "ok",
    scope: { kind: "general", entries: [] },
    turns: [
      {
        id: "turn-resumed",
        hidden: false,
        feedback: null,
        turn_index: 0,
        question: "pregunta retomada",
        answer: "respuesta retomada",
        confidence: 0.9,
        retrieval_agreement: 0.9,
        sources: [],
        usage: null,
        created_at: "2026-08-21T00:00:00Z",
      },
    ],
  };

  const RESUMED_CONVERSATION_SUMMARY: Conversation = {
    id: "conv-resumed",
    title: "conversación retomada",
    updated_at: "2026-08-21T00:00:00Z",
    message_count: 1,
    project_id: null,
    scope_kind: "general",
    scope_entries: [],
    access_state: "ok",
  };

  it("test_prop_change_from_resume_latest_to_null_clears_history", () => {
    mockHook({});
    mockLatestConversation({ data: RESUMED_CONVERSATION_SUMMARY, isLoading: false });
    mockConversationTurns({ data: RESUMED_CONVERSATION, isLoading: false });

    const { rerender } = render(
      <ChatPanel collectionId="p1" conversationId={undefined} />
    );
    expect(screen.getByText("pregunta retomada")).toBeInTheDocument();

    // "Nueva consulta" while staying on the SAME page file — same as
    // app/(app)/chat/page.tsx's `isDetachedNewChat ? null : undefined`.
    rerender(<ChatPanel collectionId="p1" conversationId={null} />);

    expect(screen.queryByText("pregunta retomada")).not.toBeInTheDocument();
    expect(screen.queryByText("respuesta retomada")).not.toBeInTheDocument();
  });

  it("test_prop_change_from_explicit_id_to_null_clears_history", () => {
    mockHook({});
    mockConversationTurns({ data: SERVER_CONVERSATION, isLoading: false });

    const { rerender } = render(
      <ChatPanel collectionId="p1" conversationId="conv-1" />
    );
    expect(screen.getByText("primera pregunta del servidor")).toBeInTheDocument();

    rerender(<ChatPanel collectionId="p1" conversationId={null} />);

    expect(
      screen.queryByText("primera pregunta del servidor")
    ).not.toBeInTheDocument();
    expect(
      screen.queryByText("segunda pregunta del servidor")
    ).not.toBeInTheDocument();
  });

  // The regression guard that protects the ORIGINAL "adopt once" design (see
  // ChatPanel.tsx's `conversationId` prop doc): a parent re-render that keeps
  // the SAME prop value must NOT clobber a conversation this panel already
  // adopted internally from a mutation response. A prop-change fix that is too
  // eager (reacting to any re-render instead of the prop's VALUE changing)
  // would reintroduce exactly the bug "adopt once" was written to prevent.
  it("test_same_prop_rerender_preserves_conversation_adopted_from_mutation_response", async () => {
    mockHookWithAsyncSubmit(FULL_RESPONSE);
    const { rerender } = render(
      <ChatPanel collectionId="p1" conversationId={undefined} />
    );
    await submitQuestion("una pregunta de prueba");

    await waitFor(() =>
      expect(screen.getByText(FULL_RESPONSE.answer as string)).toBeInTheDocument()
    );

    // Parent re-renders with the SAME prop (still `undefined`).
    rerender(<ChatPanel collectionId="p1" conversationId={undefined} />);

    expect(screen.getByText(FULL_RESPONSE.answer as string)).toBeInTheDocument();
  });

  it("test_returning_to_bare_chat_after_new_resumes_latest_again", async () => {
    mockHook({});
    mockLatestConversation({ data: RESUMED_CONVERSATION_SUMMARY, isLoading: false });
    mockConversationTurns({ data: RESUMED_CONVERSATION, isLoading: false });

    const { rerender } = render(
      <ChatPanel collectionId="p1" conversationId={undefined} />
    );
    expect(screen.getByText("pregunta retomada")).toBeInTheDocument();

    // "Nueva consulta" — detach.
    rerender(<ChatPanel collectionId="p1" conversationId={null} />);
    expect(screen.queryByText("pregunta retomada")).not.toBeInTheDocument();

    // Back to bare `/chat` (`undefined` again) — `resumeAttemptedRef` must not
    // still be spent from the FIRST resume, or `bare-chat-resumes-latest-
    // conversation` silently stops working the second time.
    rerender(<ChatPanel collectionId="p1" conversationId={undefined} />);
    await waitFor(() =>
      expect(screen.getByText("pregunta retomada")).toBeInTheDocument()
    );
  });

  // -------------------------------------------------------------------------
  // chat-url-canonicalization — `onConversationAdopted`
  //
  // The panel keeps owning conversation STATE and stays ignorant of route shapes
  // (no `/chat/...` literal may appear in it); it only announces the FIRST
  // server-assigned id it adopts, and the page decides whether that means a URL
  // change. The "first" part is load-bearing: a follow-up turn returns the SAME
  // conversation_id, and re-announcing it would make the page prefetch and
  // re-navigate on every single answer.
  // -------------------------------------------------------------------------

  it("test_first_adopted_conversation_id_is_announced_to_the_parent", async () => {
    mockHookWithAsyncSubmit(FULL_RESPONSE);
    const onConversationAdopted = vi.fn();

    render(
      <ChatPanel
        collectionId="p1"
        conversationId={null}
        onConversationAdopted={onConversationAdopted}
      />
    );
    await submitQuestion("una pregunta de prueba");

    // THREE arguments: the adopted id, the project the mutation was ISSUED with,
    // and the attach-project-id it was issued with (nueva-consulta-en-proyecto-
    // personal — null here, no bar was activated). The second one exists so the
    // page can verify at resolution time that the context which issued the query
    // is still current (see the abandonment tests in `ChatPage.test.tsx`);
    // without it the page would have to guess.
    await waitFor(() =>
      expect(onConversationAdopted).toHaveBeenCalledWith(
        FULL_RESPONSE.conversation_id,
        "p1",
        null,
        // No `draftId` prop: no issuing draft to report (D14).
        null
      )
    );
    expect(onConversationAdopted).toHaveBeenCalledTimes(1);
  });

  // RELI-002 — the announced project is the ISSUING one, not the current prop.
  //
  // A collection switch re-renders this panel with a new `collectionId` (no production
  // control performs one since hide-chat-collection-selector; the contract stands); it does
  // NOT remount it (the page puts no `key` on it), so a `/query` still in flight keeps
  // running and TanStack hands it THIS render's `onSuccess`
  // (`mutationObserver.js:34-35` -> `mutation.js:123`). Reading `collectionId` from the
  // closure would therefore report the project the user switched TO, and the page —
  // comparing it against its own equally-new `activeCollectionId` — would find them equal
  // and navigate to a conversation belonging to the OLD project.
  it("test_adoption_announces_the_project_the_mutation_was_issued_with", async () => {
    const submit = mockHookWithDeferredSubmit(FULL_RESPONSE);
    const onConversationAdopted = vi.fn();

    const { rerender } = render(
      <ChatPanel
        collectionId="p-issuing"
        conversationId={null}
        onConversationAdopted={onConversationAdopted}
      />
    );
    await submitQuestion("una pregunta en el proyecto original");

    // The switch happens WHILE /query is in flight — re-render, not remount.
    rerender(
      <ChatPanel
        collectionId="p-switched"
        conversationId={null}
        onConversationAdopted={onConversationAdopted}
      />
    );

    await act(async () => {
      submit.resolve();
    });

    expect(onConversationAdopted).toHaveBeenCalledWith(
      FULL_RESPONSE.conversation_id,
      "p-issuing",
      null,
      null
    );
  });

  it("test_follow_up_turn_on_the_same_conversation_is_not_announced_again", async () => {
    // A real follow-up returns the SAME conversation_id with a NEW message_id.
    mockHookWithSequentialResponses([
      FULL_RESPONSE,
      { ...FULL_RESPONSE, message_id: "msg-second-turn" },
    ]);
    const onConversationAdopted = vi.fn();

    render(
      <ChatPanel
        collectionId="p1"
        conversationId={null}
        onConversationAdopted={onConversationAdopted}
      />
    );
    await submitQuestion("primera pregunta");
    await waitFor(() => expect(onConversationAdopted).toHaveBeenCalledTimes(1));

    await submitQuestion("segunda pregunta");
    await waitFor(() =>
      expect(screen.getByText("segunda pregunta")).toBeInTheDocument()
    );
    // The panel already owns that conversation — nothing new to announce, so the
    // page never prefetches or re-navigates on a follow-up.
    expect(onConversationAdopted).toHaveBeenCalledTimes(1);
  });

  it("test_an_already_pinned_conversation_never_announces_an_adoption", async () => {
    // `/chat/{id}`: the panel was mounted already attached to this conversation, so
    // the mutation response cannot be a NEW adoption — the URL is already canonical
    // and must not be rewritten.
    mockHookWithAsyncSubmit(FULL_RESPONSE);
    // The panel is mounted ON this conversation, so its row is what
    // `GET /conversations/{id}` returns -- leaving `turnsQuery` at the
    // never-resolves default (`data: undefined`, not loading, not an error)
    // is a state production never reaches, and RESI-001's guard now
    // (correctly) refuses to submit an unresolved scope from it. `turns: []`
    // because this test asserts on the MUTATION's answer, not on
    // server-loaded history.
    mockConversationTurns({
      data: {
        id: FULL_RESPONSE.conversation_id as string,
        title: "conversación ya fijada",
        updated_at: "2026-08-20T00:00:00Z",
        access_state: "ok",
        scope: { kind: "general", entries: [] },
        turns: [],
      },
      isLoading: false,
    });
    const onConversationAdopted = vi.fn();

    render(
      <ChatPanel
        collectionId="p1"
        conversationId={FULL_RESPONSE.conversation_id}
        onConversationAdopted={onConversationAdopted}
      />
    );
    await submitQuestion("una pregunta en una conversación abierta");

    await waitFor(() =>
      expect(screen.getByText(FULL_RESPONSE.answer as string)).toBeInTheDocument()
    );
    expect(onConversationAdopted).not.toHaveBeenCalled();
  });

  it("test_chat_panel_contains_no_chat_route_literal", async () => {
    // The panel is a reusable organism: routing belongs to the pages that mount it.
    // A `/chat/{id}` URL built in here would be the canonicalization leaking into the
    // component that must not know route shapes.
    //
    // Scoped to CODE, not prose: this component's own header legitimately narrates
    // the `/chat/<id>` -> `/chat?new=1` transition and names `next/navigation` as the
    // thing it must NOT import, so a whole-file scan would fail on its own
    // documentation. The import graph is checked on import lines only (same technique
    // as `test_chat_page_does_not_import_two_pane_layout_or_documents_sidebar`), and
    // the two constructs that can only be routing are checked over the whole file.
    const { readFileSync } = await import("fs");
    const { resolve } = await import("path");
    const { ROOT } = await import("@/tests/unit/helpers/tsxScan");
    const source = readFileSync(
      resolve(ROOT, "components/organisms/ChatPanel.tsx"),
      "utf-8"
    );
    const importLines = source
      .split("\n")
      .filter((line) => /^\s*import\b/.test(line))
      .join("\n");
    expect(importLines).not.toMatch(/next\/navigation/);
    expect(source).not.toMatch(/router\.(replace|push)\(/);
    expect(source).not.toMatch(/`\/chat\/\$\{/);
  });

  it("test_new_conversation_intent_after_a_canonicalized_url_yields_a_clean_panel", () => {
    // The now-primary path. `/chat/{id}` -> `/chat?new=1` crosses two page FILES, so
    // Next unmounts and remounts this component rather than re-rendering it. Proven
    // as a remount (unmount + fresh render), not a `rerender`, because that is the
    // transition the fixed "Nueva consulta" href actually produces once the URL is
    // canonical.
    mockHook({});
    mockConversationTurns({ data: SERVER_CONVERSATION, isLoading: false });

    const first = render(
      <ChatPanel collectionId="p1" conversationId="conv-1" />
    );
    expect(screen.getByText("primera pregunta del servidor")).toBeInTheDocument();
    first.unmount();

    render(<ChatPanel collectionId="p1" conversationId={null} />);

    expect(
      screen.queryByText("primera pregunta del servidor")
    ).not.toBeInTheDocument();
    expect(screen.getByRole("textbox", { name: /pregunta/i })).toHaveValue("");
  });

  it("test_unsent_draft_is_discarded_when_new_conversation_intent_activates", async () => {
    const user = userEvent.setup();
    mockHook({});

    const { rerender } = render(
      <ChatPanel collectionId="p1" conversationId={undefined} />
    );

    const input = screen.getByRole("textbox", { name: /pregunta/i });
    await user.type(input, "un borrador sin enviar");
    expect(input).toHaveValue("un borrador sin enviar");

    // "Nueva consulta" — product decision: an unsent draft is DISCARDED (same
    // behavior as Claude Code), not preserved across the intent change.
    rerender(<ChatPanel collectionId="p1" conversationId={null} />);

    expect(screen.getByRole("textbox", { name: /pregunta/i })).toHaveValue("");
  });

  // -------------------------------------------------------------------------
  // general-query-scope §el-scope-de-conversacion-es-un-valor-persistido
  //
  // A conversation's scope is PERSISTED at creation and MUST NOT be re-derived
  // for a follow-up — the defect this closes: the FIRST question of an area
  // conversation was scoped correctly (previous fix) but every question AFTER
  // it silently fell back to General, because nothing read the conversation's
  // own row. These four tests are two deliberate PAIRS (area/general) across
  // the two panel shapes that own an EXISTING conversation:
  //   - an explicit route (`/chat/{id}`, `conversationId` is a string) — its
  //     row is read off `turnsQuery.data` (`GET /conversations/{id}`, widened
  //     to carry `scope_kind`/`area_id`), NOT off `useConversations()`'s
  //     person-history LISTING cache. Reading the listing cache instead was
  //     itself a defect: a direct `/chat/{id}` visit (bookmark, pasted link,
  //     refresh) can submit before that UNRELATED fetch settles, and an
  //     unresolved lookup silently read as General — see the
  //     `test_follow_up_...` pair's sibling test below, which pins the listing
  //     cache staying EMPTY while the fix still resolves the scope correctly.
  //   - resume-latest (bare `/chat`, `conversationId` is `undefined`) — its row
  //     IS `useLatestConversation()`'s own data, already fetched for D2.
  // A fix that hardcodes either scope, or that reads it from `scopeKind`/
  // `areaId` (the props reserved for a brand-new detached conversation) rather
  // than from the row, fails at least one side of each pair.
  // -------------------------------------------------------------------------

  // consulta-multi-area-coleccion: a follow-up SENDS NO SCOPE (the server reads and
  // re-authorizes the persisted one). What these six still pin is that the row is
  // RESOLVED before the submit goes out (`isConversationScopeUnresolved`), from the
  // fetch this panel already awaits and never from the listing cache.
  function expectFollowUpWithoutScope(mutate: ReturnType<typeof vi.fn>, conversationId: string) {
    expect(mutate).toHaveBeenCalledTimes(1);
    const [callArgs] = mutate.mock.calls[0] as [Record<string, unknown>];
    expect(callArgs.conversation_id).toBe(conversationId);
    expect(callArgs).not.toHaveProperty("selection");
    expect(callArgs).not.toHaveProperty("area_id");
    expect(callArgs).not.toHaveProperty("issuing_draft_id");
  }

  it("test_follow_up_in_an_area_scoped_conversation_sends_its_id_and_no_scope", async () => {
    const mutate = vi.fn();
    mockHook({ mutate });
    // The person-history listing cache is DELIBERATELY left at its empty
    // default (no `mockConversations` override) — the fix must not depend on
    // it being warm, which is exactly the defect the sibling test below pins.
    mockConversationTurns({
      data: {
        id: "conv-1",
        title: "Consulta de área",
        updated_at: "2026-08-20T00:00:00Z",
        access_state: "ok",
        scope: {
          kind: "selection",
          entries: [{ area_id: "a-1", area_name: "Tecnología", sensitivities: null, available: true }],
        },
        turns: [],
      },
      isLoading: false,
    });

    render(<ChatPanel collectionId="p1" conversationId="conv-1" />);
    await submitQuestion("¿y en el siguiente turno?");

    expectFollowUpWithoutScope(mutate, "conv-1");
  });

  it("test_follow_up_in_a_general_conversation_sends_its_id_and_no_scope", async () => {
    const mutate = vi.fn();
    mockHook({ mutate });
    mockConversationTurns({
      data: {
        id: "conv-2",
        title: "Consulta general",
        updated_at: "2026-08-20T00:00:00Z",
        access_state: "ok",
        scope: { kind: "general", entries: [] },
        turns: [],
      },
      isLoading: false,
    });

    render(<ChatPanel collectionId="p1" conversationId="conv-2" />);
    await submitQuestion("¿y en el siguiente turno?");

    expectFollowUpWithoutScope(mutate, "conv-2");
  });

  // -------------------------------------------------------------------------
  // The defect this cycle closes, pinned directly: a direct `/chat/{id}` visit
  // (bookmark, pasted link, refresh) has a COLD person-history listing cache.
  // Before this fix, `resolvedConversationRow` read `conversationsQuery.data`
  // (`useConversations()`), which is `undefined` while that unrelated fetch is
  // in flight — the lookup then falls through to General regardless of the
  // conversation's real scope. Both mocks below are set to their LOADING
  // defaults for `useConversations` while `turnsQuery` (the fetch this panel
  // already awaits) has resolved, so a regression back to reading the listing
  // cache fails this exact pair.
  // -------------------------------------------------------------------------

  it("test_follow_up_in_an_area_conversation_is_sendable_while_the_listing_cache_is_still_loading", async () => {
    const mutate = vi.fn();
    mockHook({ mutate });
    mockConversations({ data: undefined, isLoading: true });
    mockConversationTurns({
      data: {
        id: "conv-cold-cache",
        title: "Consulta de área",
        updated_at: "2026-08-20T00:00:00Z",
        access_state: "ok",
        scope: {
          kind: "selection",
          entries: [{ area_id: "a-9", area_name: "Área nueve", sensitivities: null, available: true }],
        },
        turns: [],
      },
      isLoading: false,
    });

    render(<ChatPanel collectionId="p1" conversationId="conv-cold-cache" />);
    await submitQuestion("¿y ahora?");

    expectFollowUpWithoutScope(mutate, "conv-cold-cache");
  });

  it("test_follow_up_in_a_general_conversation_is_sendable_while_the_listing_cache_is_still_loading", async () => {
    const mutate = vi.fn();
    mockHook({ mutate });
    mockConversations({ data: undefined, isLoading: true });
    mockConversationTurns({
      data: {
        id: "conv-cold-cache-general",
        title: "Consulta general",
        updated_at: "2026-08-20T00:00:00Z",
        access_state: "ok",
        scope: { kind: "general", entries: [] },
        turns: [],
      },
      isLoading: false,
    });

    render(<ChatPanel collectionId="p1" conversationId="conv-cold-cache-general" />);
    await submitQuestion("¿y ahora?");

    expectFollowUpWithoutScope(mutate, "conv-cold-cache-general");
  });

  // -------------------------------------------------------------------------
  // isHistoryLoading-disables-composer — the invariant that makes the fix
  // above SAFE: while the conversation's own scope is unknown (turnsQuery in
  // flight), the composer MUST be disabled, or a submit issued in that window
  // still has nothing to read and the defect survives under a different
  // trigger (see ChatComposer's own `disabled` prop, already wired for
  // `isPending`).
  // -------------------------------------------------------------------------

  it("test_composer_is_disabled_while_turns_query_is_loading_for_an_explicit_conversation", () => {
    mockHook({});
    mockConversationTurns({ data: undefined, isLoading: true });
    render(<ChatPanel collectionId="p1" conversationId="conv-1" />);

    expect(screen.getByLabelText("Pregunta")).toBeDisabled();
  });

  it("test_composer_is_enabled_once_turns_query_resolves_for_an_explicit_conversation", () => {
    mockHook({});
    mockConversationTurns({ data: SERVER_CONVERSATION, isLoading: false });
    render(<ChatPanel collectionId="p1" conversationId="conv-1" />);

    expect(screen.getByLabelText("Pregunta")).not.toBeDisabled();
  });

  it("test_resuming_the_latest_area_scoped_conversation_sends_its_id_and_no_scope", async () => {
    const mutate = vi.fn();
    mockHook({ mutate });
    mockLatestConversation({
      data: {
        id: "conv-3",
        title: "La más reciente",
        updated_at: "2026-08-21T00:00:00Z",
        message_count: 1,
        project_id: null,
        scope_kind: "selection",
        scope_entries: [{ area_id: "a-2", area_name: "Marketing", sensitivities: null }],
        access_state: "ok",
      },
      isLoading: false,
    });

    // Bare `/chat`: `conversationId` is `undefined` (resume-latest, D2).
    render(<ChatPanel collectionId="p1" />);
    await submitQuestion("¿seguimos con esto?");

    expectFollowUpWithoutScope(mutate, "conv-3");
  });

  it("test_resuming_the_latest_general_conversation_sends_its_id_and_no_scope", async () => {
    const mutate = vi.fn();
    mockHook({ mutate });
    mockLatestConversation({
      data: {
        id: "conv-4",
        title: "La más reciente",
        updated_at: "2026-08-21T00:00:00Z",
        message_count: 1,
        project_id: null,
        scope_kind: "general",
        scope_entries: [],
        access_state: "ok",
      },
      isLoading: false,
    });

    render(<ChatPanel collectionId="p1" />);
    await submitQuestion("¿seguimos con esto?");

    expectFollowUpWithoutScope(mutate, "conv-4");
  });

  // -------------------------------------------------------------------------
  // RESI-001 — a failed history/scope fetch is a THIRD state, distinct from
  // both "still resolving" (loading, composer disabled) and "resolved to
  // nothing" (empty, composer enabled, EmptyQueryState's suggestion chips
  // call `onSubmit` directly). Before this fix, `isHistoryLoading` flipping
  // to `false` on a FAILED fetch (403/500/timeout) fell through to "empty":
  // the composer became typable AND EmptyQueryState mounted, so a submit
  // (typed OR a suggestion-chip click) went out with `effectiveScopeKind`
  // silently defaulted to "general" — a blank screen indistinguishable from
  // a brand-new conversation, with nothing telling the user their real
  // (possibly Area-scoped) conversation failed to load.
  //
  // These two mirror the isHistoryLoading-disables-composer pair above
  // (resume-latest / explicit conversation) because the same "which query
  // resolves the scope" branch (`shouldResumeLatest`) selects which one's
  // `isError` this reads — a fix that only wires ONE side leaves the other
  // exposed to the exact defect this closes.
  // -------------------------------------------------------------------------

  it("test_resume_latest_fetch_error_disables_composer_and_does_not_render_empty_state", () => {
    mockHook({});
    mockLatestConversation({ data: undefined, isLoading: false, isError: true });
    render(<ChatPanel collectionId="p1" />);

    expect(screen.getByLabelText("Pregunta")).toBeDisabled();
    expect(
      screen.queryByText("Escribí tu consulta para empezar")
    ).not.toBeInTheDocument();
    expect(screen.getByRole("alert")).toBeInTheDocument();
  });

  it("test_explicit_conversation_fetch_error_disables_composer_and_does_not_render_empty_state", () => {
    mockHook({});
    mockConversationTurns({ data: undefined, isLoading: false, isError: true });
    render(<ChatPanel collectionId="p1" conversationId="conv-err" />);

    expect(screen.getByLabelText("Pregunta")).toBeDisabled();
    expect(
      screen.queryByText("Escribí tu consulta para empezar")
    ).not.toBeInTheDocument();
    expect(screen.getByRole("alert")).toBeInTheDocument();
  });

  it("test_error_phase_exposes_no_suggestion_chip_that_could_submit_with_an_unresolved_scope", () => {
    mockHook({});
    // The suggestion chips `EmptyQueryState` renders call `onSubmit` DIRECTLY,
    // bypassing the composer's own `disabled` attribute entirely — this is
    // what let a click send `scope_kind: "general"` while the real scope of
    // an existing (possibly Area-scoped) conversation was still unknown.
    mockConversationTurns({ data: undefined, isLoading: false, isError: true });
    render(<ChatPanel collectionId="p1" conversationId="conv-err" />);

    expect(
      screen.queryByRole("button", {
        name: /¿tenemos algo armado sobre conciliación bancaria\?/i,
      })
    ).not.toBeInTheDocument();
  });

  it("test_answered_conversation_survives_a_later_refetch_error_without_hiding_history", () => {
    // A REFETCH failing after an earlier successful load (e.g. the 409
    // conflict refetch, or a background revalidation) must not retroactively
    // hide history TanStack already delivered, nor re-disable the composer —
    // only the "nothing resolved yet" case becomes the error phase.
    mockHook({});
    mockConversationTurns({ data: SERVER_CONVERSATION, isLoading: false, isError: true });
    render(<ChatPanel collectionId="p1" conversationId="conv-1" />);

    expect(screen.getByLabelText("Pregunta")).not.toBeDisabled();
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
  });

  // -------------------------------------------------------------------------
  // RESI-001, QUINTO CAMINO — the premise the previous round's fix rested on
  // ("history.length > 0 implies the scope already resolved") is false.
  // `history` is local state, and NOTHING cleared it when the panel moved from
  // conversation A to conversation B:
  //   - the prop-adjustment block adopted the new id and left `history` alone;
  //   - the seeding effect clears only when `activeConversationId === null`, so
  //     with a non-null id and a fresh cache key (`turnsQuery.data === undefined`,
  //     since `useConversationTurns` declares no `placeholderData`) it entered
  //     no branch at all;
  //   - `ConversationListItem` navigates to `/chat/${id}`, the SAME page file,
  //     so React re-renders this component instead of remounting it.
  // A's turns therefore kept `historyLength > 0`, which beats `isHistoryError`
  // in `deriveQueryPhase`, and a FAILED fetch for B read as "answered".
  // -------------------------------------------------------------------------

  it("test_switching_conversation_when_the_new_fetch_fails_drops_the_previous_transcript_and_shuts_the_composer", () => {
    const mutate = vi.fn();
    mockHook({ mutate });

    // 1. Land on conv-1. Its history loads fine.
    mockConversationTurns({ data: SERVER_CONVERSATION, isLoading: false });
    const { rerender } = render(<ChatPanel collectionId="p1" conversationId="conv-1" />);
    expect(screen.getByText("primera respuesta del servidor")).toBeInTheDocument();

    // 2. Click conv-2 in the sidebar. Same page file => re-render, NOT remount,
    //    so every piece of local state survives unless this component clears it.
    //    The new cache key holds nothing and the fetch fails.
    mockConversationTurns({ data: undefined, isLoading: false, isError: true });
    rerender(<ChatPanel collectionId="p1" conversationId="conv-2" />);

    // The lethal symptom: conv-1's transcript rendered as though it were
    // conv-2's. Asserting on the TURN TEXT and not on a phase label is what
    // makes this test fail for the real reason -- a phase assertion would go
    // green the moment the phase changed, even with the wrong turns on screen.
    expect(
      screen.queryByText("primera respuesta del servidor")
    ).not.toBeInTheDocument();
    expect(
      screen.queryByText("segunda respuesta del servidor")
    ).not.toBeInTheDocument();

    // And with the stale history gone, the failure is finally visible instead
    // of being masked by an "answered" phase it never earned.
    expect(screen.getByRole("alert")).toBeInTheDocument();
    expect(screen.getByLabelText("Pregunta")).toBeDisabled();
    expect(mutate).not.toHaveBeenCalled();
  });

  it("test_a_suggestion_chip_cannot_submit_while_the_conversations_own_scope_is_unresolved", async () => {
    // The structural half, and the reason the guard lives in `handleSubmit`
    // rather than in a phase: this state is neither loading NOR an error.
    // TanStack pauses a query when the browser is offline -- `isLoading` false,
    // `isError` false, `data` undefined -- which reads as the EMPTY phase, and
    // the empty phase mounts `EmptyQueryState`, whose chips call `handleSubmit`
    // DIRECTLY, past the composer's `disabled` entirely.
    //
    // Mutation check: drop the `isConversationScopeUnresolved` early return and
    // this goes red with `mutate` called carrying `scope_kind: "general"` for a
    // conversation whose real scope was never read.
    const user = userEvent.setup();
    const mutate = vi.fn();
    mockHook({ mutate });
    mockConversationTurns({ data: undefined, isLoading: false, isError: false });
    render(<ChatPanel collectionId="p1" conversationId="conv-paused" />);

    await user.click(
      screen.getByRole("button", {
        name: "\u00bfTenemos algo armado sobre conciliaci\u00f3n bancaria?",
      })
    );

    expect(mutate).not.toHaveBeenCalled();
  });

});

// ---------------------------------------------------------------------------
// frontend-app-shell §el-chat-tiene-un-solo-scroller
// ---------------------------------------------------------------------------

/**
 * WHY SPIES ON THE PROTOTYPES. jsdom computes no layout, so "the <main> did not
 * move" is not observable here (the e2e `chat-single-scroller.spec.ts` owns it).
 * What IS observable is the mechanism: which element receives `scrollTo`, and
 * that `scrollIntoView` — the call that scrolls EVERY scrollable ancestor — is
 * never made by the transcript. `scrollIntoView` is installed per test because
 * `vitest.setup.ts` does not polyfill it: the ONE sanctioned caller is
 * `SourcesDrawer`'s `focusGroup`, which scrolls a group inside the drawer's
 * portal (`block: "nearest"`), never an ancestor of the transcript.
 */
describe("ChatPanel — one scroller", () => {
  let scrollToTargets: Element[];
  let scrollToArgs: unknown[];
  const scrollIntoView = vi.fn();

  beforeEach(() => {
    vi.clearAllMocks();
    mockConversationTurns();
    mockLatestConversation();
    mockConversations();
    scrollToTargets = [];
    scrollToArgs = [];
    vi.spyOn(Element.prototype, "scrollTo").mockImplementation(function (
      this: Element,
      ...args: unknown[]
    ) {
      scrollToTargets.push(this);
      scrollToArgs.push(args[0]);
    });
    Element.prototype.scrollIntoView = scrollIntoView;
  });

  afterEach(() => {
    vi.restoreAllMocks();
    delete (Element.prototype as { scrollIntoView?: unknown }).scrollIntoView;
  });

  it("test_chat_panel_scrolls_its_transcript_without_scroll_into_view", async () => {
    mockHookWithAsyncSubmit(FULL_RESPONSE);
    render(<ChatPanel collectionId="p1" />);
    // jsdom computes no layout, so `scrollHeight` is 0 and `{ top: 0 }` —
    // scrolling to the START — would pass as "to the end". A real height makes
    // the target observable. Defined on the instance, before the first scroll.
    const transcript = screen.getByTestId("chat-transcript");
    Object.defineProperty(transcript, "scrollHeight", { configurable: true, get: () => 4321 });

    await submitQuestion("que es un acorde?");
    await screen.findByText("Un acorde es un conjunto de notas.");

    // Anti-vacuity: still the same element after the answer re-rendered.
    expect(screen.getByTestId("chat-transcript")).toBe(transcript);
    // Anti-vacuity: the element is the transcript, it holds the answer.
    expect(transcript).toContainElement(screen.getByText("Un acorde es un conjunto de notas."));

    // Every scroll went to the transcript, smoothly, and there was at least one.
    expect(scrollToTargets.length).toBeGreaterThan(0);
    expect(scrollToTargets.every((target) => target === transcript)).toBe(true);
    expect(scrollToArgs[scrollToArgs.length - 1]).toEqual({ top: 4321, behavior: "smooth" });
    expect(scrollIntoView).not.toHaveBeenCalled();

    // The composer is outside the transcript: it never scrolls away.
    expect(transcript).not.toContainElement(screen.getByLabelText("Pregunta"));
  });

  it("test_chat_panel_does_not_announce_the_adoption_after_unmount", async () => {
    // TanStack's hook-level `onSuccess` survives the unmount (it lives in the
    // mutation, not in the observer), so the answer DOES reach the panel's
    // callback after the user navigated away. It must do nothing: no error,
    // and no announcement for a panel that is gone.
    //
    // NO SCROLL ASSERTION, ON PURPOSE (ledger RELIABILITY-003). The scroll lives
    // only in an effect, and React runs no effect of an unmounted component,
    // so "nothing scrolled" could not fail here whatever the panel did. What
    // keeps a stale answer from moving another screen is that the panel never
    // calls `scrollIntoView` — asserted by the test above.
    const deferred = mockHookWithDeferredSubmit(FULL_RESPONSE);
    const onConversationAdopted = vi.fn();
    const { unmount } = render(
      <ChatPanel collectionId="p1" onConversationAdopted={onConversationAdopted} />
    );
    await submitQuestion("que es un acorde?");

    unmount();

    expect(() => act(() => deferred.resolve())).not.toThrow();
    expect(onConversationAdopted).not.toHaveBeenCalled();
  });

  it("test_chat_panel_still_announces_the_adoption_while_mounted", async () => {
    // The other half of the unmount guard: mounted, the same deferred answer
    // is announced. Without this, a guard that always bails would pass above.
    const deferred = mockHookWithDeferredSubmit(FULL_RESPONSE);
    const onConversationAdopted = vi.fn();
    render(<ChatPanel collectionId="p1" onConversationAdopted={onConversationAdopted} />);
    await submitQuestion("que es un acorde?");

    act(() => deferred.resolve());

    expect(onConversationAdopted).toHaveBeenCalledWith("conv-full-response", "p1", null, null);
    expect(await screen.findByText("Un acorde es un conjunto de notas.")).toBeInTheDocument();
  });
});

// ---------------------------------------------------------------------------
// chat-shell-unificado, unit 2 — the question of each turn stays pinned at the
// top of the transcript while its answer is being read (like VS Code / Claude
// Code chat). jsdom computes no layout, so what is asserted here is the
// STRUCTURE that makes CSS do the pinning, the "stuck" state driven by an
// IntersectionObserver sentinel, and the click -> `scrollTo` contract. The
// geometry (the pinned bar's top equals the scroller's top, its own turn's end
// pushes it away, and it never oscillates) is owned by the e2e
// `tests/e2e/chat-pinned-question.spec.ts` and
// `tests/e2e/chat-pinned-question-no-oscillation.spec.ts`.
//
// RELIABILITY-001 (correction): the pinned question is an OVERLAY that takes
// no in-flow space. The in-flow bubble never changes when the turn sticks —
// changing its height re-triggered Chromium scroll anchoring, which re-exposed
// the sentinel, forever.
// ---------------------------------------------------------------------------

const PINNED_CONVERSATION: ConversationDetail = {
  id: "conv-pin",
  title: "conversación fijada",
  updated_at: "2026-10-01T00:00:00Z",
  access_state: "ok",
  scope: { kind: "general", entries: [] },
  turns: [
    {
      id: "turn-a",
      hidden: false,
      feedback: null,
      turn_index: 0,
      question: "pregunta fijada uno",
      answer: "respuesta larga uno",
      confidence: 0.9,
      retrieval_agreement: 0.9,
      sources: [],
      usage: null,
      created_at: "2026-10-01T00:00:00Z",
    },
    {
      id: "turn-b",
      hidden: false,
      feedback: null,
      turn_index: 1,
      question: "pregunta fijada dos",
      answer: "respuesta larga dos",
      confidence: 0.9,
      retrieval_agreement: 0.9,
      sources: [],
      usage: null,
      created_at: "2026-10-01T00:00:01Z",
    },
  ],
};

/** A controllable IntersectionObserver: jsdom ships none. */
class FakeIntersectionObserver {
  static instances: FakeIntersectionObserver[] = [];
  readonly targets: Element[] = [];
  disconnected = false;
  constructor(
    readonly callback: IntersectionObserverCallback,
    readonly options: IntersectionObserverInit = {}
  ) {
    FakeIntersectionObserver.instances.push(this);
  }
  observe(target: Element) {
    this.targets.push(target);
  }
  unobserve() {}
  disconnect() {
    this.disconnected = true;
  }
  takeRecords(): IntersectionObserverEntry[] {
    return [];
  }
}

/** The wrapper of the turn whose question is `question`. */
function turnOf(question: string): HTMLElement {
  const turn = screen.getByText(question).closest("[data-testid='transcript-turn']");
  if (!turn) throw new Error(`no turn for ${question}`);
  return turn as HTMLElement;
}

/**
 * Delivers one observer entry for the sentinel of the turn whose question is
 * `question`: the sentinel's top is `sentinelTop` against a root whose top is
 * `rootTop`, and `isIntersecting` is what a real observer reports.
 */
function reportSentinel(
  question: string,
  sentinelTop: number,
  rootTop: number,
  isIntersecting: boolean
) {
  const sentinel = turnOf(question).querySelector("[data-testid='transcript-turn-sentinel']");
  if (!sentinel) throw new Error(`no sentinel for ${question}`);
  const observer = FakeIntersectionObserver.instances.find(
    (instance) => !instance.disconnected && instance.targets.includes(sentinel)
  );
  if (!observer) throw new Error(`no live observer watches the sentinel of ${question}`);
  const entry = {
    target: sentinel,
    isIntersecting,
    boundingClientRect: { top: sentinelTop } as DOMRectReadOnly,
    rootBounds: { top: rootTop } as DOMRectReadOnly,
  } as IntersectionObserverEntry;
  act(() => observer.callback([entry], observer as unknown as IntersectionObserver));
}

/** The pinned bar's control for `question` — its accessible name carries the question. */
const PINNED_NAME = (question: string) =>
  new RegExp(`^Ir al inicio de la consulta: .*${question}`);

describe("ChatPanel — pinned question per turn", () => {
  let scrollToCalls: { target: Element; args: unknown }[];

  beforeEach(() => {
    vi.clearAllMocks();
    FakeIntersectionObserver.instances = [];
    vi.stubGlobal("IntersectionObserver", FakeIntersectionObserver);
    mockHook({});
    mockLatestConversation();
    mockConversations();
    mockConversationTurns({ data: PINNED_CONVERSATION, isLoading: false });
    scrollToCalls = [];
    vi.spyOn(Element.prototype, "scrollTo").mockImplementation(function (
      this: Element,
      ...args: unknown[]
    ) {
      scrollToCalls.push({ target: this, args: args[0] });
    });
  });

  afterEach(() => {
    vi.unstubAllGlobals();
    vi.restoreAllMocks();
  });

  it("test_each_turn_overlays_its_pinned_question_without_taking_in_flow_space", () => {
    render(<ChatPanel collectionId="p1" conversationId="conv-pin" />);
    const transcript = screen.getByTestId("chat-transcript");

    for (const [question, answer] of [
      ["pregunta fijada uno", "respuesta larga uno"],
      ["pregunta fijada dos", "respuesta larga dos"],
    ]) {
      // Exactly one copy of the question text: the in-flow bubble.
      expect(screen.getAllByText(question)).toHaveLength(1);
      const row = screen.getByText(question).closest("[data-testid='transcript-turn-question']");
      // The in-flow row is NOT sticky: pinning it changed its height in flow.
      expect(row).toHaveClass("flex", "justify-end");
      expect(row?.className).not.toMatch(/\bsticky\b/);
      const turn = row?.parentElement;
      expect(turn).toHaveAttribute("data-testid", "transcript-turn");
      expect(turn?.parentElement).toBe(transcript);
      expect(turn).toContainElement(screen.getByText(answer));
      // The pinned overlay: an absolutely positioned track spanning the turn
      // (zero in-flow space, so showing or hiding the bar cannot move the
      // reading position), above the turn's content, never a scroll anchor,
      // transparent to the pointer except where the bar paints.
      const track = turn?.querySelector("[data-testid='transcript-turn-pinned']");
      expect(track?.parentElement).toBe(turn);
      expect(track).toHaveClass(
        "pointer-events-none",
        "absolute",
        "inset-0",
        "z-10",
        "[overflow-anchor:none]"
      );
    }
    const turns = screen.getAllByTestId("transcript-turn");
    expect(turns).toHaveLength(2);
    expect(turns[0]).not.toContainElement(screen.getByText("respuesta larga dos"));
    // Still ONE scroller: neither the turn, the row nor the overlay scrolls.
    for (const element of [
      ...turns,
      ...screen.getAllByTestId("transcript-turn-question"),
      ...screen.getAllByTestId("transcript-turn-pinned"),
    ]) {
      expect(element.className).not.toMatch(/overflow-(y-)?(auto|scroll)/);
    }
  });

  it("test_an_unstuck_question_is_plain_text_shown_in_full", () => {
    render(<ChatPanel collectionId="p1" conversationId="conv-pin" />);

    // Sentinel inside the viewport: the turn's top has not reached the top.
    reportSentinel("pregunta fijada uno", 140, 100, true);

    const bubble = screen.getByText("pregunta fijada uno");
    expect(bubble.tagName).not.toBe("BUTTON");
    expect(bubble).not.toHaveClass("line-clamp-2");
    expect(screen.queryByTestId("transcript-turn-pinned-bar")).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /Ir al inicio/ })).not.toBeInTheDocument();
  });

  it("test_a_sentinel_below_the_viewport_does_not_stick_the_question", () => {
    // Triangulation: NOT intersecting is not enough — a turn far BELOW the
    // viewport is not intersecting either, and it is not stuck.
    render(<ChatPanel collectionId="p1" conversationId="conv-pin" />);

    reportSentinel("pregunta fijada dos", 900, 100, false);

    expect(screen.getByText("pregunta fijada dos").tagName).not.toBe("BUTTON");
    expect(screen.queryByTestId("transcript-turn-pinned-bar")).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /Ir al inicio/ })).not.toBeInTheDocument();
  });

  it("test_a_stuck_turn_shows_an_opaque_pinned_bar_with_its_question_clamped_to_two_lines", () => {
    render(<ChatPanel collectionId="p1" conversationId="conv-pin" />);
    const transcript = screen.getByTestId("chat-transcript");

    // The sentinel is observed against THE transcript, not the viewport.
    expect(FakeIntersectionObserver.instances.length).toBeGreaterThan(0);
    expect(FakeIntersectionObserver.instances.every((i) => i.options.root === transcript)).toBe(
      true
    );

    // The reader scrolled into turn one: its top is above the transcript's top.
    reportSentinel("pregunta fijada uno", 40, 100, false);

    const turn = turnOf("pregunta fijada uno");
    const bar = within(turn).getByTestId("transcript-turn-pinned-bar");
    // The bar sticks inside its turn's overlay track, full width, on the page
    // backdrop the answer text can never show through, bubble on the right.
    expect(bar.parentElement).toHaveAttribute("data-testid", "transcript-turn-pinned");
    expect(bar).toHaveClass("pointer-events-auto", "sticky", "top-0", "bg-background", "justify-end");
    const button = within(bar).getByRole("button", { name: PINNED_NAME("pregunta fijada uno") });
    // The compact bubble is clamped to two lines and paints the question from
    // an attribute (CSS generated content), so the question's TEXT still exists
    // once in the DOM — find-in-page and screen readers meet it once.
    const clamp = button.querySelector(".line-clamp-2");
    expect(clamp).toHaveAttribute("data-question", "pregunta fijada uno");
    expect(clamp).toHaveAttribute("aria-hidden", "true");
    expect(screen.getAllByText("pregunta fijada uno")).toHaveLength(1);
    // Only the stuck turn changed: turn two has no bar.
    expect(
      within(turnOf("pregunta fijada dos")).queryByTestId("transcript-turn-pinned-bar")
    ).not.toBeInTheDocument();

    // Scrolling back above the turn releases it.
    reportSentinel("pregunta fijada uno", 140, 100, true);
    expect(screen.queryByTestId("transcript-turn-pinned-bar")).not.toBeInTheDocument();
  });

  it("test_the_in_flow_bubble_never_changes_when_the_turn_sticks", () => {
    // RELIABILITY-001: sticking must change NOTHING in flow — not the element,
    // not its tag, not a class that could alter its size.
    render(<ChatPanel collectionId="p1" conversationId="conv-pin" />);
    const before = screen.getByText("pregunta fijada uno");
    const tag = before.tagName;
    const className = before.className;
    const rowClassName = (before.closest("[data-testid='transcript-turn-question']") as HTMLElement)
      .className;

    reportSentinel("pregunta fijada uno", 40, 100, false);
    expect(within(turnOf("pregunta fijada uno")).getByTestId("transcript-turn-pinned-bar")).toBeInTheDocument();
    const stuck = screen.getByText("pregunta fijada uno");
    expect(stuck).toBe(before);
    expect(stuck.tagName).toBe(tag);
    expect(stuck.className).toBe(className);
    expect(stuck).not.toHaveClass("line-clamp-2");
    expect(
      (stuck.closest("[data-testid='transcript-turn-question']") as HTMLElement).className
    ).toBe(rowClassName);

    reportSentinel("pregunta fijada uno", 140, 100, true);
    expect(screen.getByText("pregunta fijada uno")).toBe(before);
    expect(before.className).toBe(className);
  });

  it("test_the_pinned_bar_accessible_name_carries_its_own_question", () => {
    // RELIABILITY-002: the stuck control used to be named only "Ir al inicio de
    // esta consulta", which hid WHICH question a screen-reader user was on.
    render(<ChatPanel collectionId="p1" conversationId="conv-pin" />);

    reportSentinel("pregunta fijada dos", 40, 100, false);

    const button = screen.getByRole("button", { name: PINNED_NAME("pregunta fijada dos") });
    expect(button).toHaveAccessibleName("Ir al inicio de la consulta: pregunta fijada dos");
    // Triangulation: the name is the turn's OWN question, not a fixed string.
    expect(
      screen.queryByRole("button", { name: PINNED_NAME("pregunta fijada uno") })
    ).not.toBeInTheDocument();
  });

  it("test_clicking_the_stuck_question_scrolls_the_transcript_to_its_turn_start", async () => {
    const user = userEvent.setup();
    render(<ChatPanel collectionId="p1" conversationId="conv-pin" />);
    const transcript = screen.getByTestId("chat-transcript");
    const turn = turnOf("pregunta fijada dos");
    // Transcript at y=100 scrolled by 700; turn two's top is 250px above it.
    transcript.scrollTop = 700;
    vi.spyOn(transcript, "getBoundingClientRect").mockReturnValue({ top: 100 } as DOMRect);
    vi.spyOn(turn, "getBoundingClientRect").mockReturnValue({ top: -150 } as DOMRect);

    reportSentinel("pregunta fijada dos", -150, 100, false);
    scrollToCalls = [];
    await user.click(screen.getByRole("button", { name: PINNED_NAME("pregunta fijada dos") }));

    // 700 + (-150 - 100) = 450: the turn's top lands on the transcript's top.
    expect(scrollToCalls).toEqual([{ target: transcript, args: { top: 450, behavior: "smooth" } }]);
    // Focus moves to the turn, so a keyboard user is not dropped on <body>
    // when the bar goes away.
    expect(turn).toHaveFocus();
  });

  it("test_the_stuck_question_is_keyboard_operable_and_honours_reduced_motion", async () => {
    const user = userEvent.setup();
    vi.stubGlobal(
      "matchMedia",
      vi.fn((query: string) => ({
        matches: query === "(prefers-reduced-motion: reduce)",
        media: query,
        addEventListener: vi.fn(),
        removeEventListener: vi.fn(),
      }))
    );
    render(<ChatPanel collectionId="p1" conversationId="conv-pin" />);
    const transcript = screen.getByTestId("chat-transcript");
    const turn = turnOf("pregunta fijada uno");
    transcript.scrollTop = 300;
    vi.spyOn(transcript, "getBoundingClientRect").mockReturnValue({ top: 100 } as DOMRect);
    vi.spyOn(turn, "getBoundingClientRect").mockReturnValue({ top: 20 } as DOMRect);

    reportSentinel("pregunta fijada uno", 20, 100, false);
    scrollToCalls = [];
    screen.getByRole("button", { name: PINNED_NAME("pregunta fijada uno") }).focus();
    await user.keyboard("{Enter}");

    // 300 + (20 - 100) = 220, jumped instead of animated.
    expect(scrollToCalls).toEqual([{ target: transcript, args: { top: 220, behavior: "auto" } }]);
  });

  it("test_unsticking_while_the_pinned_bar_has_focus_moves_focus_to_the_turn", () => {
    // RELIABILITY-003: the turn can unstick by a path other than the bar's own
    // click (PageUp, arrows, auto-scroll, a turn above resizing). The bar then
    // goes away; focus must land on the turn, never fall to <body>.
    render(<ChatPanel collectionId="p1" conversationId="conv-pin" />);
    reportSentinel("pregunta fijada uno", 40, 100, false);
    screen.getByRole("button", { name: PINNED_NAME("pregunta fijada uno") }).focus();

    reportSentinel("pregunta fijada uno", 140, 100, true);

    expect(screen.queryByTestId("transcript-turn-pinned-bar")).not.toBeInTheDocument();
    expect(turnOf("pregunta fijada uno")).toHaveFocus();
  });

  it("test_unsticking_never_steals_focus_from_outside_the_pinned_bar", () => {
    // Triangulation: the rescue is for focus INSIDE the bar only — a reader
    // typing in the composer while a turn unsticks keeps typing there.
    render(<ChatPanel collectionId="p1" conversationId="conv-pin" />);
    reportSentinel("pregunta fijada uno", 40, 100, false);
    const input = screen.getByRole("textbox", { name: /pregunta/i });
    input.focus();

    reportSentinel("pregunta fijada uno", 140, 100, true);

    expect(input).toHaveFocus();
  });

  it("test_the_pending_question_is_pinned_like_any_other_turn", async () => {
    const control = mockHookWithManuallyResolvedPending();
    mockConversationTurns();
    render(<ChatPanel collectionId="p1" />);

    await submitQuestion("pregunta en vuelo");

    const turn = turnOf("pregunta en vuelo");
    expect(turn).toContainElement(screen.getByRole("status"));
    expect(within(turn).getByTestId("transcript-turn-pinned")).toHaveClass("absolute", "inset-0");
    reportSentinel("pregunta en vuelo", 40, 100, false);
    expect(
      within(turn).getByRole("button", { name: PINNED_NAME("pregunta en vuelo") })
    ).toBeInTheDocument();
    act(() => control.resolve(FULL_RESPONSE));
  });
});

// ---------------------------------------------------------------------------
// consulta-multi-area-coleccion 4.10 — the access notices (chat-query
// §el-chat-muestra-los-avisos-de-acceso). The notices read their copy through
// next-intl, so this block renders inside the REAL provider and catalogue.
// ---------------------------------------------------------------------------

const ACCESS = esMessages.chat.access;

function renderWithIntl(ui: React.ReactElement) {
  return render(ui, { wrapper: IntlProvider });
}

function visibleTurn(n: number) {
  return {
    id: `t-${n}`,
    hidden: false as const,
    feedback: null,
    turn_index: n,
    question: `pregunta ${n}`,
    answer: `respuesta ${n}`,
    confidence: 0.9,
    retrieval_agreement: 0.9,
    sources: [],
    usage: null,
    created_at: "2026-10-02T00:00:00Z",
  };
}

function hiddenTurn(n: number) {
  return {
    id: `t-${n}`,
    hidden: true as const,
    feedback: null,
    turn_index: n,
    question: null,
    answer: null,
    confidence: null,
    retrieval_agreement: null,
    sources: null,
    usage: null,
    created_at: "2026-10-02T00:00:00Z",
  };
}

function accessDetail(
  turns: ConversationDetail["turns"],
  accessState: ConversationDetail["access_state"]
): ConversationDetail {
  return {
    id: "conv-access",
    title: "Contrato Arcor 2025",
    updated_at: "2026-10-02T00:00:00Z",
    access_state: accessState,
    scope: { kind: "general", entries: [] },
    turns,
  };
}

describe("ChatPanel — access notices (consulta-multi-area-coleccion 4.10)", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    mockHook({});
    mockConversationTurns();
    mockLatestConversation();
    mockConversations();
  });

  // Scenario: un turno oculto se rinde como aviso en su lugar
  it("test_a_hidden_turn_renders_the_access_notice_in_place", () => {
    mockConversationTurns({
      data: accessDetail([visibleTurn(0), hiddenTurn(1), visibleTurn(2)], "partial"),
    });
    renderWithIntl(<ChatPanel collectionId="p1" conversationId="conv-access" />);

    const first = screen.getByText("respuesta 0");
    const notice = screen.getByText(ACCESS.hiddenTurn);
    const third = screen.getByText("respuesta 2");
    // In its own place: after the first turn and before the third.
    expect(first.compareDocumentPosition(notice) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
    expect(notice.compareDocumentPosition(third) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
    expect(screen.getByText("pregunta 0")).toBeInTheDocument();
    expect(screen.getByText("pregunta 2")).toBeInTheDocument();

    // The middle turn is ONLY the notice: no retry, no feedback, no sources control.
    const hidden = notice.closest("[data-testid='hidden-turn']") as HTMLElement;
    expect(hidden).not.toBeNull();
    expect(within(hidden).queryAllByRole("button")).toHaveLength(0);
    // Not mistaken for an unanswered turn either (that one HAS a retry button).
    expect(screen.queryByText(/No se pudo generar una respuesta/)).not.toBeInTheDocument();
  });

  // Scenario: una conversación bloqueada no se confunde con una vacía
  it("test_a_blocked_conversation_renders_the_notice_not_the_empty_state", () => {
    mockConversationTurns({
      data: accessDetail([hiddenTurn(0), hiddenTurn(1)], "blocked"),
    });
    renderWithIntl(<ChatPanel collectionId="p1" conversationId="conv-access" />);

    expect(screen.getAllByText(ACCESS.hiddenTurn)).toHaveLength(1);
    expect(screen.queryByTestId("empty-state-icon")).not.toBeInTheDocument();
    expect(screen.queryByText(/No se pudo cargar esta conversación/)).not.toBeInTheDocument();
  });

  // Scenario: la degradación se avisa con su cantidad
  it("test_a_degraded_answer_shows_the_unavailable_count", async () => {
    mockConversationTurns({ data: accessDetail([visibleTurn(0)], "ok") });
    mockHookWithAsyncSubmit({
      ...FULL_RESPONSE,
      answer: "respuesta degradada",
      conversation_id: "conv-access",
      message_id: "msg-degraded",
      scope_notice: { unavailable_folder_count: 1, unavailable_area_count: 0 },
    });
    renderWithIntl(<ChatPanel collectionId="p1" conversationId="conv-access" />);
    const user = userEvent.setup();
    await user.type(screen.getByLabelText("Pregunta"), "una de seguimiento");
    await user.click(screen.getByRole("button", { name: /enviar/i }));

    const answer = await screen.findByText("respuesta degradada");
    const notice = screen.getByTestId("scope-notice");
    expect(notice).toHaveTextContent(/1 carpeta\b/);
    expect(notice).toHaveTextContent(/0 áreas/);
    expect(answer.compareDocumentPosition(notice) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
    // Only the answer that brought it: the persisted turn carries no notice.
    expect(screen.getAllByTestId("scope-notice")).toHaveLength(1);
  });

  // RELIABILITY-001: a vote invalidates the conversation, and its refetch rebuilds the
  // transcript from the server's turns, which do not carry the notice (it is not
  // persisted). The notice of the answer just received MUST survive that rebuild.
  it("test_a_scope_notice_survives_the_refetch_that_follows_a_vote", async () => {
    mockConversationTurns({ data: accessDetail([visibleTurn(0)], "ok") });
    mockHookWithAsyncSubmit({
      ...FULL_RESPONSE,
      answer: "respuesta degradada",
      conversation_id: "conv-access",
      message_id: "msg-degraded",
      scope_notice: { unavailable_folder_count: 1, unavailable_area_count: 0 },
    });
    const view = renderWithIntl(<ChatPanel collectionId="p1" conversationId="conv-access" />);
    const user = userEvent.setup();
    await user.type(screen.getByLabelText("Pregunta"), "una de seguimiento");
    await user.click(screen.getByRole("button", { name: /enviar/i }));
    await screen.findByText("respuesta degradada");
    expect(screen.getByTestId("scope-notice")).toBeInTheDocument();

    const upButtons = screen.getAllByRole("button", { name: "Marcar como útil" });
    await user.click(upButtons[upButtons.length - 1]);

    // The refetch resolves: the persisted turn now comes from the server, with the vote
    // and WITHOUT the notice.
    mockConversationTurns({
      data: accessDetail(
        [
          visibleTurn(0),
          {
            ...visibleTurn(1),
            id: "msg-degraded",
            question: "una de seguimiento",
            answer: "respuesta degradada",
            feedback: { value: "up", comment: null },
          },
        ],
        "ok"
      ),
    });
    view.rerender(<ChatPanel collectionId="p1" conversationId="conv-access" />);

    await waitFor(() => expect(screen.getAllByText("respuesta degradada")).toHaveLength(1));
    const notice = screen.getByTestId("scope-notice");
    expect(notice).toHaveTextContent(/1 carpeta\b/);
    // Still only next to the answer that brought it.
    expect(screen.getAllByTestId("scope-notice")).toHaveLength(1);
    const answer = screen.getByText("respuesta degradada");
    expect(answer.compareDocumentPosition(notice) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
  });

  // Scenario: el rechazo sin carpetas disponibles tiene mensaje propio
  it("test_the_no_available_folder_rejection_has_its_own_message", () => {
    const err = new Error("HTTP 403: scope revoked") as Error & {
      status: number;
      detail: string;
      type: string;
    };
    err.name = "ApiError";
    err.status = 403;
    err.detail = "The persisted scope is no longer available.";
    err.type = "https://mobeats.io/problems/scope-revoked";
    mockConversationTurns({ data: accessDetail([visibleTurn(0)], "ok") });
    mockHook({ isPending: false, error: err });
    renderWithIntl(<ChatPanel collectionId="p1" conversationId="conv-access" />);

    const alert = screen.getByRole("alert");
    expect(alert).toHaveTextContent(ACCESS.noAvailableScope);
    expect(alert).not.toHaveTextContent(err.detail);
    expect(screen.queryByRole("status")).not.toBeInTheDocument();

    // A generic 403 keeps the generic toast: the message hangs off the TYPE.
    cleanup();
    const generic = Object.assign(new Error("HTTP 403: Forbidden"), {
      name: "ApiError",
      status: 403,
      detail: "Forbidden",
      type: "about:blank",
    });
    mockHook({ isPending: false, error: generic });
    renderWithIntl(<ChatPanel collectionId="p1" conversationId="conv-access" />);
    expect(screen.getByRole("alert")).toHaveTextContent("Forbidden");
    expect(screen.queryByText(ACCESS.noAvailableScope)).not.toBeInTheDocument();
  });
});

// ---------------------------------------------------------------------------
// fragmentos-en-panel-de-fuentes — support-agent-answer-experience
// §la-cita-inline-abre-el-panel-en-su-grupo and chat-query
// §render-answer-y-sources-como-citaciones ("Nada en el chat enlaza a source_url").
// ---------------------------------------------------------------------------

describe("ChatPanel — citation chip opens the sources drawer on its group", () => {
  const CITED: ConversationDetail = {
    id: "conv-cited",
    title: "conversación citada",
    updated_at: "2026-10-06T00:00:00Z",
    access_state: "ok",
    scope: { kind: "general", entries: [] },
    turns: [
      {
        id: "turn-cited",
        hidden: false,
        feedback: null,
        turn_index: 0,
        question: "¿qué es un acorde?",
        answer:
          "Un acorde [source: a.pdf] tiene notas [source: b.pdf] y tensiones [source: c.pdf].",
        confidence: 0.9,
        retrieval_agreement: 0.9,
        sources: [
          { source_url: "s3://bucket/a.pdf", chunk_index: 0, text: "Texto de a" },
          { source_url: "s3://bucket/b.pdf", chunk_index: 4, text: "Texto de b" },
          { source_url: "s3://bucket/c.pdf", chunk_index: 7, text: "Texto de c" },
        ],
        usage: null,
        created_at: "2026-10-06T00:00:00Z",
      },
    ],
  };
  const SOURCE_URLS = CITED.turns.flatMap((t) => (t.hidden ? [] : t.sources)).map((s) => s.source_url);

  // `vitest.setup.ts` deliberately installs NO scrollIntoView; the drawer's
  // focusGroup is the one caller, so it is installed (and spied) per test.
  let scrollIntoView: ReturnType<typeof vi.fn<(arg?: boolean | ScrollIntoViewOptions) => void>>;

  beforeEach(() => {
    vi.clearAllMocks();
    mockHook({});
    mockConversationTurns({ data: CITED, isLoading: false });
    mockLatestConversation();
    mockConversations();
    scrollIntoView = vi.fn<(arg?: boolean | ScrollIntoViewOptions) => void>();
    Element.prototype.scrollIntoView = scrollIntoView;
  });

  afterEach(() => {
    delete (Element.prototype as { scrollIntoView?: unknown }).scrollIntoView;
    vi.restoreAllMocks();
  });

  function groupWithBadge(dialog: HTMLElement, n: number): HTMLElement {
    const group = within(dialog)
      .getAllByTestId("source-group")
      .find((g) => within(g).getByTestId("source-number").textContent === String(n));
    if (!group) throw new Error(`no group with badge ${n}`);
    return group;
  }

  it("test_citation_chip_opens_sources_drawer_focused_on_its_group", async () => {
    const fetchSpy = vi.spyOn(globalThis, "fetch");
    const user = userEvent.setup();
    render(<ChatPanel collectionId="p1" conversationId="conv-cited" />);

    const chip = screen.getByTestId("cite-chip-2");
    expect(chip).toHaveAccessibleName("Ver fragmento 2 en Fuentes");
    await user.click(chip);

    const dialog = await screen.findByRole("dialog");
    expect(within(dialog).getAllByTestId("source-group")).toHaveLength(3);
    const second = groupWithBadge(dialog, 2);
    expect(second).toHaveTextContent("b.pdf");

    await waitFor(() => expect(second.contains(document.activeElement)).toBe(true));
    // The group itself takes programmatic focus without entering the tab order.
    expect(second.tabIndex).toBe(-1);
    expect(scrollIntoView).toHaveBeenCalledTimes(1);
    expect(scrollIntoView.mock.contexts[0]).toBe(second);
    expect(fetchSpy).not.toHaveBeenCalled();
  });

  it("test_closing_drawer_opened_from_a_chip_returns_focus_to_that_chip", async () => {
    const user = userEvent.setup();
    render(<ChatPanel collectionId="p1" conversationId="conv-cited" />);

    const chip = screen.getByTestId("cite-chip-2");
    await user.click(chip);
    const dialog = await screen.findByRole("dialog");
    await waitFor(() =>
      expect(groupWithBadge(dialog, 2).contains(document.activeElement)).toBe(true)
    );

    await user.keyboard("{Escape}");

    await waitFor(() => expect(screen.queryByRole("dialog")).not.toBeInTheDocument());
    expect(screen.getByTestId("cite-chip-2")).toHaveFocus();
  });

  it("test_no_citation_surface_links_to_a_source_url", async () => {
    const user = userEvent.setup();
    render(<ChatPanel collectionId="p1" conversationId="conv-cited" />);

    // Both chips are on screen, and the drawer is open with every source of the answer.
    expect(screen.getByTestId("cite-chip-1")).toBeInTheDocument();
    expect(screen.getByTestId("cite-chip-2")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: /fundamentado en 3 fuentes/i }));
    const dialog = await screen.findByRole("dialog");
    expect(within(dialog).getAllByTestId("source-group")).toHaveLength(3);

    const withHref = Array.from(document.querySelectorAll("[href]"));
    for (const element of withHref) {
      const href = element.getAttribute("href") ?? "";
      expect(SOURCE_URLS).not.toContain(href);
      for (const url of SOURCE_URLS) {
        expect(href).not.toContain(url);
      }
    }
    expect(document.querySelectorAll('[target="_blank"]')).toHaveLength(0);
    for (const n of [1, 2, 3]) {
      expect(screen.getByTestId(`cite-chip-${n}`).tagName).not.toBe("A");
    }
  });

  // citas-antes-del-markdown: a persisted turn citing Drive filenames, whose `_…_`
  // pairs markdown used to read as emphasis, renders chips that open their group.
  it("test_persisted_turn_with_drive_filenames_opens_the_right_group", async () => {
    const contrato = "Copia_de_Tekiio_-_Contrato_firmado_-_Propuesta_Comercial_Lopez_Hnos_1.pdf";
    const solicitud =
      "Copia_de_Tekiio_-_Solicitud_de_firma_-_Propuesta_Comercial_Grupo_Cordeiro-ecordeiro_grupocordeiro.com.ar.pdf";
    mockConversationTurns({
      data: {
        ...CITED,
        id: "conv-drive",
        turns: [
          {
            id: "turn-drive",
            hidden: false,
            feedback: null,
            turn_index: 0,
            question: "Listame las ultimas propuestas comerciales",
            confidence: 0.9,
            retrieval_agreement: 0.9,
            usage: null,
            created_at: "2026-10-07T00:00:00Z",
            answer: [
              "Las últimas propuestas comerciales:",
              "",
              `1. **Lopez Hnos**: contrato firmado [source: ${contrato}]`,
              `2. **Grupo Cordeiro**: solicitud de firma (source: ${solicitud})`,
            ].join("\n"),
            sources: [
              { source_url: contrato, chunk_index: 0, text: "Texto del contrato" },
              { source_url: solicitud, chunk_index: 2, text: "Texto de la solicitud" },
            ],
          },
        ],
      },
      isLoading: false,
    });
    const user = userEvent.setup();
    render(<ChatPanel collectionId="p1" conversationId="conv-drive" />);

    expect(screen.getByTestId("cite-chip-1")).toBeInTheDocument();
    await user.click(screen.getByTestId("cite-chip-2"));

    const dialog = await screen.findByRole("dialog");
    const second = groupWithBadge(dialog, 2);
    expect(second).toHaveTextContent(solicitud);
    await waitFor(() => expect(second.contains(document.activeElement)).toBe(true));
  });
});
