/**
 * queryStream.test.ts — the SSE reader of POST /query/stream (Strict TDD, RED first).
 *
 * Spec: chat-query §el-cliente-consume-el-stream-con-timeout-de-inactividad-y-cae-a-json
 * Design: D1 (grammar, idle = 3 x meta.heartbeat_interval_s), D9 (fetch + getReader +
 * TextDecoder in stream mode, parser on blank lines, idle timer reset by ANY byte).
 *
 * The fake body is a real `ReadableStream` whose controller the test drives, so chunks
 * can be split at arbitrary byte offsets — including inside a multi-byte UTF-8
 * character — and delivered at controlled (fake) times.
 */

import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { authStore } from "@/stores/authStore";
import { ApiError } from "@/lib/api/client";
import {
  StreamInterruptedError,
  StreamingDisabledError,
  streamQuery,
  type QueryStreamEvent,
} from "@/lib/api/queryStream";
import { createSseParser, type SseMessage } from "@/lib/api/sse";
import type { QueryRequest, QueryResponse } from "@/types/api";

vi.mock("@/lib/auth/oidc", () => ({
  devRenew: vi.fn(),
  login: vi.fn(),
  logout: vi.fn(),
  handleCallback: vi.fn(),
}));

const BODY: QueryRequest = {
  scope_kind: "general",
  question: "¿qué es un acorde?",
  top_k: 10,
  conversation_id: null,
};

const FINAL: QueryResponse = {
  answer: "Un acorde es un conjunto de notas.",
  sources: [{ source_url: "s3://bucket/doc.pdf", chunk_index: 1 }],
  status: "ok",
  confidence: 0.82,
  usage: null,
  conversation_id: "conv-1",
  message_id: "msg-1",
  scope_notice: null,
};

const META = {
  protocol: 1,
  conversation_id: "conv-1",
  conversation_created: true,
  scope_notice: null,
  heartbeat_interval_s: 15.0,
};

let frameId = 0;
function frame(event: string, data: unknown): string {
  frameId += 1;
  return `id: ${frameId}\nevent: ${event}\ndata: ${JSON.stringify(data)}\n\n`;
}

const encoder = new TextEncoder();

interface ControlledBody {
  stream: ReadableStream<Uint8Array>;
  push: (chunk: string | Uint8Array) => void;
  close: () => void;
  /** The body errors like a dropped connection: the pending `read()` REJECTS. */
  fail: (reason: unknown) => void;
  cancelled: () => boolean;
}

function controlledBody(): ControlledBody {
  let controller!: ReadableStreamDefaultController<Uint8Array>;
  let wasCancelled = false;
  const stream = new ReadableStream<Uint8Array>({
    start(c) {
      controller = c;
    },
    cancel() {
      wasCancelled = true;
    },
  });
  return {
    stream,
    push: (chunk) => {
      if (wasCancelled) return;
      controller.enqueue(typeof chunk === "string" ? encoder.encode(chunk) : chunk);
    },
    close: () => {
      if (!wasCancelled) controller.close();
    },
    fail: (reason) => {
      if (!wasCancelled) controller.error(reason);
    },
    cancelled: () => wasCancelled,
  };
}

function streamResponse(body: ReadableStream<Uint8Array>): Response {
  return new Response(body, {
    status: 200,
    headers: { "Content-Type": "text/event-stream; charset=utf-8" },
  });
}

function problemResponse(status: number, type: string, detail: string): Response {
  return new Response(JSON.stringify({ type, title: "t", status, detail, instance: "/query/stream" }), {
    status,
    headers: { "Content-Type": "application/problem+json" },
  });
}

const fetchMock = vi.fn();

beforeEach(() => {
  frameId = 0;
  fetchMock.mockReset();
  vi.stubGlobal("fetch", fetchMock);
  authStore.setState({ accessToken: "tok-1", status: "authed", claims: null });
});

afterEach(() => {
  vi.useRealTimers();
  vi.unstubAllGlobals();
});

describe("createSseParser", () => {
  it("test_sse_parser_reassembles_a_frame_split_across_pushes_and_ignores_comments", () => {
    const seen: SseMessage[] = [];
    const parser = createSseParser((m) => seen.push(m));
    const text = `: ping\n\n${frame("delta", { text: "hola" })}: ping\n\n${frame("delta", { text: "chau" })}`;
    for (const ch of text) parser.push(ch);
    expect(seen).toEqual([
      { event: "delta", data: '{"text":"hola"}', id: "1" },
      { event: "delta", data: '{"text":"chau"}', id: "2" },
    ]);
  });

  it("test_sse_parser_accepts_crlf_line_endings_and_holds_an_unterminated_frame", () => {
    const seen: SseMessage[] = [];
    const parser = createSseParser((m) => seen.push(m));
    parser.push('event: delta\r\ndata: {"text":"a"}\r\n\r\nevent: delta\r\ndata: {"text":"b"}\r\n');
    expect(seen).toEqual([{ event: "delta", data: '{"text":"a"}' }]);
  });
});

describe("streamQuery", () => {
  it("test_stream_query_posts_the_body_with_bearer_and_resolves_with_final", async () => {
    const body = controlledBody();
    fetchMock.mockResolvedValueOnce(streamResponse(body.stream));
    const events: QueryStreamEvent[] = [];
    const done = streamQuery(BODY, { signal: new AbortController().signal, onEvent: (e) => events.push(e) });
    body.push(frame("meta", META));
    body.push(frame("sources", { sources: FINAL.sources }));
    body.push(frame("delta", { text: "Un acorde" }));
    body.push(frame("final", FINAL));
    body.close();
    await expect(done).resolves.toEqual(FINAL);

    const [url, init] = fetchMock.mock.calls[0] as [string, RequestInit];
    expect(url).toMatch(/\/query\/stream$/);
    expect(init.method).toBe("POST");
    expect(init.body).toBe(JSON.stringify(BODY));
    expect((init.headers as Record<string, string>)["Authorization"]).toBe("Bearer tok-1");
    expect(events.map((e) => e.event)).toEqual(["meta", "sources", "delta", "final"]);
  });

  it("test_stream_reader_reassembles_utf8_split_across_chunks", async () => {
    const body = controlledBody();
    fetchMock.mockResolvedValueOnce(streamResponse(body.stream));
    const deltas: string[] = [];
    const done = streamQuery(BODY, {
      signal: new AbortController().signal,
      onEvent: (e) => {
        if (e.event === "delta") deltas.push(e.data.text);
      },
    });
    body.push(frame("meta", META));
    const bytes = encoder.encode(frame("delta", { text: "acción 🎵" }));
    // One byte per read: every multi-byte character ("ó" is 2 bytes, "🎵" is 4) is
    // split across reads. A decoder without `{stream: true}` emits U+FFFD here.
    for (let i = 0; i < bytes.length; i += 1) body.push(bytes.slice(i, i + 1));
    body.push(frame("final", FINAL));
    body.close();
    await done;
    expect(deltas).toEqual(["acción 🎵"]);
  });

  it("test_stream_reader_idle_timeout_resets_on_any_byte_including_pings", async () => {
    vi.useFakeTimers();
    const body = controlledBody();
    fetchMock.mockResolvedValueOnce(streamResponse(body.stream));
    let settled: "pending" | "resolved" | Error = "pending";
    const done = streamQuery(BODY, { signal: new AbortController().signal, onEvent: () => {} });
    done.then(
      () => (settled = "resolved"),
      (e: Error) => (settled = e)
    );
    body.push(frame("meta", META));
    // Pings every 15 s for 120 s: never idle for 45 s.
    for (let t = 0; t < 120; t += 15) {
      await vi.advanceTimersByTimeAsync(15_000);
      body.push(": ping\n\n");
    }
    await vi.advanceTimersByTimeAsync(44_000);
    expect(settled).toBe("pending");
    await vi.advanceTimersByTimeAsync(1_500);
    expect(settled).toBeInstanceOf(StreamInterruptedError);
    expect((settled as unknown as StreamInterruptedError).reason).toBe("idle");
    expect(body.cancelled()).toBe(true);
  });

  it("test_stream_idle_window_follows_the_heartbeat_interval_announced_in_meta", async () => {
    vi.useFakeTimers();
    const body = controlledBody();
    fetchMock.mockResolvedValueOnce(streamResponse(body.stream));
    let settled: unknown = "pending";
    streamQuery(BODY, { signal: new AbortController().signal, onEvent: () => {} }).catch(
      (e) => (settled = e)
    );
    body.push(frame("meta", { ...META, heartbeat_interval_s: 5.0 }));
    await vi.advanceTimersByTimeAsync(14_000);
    expect(settled).toBe("pending");
    await vi.advanceTimersByTimeAsync(1_500);
    expect(settled).toBeInstanceOf(StreamInterruptedError);
  });

  it("test_aborted_stream_delivers_no_late_events", async () => {
    const body = controlledBody();
    fetchMock.mockResolvedValueOnce(streamResponse(body.stream));
    const controller = new AbortController();
    const events: string[] = [];
    const done = streamQuery(BODY, {
      signal: controller.signal,
      onEvent: (e) => events.push(e.event === "delta" ? `delta:${e.data.text}` : e.event),
    });
    body.push(frame("meta", META));
    body.push(frame("delta", { text: "Primera parte" }));
    await vi.waitFor(() => expect(events).toEqual(["meta", "delta:Primera parte"]));

    controller.abort();
    body.push(frame("delta", { text: "segunda parte" }));
    body.push(frame("final", FINAL));
    body.close();

    await expect(done).rejects.toMatchObject({ name: "AbortError" });
    expect(events).toEqual(["meta", "delta:Primera parte"]);
  });

  it("test_stream_that_closes_without_a_terminal_is_an_interruption", async () => {
    const body = controlledBody();
    fetchMock.mockResolvedValueOnce(streamResponse(body.stream));
    const done = streamQuery(BODY, { signal: new AbortController().signal, onEvent: () => {} });
    body.push(frame("meta", META));
    body.push(frame("delta", { text: "a medias" }));
    body.close();
    await expect(done).rejects.toMatchObject({ name: "StreamInterruptedError", reason: "closed" });
  });

  // RESILIENCE-001: a dropped connection makes `reader.read()` REJECT (a TypeError in
  // browsers), it does not resolve `done`. The server keeps generating and persists the
  // turn, so this is the same cut as a close without a terminal — never a "connection
  // error" the user would retry (a retry creates another turn).
  it("test_a_network_drop_mid_body_is_an_interruption_that_keeps_its_cause", async () => {
    const body = controlledBody();
    fetchMock.mockResolvedValueOnce(streamResponse(body.stream));
    const events: string[] = [];
    const done = streamQuery(BODY, {
      signal: new AbortController().signal,
      onEvent: (e) => events.push(e.event),
    });
    body.push(frame("meta", META));
    body.push(frame("delta", { text: "a medias" }));
    // `error()` drops queued chunks: wait until both were read before cutting.
    await vi.waitFor(() => expect(events).toEqual(["meta", "delta"]));

    const drop = new TypeError("network error");
    body.fail(drop);

    const error = await done.catch((e: unknown) => e);
    expect(error).toBeInstanceOf(StreamInterruptedError);
    expect(error).toMatchObject({ reason: "network", conversationId: "conv-1" });
    expect((error as Error).cause).toBe(drop);
  });

  // RELIABILITY-002: the conversation the server announced in `meta` travels with the
  // cut, so a first question cut mid-answer can still adopt it. Before `meta` there is
  // no conversation to name.
  it("test_a_cut_before_meta_names_no_conversation", async () => {
    const body = controlledBody();
    fetchMock.mockResolvedValueOnce(streamResponse(body.stream));
    const done = streamQuery(BODY, { signal: new AbortController().signal, onEvent: () => {} });
    body.push(": ping\n\n");
    body.fail(new TypeError("network error"));
    await expect(done).rejects.toMatchObject({
      name: "StreamInterruptedError",
      reason: "network",
      conversationId: null,
    });
  });

  it("test_a_close_without_a_terminal_after_meta_names_the_announced_conversation", async () => {
    const body = controlledBody();
    fetchMock.mockResolvedValueOnce(streamResponse(body.stream));
    const done = streamQuery(BODY, { signal: new AbortController().signal, onEvent: () => {} });
    body.push(frame("meta", { ...META, conversation_id: "conv-7" }));
    body.close();
    await expect(done).rejects.toMatchObject({ reason: "closed", conversationId: "conv-7" });
  });

  // A real `fetch` errors its body when its signal aborts, and its listener runs BEFORE
  // the reader's own: the pending `read()` REJECTS rather than resolving `done`. That
  // rejection is the caller's abort, never a cut.
  it("test_a_body_failure_caused_by_the_abort_is_still_a_silent_abort", async () => {
    const body = controlledBody();
    fetchMock.mockResolvedValueOnce(streamResponse(body.stream));
    const controller = new AbortController();
    controller.signal.addEventListener("abort", () =>
      body.fail(new DOMException("The user aborted a request.", "AbortError"))
    );
    const events: string[] = [];
    const done = streamQuery(BODY, { signal: controller.signal, onEvent: (e) => events.push(e.event) });
    body.push(frame("meta", META));
    await vi.waitFor(() => expect(events).toEqual(["meta"]));
    controller.abort();
    const error = await done.catch((e: unknown) => e);
    expect(error).toMatchObject({ name: "AbortError" });
    expect(error).not.toBeInstanceOf(StreamInterruptedError);
  });

  it("test_error_event_rejects_with_the_same_api_error_as_the_http_problem", async () => {
    const body = controlledBody();
    fetchMock.mockResolvedValueOnce(streamResponse(body.stream));
    const done = streamQuery(BODY, { signal: new AbortController().signal, onEvent: () => {} });
    body.push(frame("meta", META));
    body.push(frame("delta", { text: "parcial" }));
    body.push(
      frame("error", {
        type: "about:blank",
        title: "Conflict",
        status: 409,
        detail: "Otro turno se escribió a la vez.",
        instance: "/query/stream",
      })
    );
    body.close();
    const error = await done.catch((e: unknown) => e);
    expect(error).toBeInstanceOf(ApiError);
    expect(error).toMatchObject({ status: 409, detail: "Otro turno se escribió a la vez.", type: "about:blank" });
  });

  it("test_streaming_disabled_503_is_a_distinct_error_and_other_problems_are_api_errors", async () => {
    fetchMock.mockResolvedValueOnce(
      problemResponse(503, "https://mobeats.io/problems/streaming-disabled", "Streaming apagado")
    );
    await expect(
      streamQuery(BODY, { signal: new AbortController().signal, onEvent: () => {} })
    ).rejects.toBeInstanceOf(StreamingDisabledError);

    fetchMock.mockResolvedValueOnce(problemResponse(503, "about:blank", "LLM caído"));
    const plain503 = await streamQuery(BODY, {
      signal: new AbortController().signal,
      onEvent: () => {},
    }).catch((e: unknown) => e);
    expect(plain503).not.toBeInstanceOf(StreamingDisabledError);
    expect(plain503).toMatchObject({ name: "ApiError", status: 503, detail: "LLM caído" });

    fetchMock.mockResolvedValueOnce(problemResponse(404, "about:blank", "No existe"));
    await expect(
      streamQuery(BODY, { signal: new AbortController().signal, onEvent: () => {} })
    ).rejects.toMatchObject({ name: "ApiError", status: 404, detail: "No existe" });
  });
});
