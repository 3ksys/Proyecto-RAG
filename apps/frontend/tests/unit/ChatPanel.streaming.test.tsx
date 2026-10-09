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

import { ApiError } from "@/lib/api/client";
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
import type { ConversationDetail, QueryResponse } from "@/types/api";

// ---------------------------------------------------------------------------
// The fake stream
// ---------------------------------------------------------------------------

interface FakeStream {
  emit: (event: QueryStreamEvent) => void;
  delta: (text: string) => void;
  final: (data: QueryResponse) => void;
  error: (status: number, detail: string) => void;
  cut: () => void;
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
    cut: () => act(() => reject?.(new StreamInterruptedError("closed"))),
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
    </QueryClientProvider>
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
