/**
 * ChatPanel.streaming.test.tsx — the panel over the REAL `useQueryKnowledge`, with the
 * stream reader (`streamQuery`) replaced by a fake the test drives event by event.
 *
 * `ChatPanel.test.tsx` mocks the hook wholesale, which is right for its contracts but
 * cannot see what this change is about: the token/abort/mounted wiring between the
 * hook and the panel. Here the hook, TanStack Query and the panel are all real; only
 * the network edge is fake.
 *
 * Spec (chat-query): el-texto-streameado-se-muestra-y-el-final-lo-reemplaza,
 * la-canonicalizacion-ocurre-solo-con-el-evento-final,
 * nueva-consulta-y-desmontaje-abortan-el-stream-en-vuelo,
 * un-corte-del-stream-avisa-y-recarga-sin-navegar,
 * un-evento-error-se-maneja-igual-que-el-error-http-equivalente,
 * post-query-en-este-spec-designa-la-request-de-consulta.
 */

import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { act, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import React from "react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";

vi.mock("@/lib/api/queryStream", async (importOriginal) => {
  const actual = await importOriginal<typeof import("@/lib/api/queryStream")>();
  return { ...actual, streamQuery: vi.fn() };
});
vi.mock("@/lib/api/useConversationTurns", async (importOriginal) => {
  const actual = await importOriginal<typeof import("@/lib/api/useConversationTurns")>();
  return { ...actual, useConversationTurns: vi.fn() };
});
vi.mock("@/lib/api/useLatestConversation");
vi.mock("@/lib/api/useConversations");
// The JSON transport stays real by default; one test makes it time out.
vi.mock("@/lib/api/client", async (importOriginal) => {
  const actual = await importOriginal<typeof import("@/lib/api/client")>();
  return { ...actual, apiClient: vi.fn(actual.apiClient) };
});

import { ApiError, ApiTimeoutError, apiClient } from "@/lib/api/client";
import { authStore } from "@/stores/authStore";
import {
  StreamInterruptedError,
  streamQuery,
  type QueryStreamEvent,
} from "@/lib/api/queryStream";
import { resetStreamingFallbackForTests } from "@/lib/api/useQueryKnowledge";
import { useConversationTurns } from "@/lib/api/useConversationTurns";
import { useLatestConversation } from "@/lib/api/useLatestConversation";
import { useConversations } from "@/lib/api/useConversations";
import { ChatPanel } from "@/components/organisms/ChatPanel";
import { ConversationListItem } from "@/components/molecules/ConversationListItem";
import { chatNavigationIntentStore } from "@/stores/chatNavigationIntentStore";
import { IntlProvider } from "@/tests/unit/helpers/intl";
import type { ConversationDetail, QueryResponse } from "@/types/api";

// ---------------------------------------------------------------------------
// The fake stream
// ---------------------------------------------------------------------------

interface FakeStream {
  emit: (event: QueryStreamEvent) => void;
  delta: (text: string) => void;
  final: (data: QueryResponse) => void;
  error: (status: number, detail: string) => void;
  cut: (conversationId?: string) => void;
  signal: () => AbortSignal;
}

const META = {
  protocol: 1,
  conversation_id: "c-9",
  conversation_created: true,
  scope_notice: null,
  heartbeat_interval_s: 15,
};

/**
 * Queues ONE fake stream for the next `streamQuery` call. Events are pushed through
 * the hook's own `onEvent` — deliberately even AFTER an abort, so the panel's and the
 * hook's own guards are what is tested, not a polite fake that stops by itself.
 */
function queueStream(): FakeStream {
  let onEvent: ((event: QueryStreamEvent) => void) | undefined;
  let signal: AbortSignal | undefined;
  let resolve: ((data: QueryResponse) => void) | undefined;
  let reject: ((error: unknown) => void) | undefined;
  vi.mocked(streamQuery).mockImplementationOnce((_body, options) => {
    onEvent = options.onEvent;
    signal = options.signal;
    return new Promise<QueryResponse>((res, rej) => {
      resolve = res;
      reject = rej;
      options.signal.addEventListener("abort", () =>
        rej(new DOMException("The query stream was aborted", "AbortError"))
      );
    });
  });
  const emit = (event: QueryStreamEvent) => act(() => onEvent?.(event));
  return {
    emit,
    delta: (text) => emit({ event: "delta", data: { text } }),
    final: (data) =>
      act(() => {
        onEvent?.({ event: "final", data });
        resolve?.(data);
      }),
    error: (status, detail) =>
      act(() => {
        const problem = { type: "about:blank", title: "Error", status, detail, instance: "/query/stream" };
        onEvent?.({ event: "error", data: problem });
        reject?.(new ApiError(status, detail, "about:blank", "Error", problem));
      }),
    cut: (conversationId) =>
      act(() => reject?.(new StreamInterruptedError("closed", { conversationId }))),
    signal: () => {
      if (!signal) throw new Error("the stream was never opened");
      return signal;
    },
  };
}

function response(overrides: Partial<QueryResponse> = {}): QueryResponse {
  return {
    answer: "respuesta final",
    sources: [],
    status: "ok",
    confidence: 0.8,
    usage: null,
    conversation_id: "c-9",
    message_id: "m-9",
    scope_notice: null,
    ...overrides,
  };
}

// ---------------------------------------------------------------------------
// Harness
// ---------------------------------------------------------------------------

let queryClient: QueryClient;

function mockTurns(data: ConversationDetail | undefined = undefined) {
  vi.mocked(useConversationTurns).mockReturnValue({
    data,
    isLoading: false,
    isError: false,
    refetch: vi.fn(),
  } as unknown as ReturnType<typeof useConversationTurns>);
}

function renderPanel(props: Partial<React.ComponentProps<typeof ChatPanel>> = {}) {
  const utils = render(
    <QueryClientProvider client={queryClient}>
      <ChatPanel collectionId={null} conversationId={null} {...props} />
    </QueryClientProvider>,
    { wrapper: ({ children }) => <IntlProvider locale="es">{children}</IntlProvider> }
  );
  return utils;
}

async function ask(question: string) {
  const user = userEvent.setup();
  await user.type(screen.getByRole("textbox", { name: /pregunta/i }), question);
  await user.click(screen.getByRole("button", { name: /enviar/i }));
}

beforeEach(() => {
  vi.mocked(streamQuery).mockReset();
  resetStreamingFallbackForTests();
  queryClient = new QueryClient({ defaultOptions: { mutations: { retry: false }, queries: { retry: false } } });
  mockTurns();
  vi.mocked(useLatestConversation).mockReturnValue({
    data: null,
    isLoading: false,
  } as unknown as ReturnType<typeof useLatestConversation>);
  vi.mocked(useConversations).mockReturnValue({
    data: [],
    isLoading: false,
  } as unknown as ReturnType<typeof useConversations>);
});

afterEach(() => {
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
  vi.unstubAllEnvs();
});

// ---------------------------------------------------------------------------
// 5.3 — incremental render
// ---------------------------------------------------------------------------

describe("ChatPanel — streamed answer", () => {
  it("test_a_partial_citation_marker_is_held_back_until_complete", async () => {
    const stream = queueStream();
    renderPanel();
    await ask("¿dónde se configura?");
    stream.emit({ event: "meta", data: META });
    stream.emit({
      event: "sources",
      data: { sources: [{ source_url: "s3://kb/guia.pdf", chunk_index: 0 }] },
    });
    stream.delta("Sí, se configura en el panel [sour");

    expect(screen.getByText(/Sí, se configura en el panel/)).toBeInTheDocument();
    expect(screen.queryByText(/\[sour/)).not.toBeInTheDocument();

    stream.delta("ce: guia.pdf].");
    // Resolved as a chip (the drawer's group 1), never as raw marker text.
    expect(screen.getByRole("button", { name: "Ver fragmento 1 en Fuentes" })).toBeInTheDocument();
    expect(screen.queryByText(/source:/)).not.toBeInTheDocument();
    expect(screen.queryByText(/guia\.pdf\]/)).not.toBeInTheDocument();
  });

  it("test_an_unclosed_bracket_longer_than_the_limit_is_released", async () => {
    const stream = queueStream();
    renderPanel();
    await ask("q");
    stream.emit({ event: "meta", data: META });
    const tail = "x".repeat(301);
    stream.delta(`Antes [${tail}`);
    expect(screen.getByText(new RegExp(`Antes \\[${tail}`))).toBeInTheDocument();
  });

  it("test_final_event_replaces_the_streamed_text", async () => {
    const stream = queueStream();
    renderPanel();
    await ask("q");
    stream.emit({ event: "meta", data: META });
    stream.delta("borra");
    stream.delta("dor");
    expect(screen.getByText("borrador")).toBeInTheDocument();

    stream.final(
      response({
        answer: "respuesta final [source: a.pdf]",
        sources: [{ source_url: "s3://kb/a.pdf", chunk_index: 0 }],
      })
    );

    await waitFor(() => expect(screen.getByText(/respuesta final/)).toBeInTheDocument());
    expect(screen.queryByText("borrador")).not.toBeInTheDocument();
    expect(screen.queryByText(/source: a\.pdf/)).not.toBeInTheDocument();
  });

  it("test_error_event_discards_the_partial_text", async () => {
    const stream = queueStream();
    renderPanel();
    await ask("q");
    stream.emit({ event: "meta", data: META });
    stream.delta("texto parcial");
    expect(screen.getByText("texto parcial")).toBeInTheDocument();

    stream.error(503, "El modelo no está disponible.");

    await waitFor(() =>
      expect(screen.getByRole("alert")).toHaveTextContent("El modelo no está disponible.")
    );
    expect(screen.queryByText("texto parcial")).not.toBeInTheDocument();
  });
});

// ---------------------------------------------------------------------------
// 5.4 — canonicalization, abort, cut, in-band error
// ---------------------------------------------------------------------------

const C1_DETAIL: ConversationDetail = {
  id: "c-1",
  title: "conversación",
  updated_at: "2026-10-09T00:00:00Z",
  access_state: "ok",
  scope: { kind: "general", entries: [] },
  turns: [
    {
      id: "t-1",
      hidden: false,
      feedback: null,
      turn_index: 0,
      question: "pregunta anterior",
      answer: "respuesta anterior",
      confidence: 0.9,
      retrieval_agreement: 0.9,
      sources: [],
      usage: null,
      created_at: "2026-10-09T00:00:00Z",
    },
  ],
};

describe("ChatPanel — stream lifecycle", () => {
  it("test_canonicalization_happens_only_on_the_final_event", async () => {
    const stream = queueStream();
    const onConversationAdopted = vi.fn();
    renderPanel({ onConversationAdopted });
    await ask("¿qué es un acorde?");

    stream.emit({ event: "meta", data: { ...META, conversation_id: "c-9" } });
    stream.delta("Un acorde ");
    stream.delta("es un conjunto");
    // `meta.conversation_id` names the turn, it does NOT authorize navigating:
    // `router.replace` would unmount this panel and kill the stream in flight.
    expect(onConversationAdopted).not.toHaveBeenCalled();

    stream.final(response({ conversation_id: "c-9" }));
    await waitFor(() => expect(onConversationAdopted).toHaveBeenCalledTimes(1));
    expect(onConversationAdopted.mock.calls[0][0]).toBe("c-9");
  });

  it("test_new_query_mid_stream_aborts_and_renders_no_old_tokens", async () => {
    const stream = queueStream();
    const onConversationAdopted = vi.fn();
    // `/chat?new=1` mounts the panel with `key={draftId}`; "+ Nueva consulta" starts a
    // new draft, so the page REMOUNTS it — even when the URL does not change.
    const view = (draftId: string) => (
      <QueryClientProvider client={queryClient}>
        <ChatPanel
          key={draftId}
          collectionId={null}
          conversationId={null}
          draftId={draftId}
          onConversationAdopted={onConversationAdopted}
        />
      </QueryClientProvider>
    );
    const { rerender } = render(view("draft-1"), {
      wrapper: ({ children }) => <IntlProvider locale="es">{children}</IntlProvider>,
    });
    await ask("primera pregunta");
    stream.emit({ event: "meta", data: META });
    stream.delta("Primera parte");
    expect(screen.getByText("Primera parte")).toBeInTheDocument();

    rerender(view("draft-2"));
    expect(stream.signal().aborted).toBe(true);

    stream.delta(" segunda parte");
    stream.final(response({ answer: "el turno del final" }));

    expect(screen.queryByText(/Primera parte/)).not.toBeInTheDocument();
    expect(screen.queryByText(/segunda parte/)).not.toBeInTheDocument();
    expect(screen.queryByText("el turno del final")).not.toBeInTheDocument();
    expect(screen.queryByText("primera pregunta")).not.toBeInTheDocument();
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
    expect(onConversationAdopted).not.toHaveBeenCalled();
  });

  it("test_unmount_aborts_the_stream_and_drops_late_events", async () => {
    const consoleError = vi.spyOn(console, "error");
    mockTurns(C1_DETAIL);
    const stream = queueStream();
    const { unmount } = renderPanel({ conversationId: "c-1" });
    await ask("una repregunta");
    stream.emit({ event: "meta", data: { ...META, conversation_id: "c-1" } });
    stream.delta("parcial");

    unmount();
    expect(stream.signal().aborted).toBe(true);
    stream.delta(" tardío");
    stream.final(response({ conversation_id: "c-1" }));
    await act(async () => {});

    expect(screen.queryByText(/tardío/)).not.toBeInTheDocument();
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
    expect(consoleError).not.toHaveBeenCalled();
  });

  it("test_switching_conversation_mid_stream_aborts_it", async () => {
    mockTurns(C1_DETAIL);
    const stream = queueStream();
    const { rerender } = renderPanel({ conversationId: "c-1" });
    await ask("una repregunta");
    stream.emit({ event: "meta", data: { ...META, conversation_id: "c-1" } });
    stream.delta("de la conversación uno");

    // `/chat/c-1` -> `/chat/c-2` is the same page file: the panel re-renders with a
    // new prop instead of remounting, and the stream of c-1 must stop with it.
    mockTurns({ ...C1_DETAIL, id: "c-2", turns: [] });
    rerender(
      <QueryClientProvider client={queryClient}>
        <ChatPanel collectionId={null} conversationId="c-2" />
      </QueryClientProvider>
    );
    expect(stream.signal().aborted).toBe(true);
    stream.delta(" y más");
    expect(screen.queryByText(/de la conversación uno/)).not.toBeInTheDocument();
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
  });

  it("test_sidebar_to_the_conversation_in_flight_aborts_and_resets", async () => {
    mockTurns(C1_DETAIL);
    const stream = queueStream();
    renderPanel({ conversationId: "c-1" });
    await ask("una repregunta");
    stream.emit({ event: "meta", data: { ...META, conversation_id: "c-1" } });
    stream.delta("respuesta en curso");

    // The sidebar link to the conversation already on screen: no route change, so
    // the intent is the only signal (chat-query
    // §nueva-consulta-y-desmontaje-abortan-el-stream-en-vuelo).
    act(() => chatNavigationIntentStore.getState().reopen("c-1"));

    expect(stream.signal().aborted).toBe(true);
    expect(screen.queryByText(/respuesta en curso/)).not.toBeInTheDocument();
    expect(screen.queryByText("una repregunta")).not.toBeInTheDocument();
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
    expect(screen.getByRole("textbox", { name: /pregunta/i })).not.toBeDisabled();
  });

  it("test_reopening_another_conversation_does_not_abort_the_stream", async () => {
    mockTurns(C1_DETAIL);
    const stream = queueStream();
    renderPanel({ conversationId: "c-1" });
    await ask("una repregunta");
    stream.emit({ event: "meta", data: { ...META, conversation_id: "c-1" } });

    act(() => chatNavigationIntentStore.getState().reopen("c-otra"));
    expect(stream.signal().aborted).toBe(false);
  });

  it("test_stream_cut_invalidates_and_warns_without_navigating_or_retrying", async () => {
    mockTurns(C1_DETAIL);
    const invalidate = vi.spyOn(queryClient, "invalidateQueries");
    const onConversationAdopted = vi.fn();
    const stream = queueStream();
    renderPanel({ conversationId: "c-1", onConversationAdopted });
    await ask("una repregunta");
    stream.emit({ event: "meta", data: { ...META, conversation_id: "c-1" } });
    stream.delta("uno ");
    stream.delta("dos");

    stream.cut();

    await waitFor(() =>
      expect(screen.getByRole("alert")).toHaveTextContent(/se sigue generando/i)
    );
    expect(screen.queryByText("uno dos")).not.toBeInTheDocument();
    expect(invalidate).toHaveBeenCalledWith(expect.objectContaining({ queryKey: ["conversations"] }));
    expect(invalidate).toHaveBeenCalledWith(
      expect.objectContaining({ queryKey: ["conversation", "c-1"] })
    );
    expect(onConversationAdopted).not.toHaveBeenCalled();
    expect(streamQuery).toHaveBeenCalledTimes(1);
  });

  // RESILIENCE-001: the REAL reader over a body whose `read()` rejects mid-answer, the
  // way a dropped connection does — not a prebuilt `StreamInterruptedError`. The server
  // keeps generating and persists the turn, so the panel MUST give the cut contract, not
  // a retryable "connection error" (a retry duplicates the turn).
  it("test_a_network_drop_mid_body_warns_refreshes_and_never_retries", async () => {
    const actual = await vi.importActual<typeof import("@/lib/api/queryStream")>(
      "@/lib/api/queryStream"
    );
    vi.mocked(streamQuery).mockImplementationOnce(actual.streamQuery);
    authStore.setState({ accessToken: "tok-1", status: "authed", claims: null });
    const encoder = new TextEncoder();
    const frames = [
      `event: meta\ndata: ${JSON.stringify({ ...META, conversation_id: "c-1" })}\n\n`,
      `event: delta\ndata: ${JSON.stringify({ text: "a medias" })}\n\n`,
    ];
    let pulls = 0;
    const body = new ReadableStream<Uint8Array>({
      pull(controller) {
        const next = frames[pulls++];
        if (next !== undefined) controller.enqueue(encoder.encode(next));
        else controller.error(new TypeError("network error"));
      },
    });
    const fetchMock = vi.fn().mockResolvedValueOnce(
      new Response(body, { status: 200, headers: { "Content-Type": "text/event-stream" } })
    );
    vi.stubGlobal("fetch", fetchMock);
    mockTurns(C1_DETAIL);
    const invalidate = vi.spyOn(queryClient, "invalidateQueries");
    renderPanel({ conversationId: "c-1" });

    await ask("una repregunta");

    await waitFor(() =>
      expect(screen.getByRole("alert")).toHaveTextContent(/se sigue generando/i)
    );
    expect(screen.getByRole("alert")).not.toHaveTextContent(/Intentá de nuevo/i);
    expect(screen.queryByText("a medias")).not.toBeInTheDocument();
    expect(invalidate).toHaveBeenCalledWith(expect.objectContaining({ queryKey: ["conversations"] }));
    expect(invalidate).toHaveBeenCalledWith(
      expect.objectContaining({ queryKey: ["conversation", "c-1"] })
    );
    expect(fetchMock).toHaveBeenCalledTimes(1);
  });

  // READABILITY-004: on the JSON fallback the client's own time bound can elapse while
  // the server keeps the turn — the same cut, not a failure to retry.
  it("test_a_json_query_that_times_out_warns_and_refreshes_like_a_cut", async () => {
    vi.stubEnv("NEXT_PUBLIC_QUERY_STREAMING", "false");
    vi.mocked(apiClient).mockClear();
    vi.mocked(apiClient).mockRejectedValueOnce(new ApiTimeoutError(30_000));
    mockTurns(C1_DETAIL);
    const invalidate = vi.spyOn(queryClient, "invalidateQueries");
    renderPanel({ conversationId: "c-1" });

    await ask("una repregunta");

    await waitFor(() =>
      expect(screen.getByRole("alert")).toHaveTextContent(/se sigue generando/i)
    );
    expect(screen.getByRole("alert")).not.toHaveTextContent(/Intentá de nuevo/i);
    expect(invalidate).toHaveBeenCalledWith(expect.objectContaining({ queryKey: ["conversations"] }));
    expect(invalidate).toHaveBeenCalledWith(
      expect.objectContaining({ queryKey: ["conversation", "c-1"] })
    );
    const queryCalls = vi.mocked(apiClient).mock.calls.filter(([path]) => path === "/query");
    expect(queryCalls).toHaveLength(1);
    expect(streamQuery).not.toHaveBeenCalled();
  });

  // RELIABILITY-002: a FIRST question cut after `meta` adopts the conversation the
  // server persists — otherwise the next question opens a second conversation and
  // splits the thread. The stream is over, so announcing the adoption (which the page
  // turns into the canonical URL) cannot unmount a live stream.
  it("test_a_cut_after_meta_on_a_new_query_adopts_the_announced_conversation", async () => {
    const onConversationAdopted = vi.fn();
    const invalidate = vi.spyOn(queryClient, "invalidateQueries");
    const stream = queueStream();
    renderPanel({ conversationId: null, onConversationAdopted });
    await ask("primera pregunta");
    stream.emit({ event: "meta", data: META });
    stream.delta("parcial");

    stream.cut("c-9");

    await waitFor(() =>
      expect(screen.getByRole("alert")).toHaveTextContent(/se sigue generando/i)
    );
    expect(onConversationAdopted).toHaveBeenCalledTimes(1);
    expect(onConversationAdopted).toHaveBeenCalledWith("c-9", null, null, null);
    expect(invalidate).toHaveBeenCalledWith(
      expect.objectContaining({ queryKey: ["conversation", "c-9"] })
    );
    // The panel is now on that conversation: its turns are what it loads.
    expect(vi.mocked(useConversationTurns)).toHaveBeenLastCalledWith("c-9");
    expect(streamQuery).toHaveBeenCalledTimes(1);
  });

  it("test_a_cut_before_meta_on_a_new_query_adopts_nothing", async () => {
    const onConversationAdopted = vi.fn();
    const stream = queueStream();
    renderPanel({ conversationId: null, onConversationAdopted });
    await ask("primera pregunta");

    stream.cut();

    await waitFor(() =>
      expect(screen.getByRole("alert")).toHaveTextContent(/se sigue generando/i)
    );
    expect(onConversationAdopted).not.toHaveBeenCalled();
    expect(vi.mocked(useConversationTurns)).toHaveBeenLastCalledWith(null);
  });

  it("test_in_band_409_error_event_shows_toast_and_refetches_turns", async () => {
    const refetch = vi.fn();
    vi.mocked(useConversationTurns).mockReturnValue({
      data: C1_DETAIL,
      isLoading: false,
      isError: false,
      refetch,
    } as unknown as ReturnType<typeof useConversationTurns>);
    const stream = queueStream();
    renderPanel({ conversationId: "c-1" });
    await ask("una repregunta");
    stream.emit({ event: "meta", data: { ...META, conversation_id: "c-1" } });
    stream.delta("parcial");

    stream.error(409, "Otra pestaña respondió primero.");

    await waitFor(() =>
      expect(screen.getByRole("alert")).toHaveTextContent("Otra pestaña respondió primero.")
    );
    expect(refetch).toHaveBeenCalled();
    expect(screen.queryByText("parcial")).not.toBeInTheDocument();
  });

  it("test_no_query_request_reaches_either_endpoint_when_submit_is_blocked", async () => {
    const fetchSpy = vi.spyOn(globalThis, "fetch");
    // A selection whose every entry is no longer available: the composer is shut
    // (`hasNoAvailableEntry`) — the "blocked" submit of this scenario.
    mockTurns({
      ...C1_DETAIL,
      access_state: "blocked",
      scope: {
        kind: "selection",
        entries: [{ area_id: "a-1", area_name: "Tecnología", sensitivities: null, available: false }],
      },
    });
    renderPanel({ conversationId: "c-1" });
    const user = userEvent.setup();
    const box = screen.getByRole("textbox", { name: /pregunta/i });
    expect(box).toBeDisabled();
    await user.type(box, "algo");
    await user.keyboard("{Enter}");
    await user.click(screen.getByRole("button", { name: /enviar/i }));

    expect(streamQuery).not.toHaveBeenCalled();
    const queryCalls = fetchSpy.mock.calls.filter(([url]) =>
      /\/query(\/stream)?$/.test(String(url))
    );
    expect(queryCalls).toEqual([]);
  });
});

describe("ConversationListItem — reopening intent", () => {
  it("test_clicking_a_sidebar_conversation_announces_the_reopen_intent", async () => {
    const reopen = vi.spyOn(chatNavigationIntentStore.getState(), "reopen");
    render(
      <IntlProvider locale="es">
        <ConversationListItem
          id="c-1"
          title="Conversación en curso"
          isSelected
          scopeKind="general"
          scopeEntries={[]}
          accessState="ok"
        />
      </IntlProvider>
    );
    await userEvent.setup().click(screen.getByRole("link", { name: "Conversación en curso" }));
    expect(reopen).toHaveBeenCalledWith("c-1");
  });
});

// ---------------------------------------------------------------------------
// inventario-documentos-por-cliente — download from the chat
// (chat-query §la-descarga-desde-el-chat-se-cancela-al-desmontar)
// ---------------------------------------------------------------------------

describe("ChatPanel — inventory download", () => {
  const SOURCE_ID = "3f2c1a9e-0b1d-4c2e-9f00-123456789abc";
  const INVENTORY = `Estos son los documentos de clientes:\n\n- [BRD Ripio.pdf](#kb-source/${SOURCE_ID})`;
  let createObjectURL: ReturnType<typeof vi.fn>;
  let revokeObjectURL: ReturnType<typeof vi.fn>;
  let clicks: string[];

  beforeEach(() => {
    createObjectURL = vi.fn(() => "blob:fake-1");
    revokeObjectURL = vi.fn();
    Object.defineProperty(URL, "createObjectURL", { configurable: true, value: createObjectURL });
    Object.defineProperty(URL, "revokeObjectURL", { configurable: true, value: revokeObjectURL });
    clicks = [];
    vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(function (this: HTMLAnchorElement) {
      clicks.push(this.download);
    });
  });

  /** Asks, lets a `meta, final` stream land the inventory, returns the panel handle. */
  async function inventoryAnswered() {
    const stream = queueStream();
    const utils = renderPanel();
    await ask("¿qué documentos hay de clientes?");
    stream.emit({ event: "meta", data: META });
    stream.final(response({ answer: INVENTORY, sources: [], confidence: null }));
    const button = await screen.findByRole("button", { name: "Descargar BRD Ripio.pdf" });
    return { ...utils, button };
  }

  it("test_final_only_inventory_answer_renders_with_download_buttons", async () => {
    const { container } = await inventoryAnswered();
    expect(screen.getByRole("button", { name: "Descargar BRD Ripio.pdf" })).toBeInTheDocument();
    // sources=[] and no deltas: no pill, no chips, no source cards
    expect(screen.queryByTestId("fuentes-pill")).not.toBeInTheDocument();
    expect(container.querySelector('[data-testid^="cite-chip"]')).toBeNull();
    expect(container.querySelector("a")).toBeNull();
  });

  it("test_download_wiring_saves_the_file_with_the_server_filename", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(
        new Response(new Blob(["x"]), {
          status: 200,
          headers: { "Content-Disposition": "attachment; filename*=UTF-8''BRD%20L%C3%B3pez.pdf" },
        })
      )
    );
    const { button } = await inventoryAnswered();
    await userEvent.setup().click(button);
    await waitFor(() => expect(clicks).toEqual(["BRD López.pdf"]));
    expect(revokeObjectURL).toHaveBeenCalledWith("blob:fake-1");
    const [url] = vi.mocked(fetch).mock.calls[0];
    expect(String(url)).toContain(`/sources/${SOURCE_ID}/download`);
  });

  it("test_download_errors_show_voseo_toasts_for_404_and_429", async () => {
    const problem = (status: number) =>
      JSON.stringify({ type: "about:blank", title: "x", status, detail: "detalle del servidor" });
    vi.stubGlobal(
      "fetch",
      vi
        .fn()
        .mockResolvedValueOnce(
          new Response(problem(404), { status: 404, headers: { "Content-Type": "application/problem+json" } })
        )
        .mockResolvedValueOnce(
          new Response(problem(429), {
            status: 429,
            headers: { "Content-Type": "application/problem+json", "Retry-After": "42" },
          })
        )
        .mockResolvedValueOnce(
          new Response(problem(429), { status: 429, headers: { "Content-Type": "application/problem+json" } })
        )
    );
    const { button } = await inventoryAnswered();
    const user = userEvent.setup();

    await user.click(button);
    await waitFor(() =>
      expect(screen.getByRole("alert")).toHaveTextContent(
        "No tenés acceso a este documento o ya no está disponible."
      )
    );

    await user.click(button);
    await waitFor(() =>
      expect(screen.getByRole("alert")).toHaveTextContent(
        "Hiciste muchas descargas seguidas. Probá de nuevo en 42 segundos."
      )
    );

    await user.click(button);
    await waitFor(() =>
      expect(screen.getByRole("alert")).toHaveTextContent(
        "Hiciste muchas descargas seguidas. Probá de nuevo en un rato."
      )
    );
    expect(createObjectURL).not.toHaveBeenCalled();
  });

  it("test_download_503_shows_a_voseo_toast_not_the_english_server_detail", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(
        new Response(
          JSON.stringify({
            type: "about:blank",
            title: "Service Unavailable",
            status: 503,
            detail: "Storage is temporarily unavailable.",
          }),
          { status: 503, headers: { "Content-Type": "application/problem+json" } }
        )
      )
    );
    const { button } = await inventoryAnswered();
    await userEvent.setup().click(button);

    await waitFor(() =>
      expect(screen.getByRole("alert")).toHaveTextContent(
        "No pudimos traer el documento ahora. Probá de nuevo en unos minutos."
      )
    );
    expect(screen.getByRole("alert")).not.toHaveTextContent("Storage is temporarily unavailable");
    expect(createObjectURL).not.toHaveBeenCalled();
  });

  it("test_panel_unmount_aborts_the_in_flight_download", async () => {
    let release: (r: Response) => void = () => {};
    vi.stubGlobal(
      "fetch",
      vi.fn().mockReturnValue(new Promise<Response>((res) => (release = res)))
    );
    const { button, unmount } = await inventoryAnswered();
    await userEvent.setup().click(button);
    const [, init] = vi.mocked(fetch).mock.calls[0] as [string, RequestInit];
    expect(init.signal?.aborted).toBe(false);

    unmount();
    expect(init.signal?.aborted).toBe(true);
    await act(async () => {
      release(new Response(new Blob(["x"]), { status: 200 }));
    });

    expect(createObjectURL).not.toHaveBeenCalled();
    expect(clicks).toEqual([]);
  });
});
