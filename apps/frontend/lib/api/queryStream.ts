/**
 * queryStream.ts — the reader of `POST /query/stream` (design.md D1, D9).
 *
 * `streamQuery(body, {signal, onEvent})` sends the SAME body as `POST /query` through
 * `authorizedFetch` (same bearer, same 401 handling), reads the `text/event-stream`
 * body incrementally and resolves with the `QueryResponse` carried by `final`.
 *
 * Grammar (D1): `meta (sources)? delta* (final | error)` plus `: ping` comments.
 *   - Before the 200 the server answers with an HTTP status + problem+json: mapped
 *     like any other request (`throwForErrorResponse`), EXCEPT a 503 whose `type`
 *     ends in `streaming-disabled`, which becomes `StreamingDisabledError` so the
 *     hook can fall back to `POST /query` for that request and the rest of the session.
 *   - `error` rejects with the SAME `ApiError` the HTTP problem would produce
 *     (chat-query §un-evento-error-se-maneja-igual-que-el-error-http-equivalente).
 *   - A body that ends without a terminal event, that stays silent longer than the
 *     idle window, or whose connection drops (`reader.read()` REJECTS — a TypeError in
 *     browsers) rejects with `StreamInterruptedError` (`reason` "closed" | "idle" |
 *     "network"; a drop keeps the original rejection as `cause`). The server keeps
 *     generating and persists the turn (D4), so this is NOT a failed turn: the UI warns
 *     and reloads, it never retries (a retry creates another turn). The error names the
 *     conversation `meta` announced (`conversationId`, `null` before `meta`), so a
 *     first question cut mid-answer can still adopt the conversation the server keeps.
 *
 * NO total time limit: the idle window is `3 x meta.heartbeat_interval_s` (one source
 * of truth for the interval, the server's `meta`), reset by ANY byte received —
 * including the heartbeat comments. Before `meta` arrives the server default (15 s)
 * applies.
 *
 * Abort: once `signal` aborts, NO further event is delivered (the check runs before
 * every dispatch, not only before every read), the body is cancelled, and the promise
 * rejects with an `AbortError` — which the UI treats as silent (no toast).
 *
 * UTF-8: `TextDecoder` in stream mode, so a multi-byte character split across two
 * reads is rebuilt instead of becoming U+FFFD.
 *
 * Architectural boundary: lib/api only — components use `useQueryKnowledge`.
 */

import { authorizedFetch, problemToApiError, throwForErrorResponse } from "@/lib/api/authorizedFetch";
import { createSseParser, type SseMessage } from "@/lib/api/sse";
import type { ProblemDetail, QueryRequest, QueryResponse, QuerySource, ScopeNotice } from "@/types/api";

export const QUERY_STREAM_PATH = "/query/stream";

/** The server default (`QueryTuning.heartbeat_interval_s`), used until `meta` arrives. */
export const DEFAULT_HEARTBEAT_INTERVAL_S = 15;
/** Idle window = this many heartbeat intervals without a single byte (D1). */
export const IDLE_HEARTBEATS = 3;

const STREAMING_DISABLED_TYPE_SUFFIX = "streaming-disabled";

export interface QueryStreamMeta {
  protocol: number;
  conversation_id: string;
  conversation_created: boolean;
  scope_notice: ScopeNotice | null;
  heartbeat_interval_s: number;
}

export type QueryStreamEvent =
  | { event: "meta"; data: QueryStreamMeta }
  | { event: "sources"; data: { sources: QuerySource[] } }
  | { event: "delta"; data: { text: string } }
  | { event: "final"; data: QueryResponse }
  | { event: "error"; data: ProblemDetail };

export interface StreamQueryOptions {
  signal: AbortSignal;
  onEvent: (event: QueryStreamEvent) => void;
}

export type StreamInterruptionReason = "idle" | "closed" | "network";

const INTERRUPTION_MESSAGES: Record<StreamInterruptionReason, string> = {
  idle: "The answer stream went silent past its idle window",
  closed: "The answer stream closed without a final event",
  network: "The answer stream's connection dropped before a final event",
};

/**
 * The stream ended without a terminal event (`closed`), went silent past the idle
 * window (`idle`), or its connection dropped mid-body (`network`, with the rejection of
 * `reader.read()` as `cause`). `conversationId` is the one `meta` announced, `null`
 * when the cut came before it. `streamInterrupted` and `conversationId` are structural
 * markers a component can read through a cast without importing this module.
 */
export class StreamInterruptedError extends Error {
  readonly streamInterrupted = true as const;
  readonly conversationId: string | null;

  constructor(
    public readonly reason: StreamInterruptionReason,
    options: { conversationId?: string | null; cause?: unknown } = {}
  ) {
    super(
      INTERRUPTION_MESSAGES[reason],
      options.cause === undefined ? undefined : { cause: options.cause }
    );
    this.name = "StreamInterruptedError";
    this.conversationId = options.conversationId ?? null;
  }
}

/** `POST /query/stream` answered 503 `…/streaming-disabled`: use `POST /query`. */
export class StreamingDisabledError extends Error {
  constructor() {
    super("Streaming is disabled on the server");
    this.name = "StreamingDisabledError";
  }
}

function abortError(): DOMException {
  return new DOMException("The query stream was aborted", "AbortError");
}

async function rejectPre200(response: Response): Promise<never> {
  if (response.status === 503) {
    const contentType = response.headers.get("Content-Type") ?? "";
    if (contentType.includes("application/problem+json")) {
      // Read from a clone: if this is not the switch, the original body is still
      // unread for the ordinary mapping below.
      const problem = (await response
        .clone()
        .json()
        .catch(() => null)) as Partial<ProblemDetail> | null;
      if (problem?.type?.endsWith(STREAMING_DISABLED_TYPE_SUFFIX)) {
        throw new StreamingDisabledError();
      }
    }
  }
  return throwForErrorResponse(response);
}

export async function streamQuery(
  body: QueryRequest,
  { signal, onEvent }: StreamQueryOptions
): Promise<QueryResponse> {
  if (signal.aborted) throw abortError();

  const response = await authorizedFetch(QUERY_STREAM_PATH, {
    method: "POST",
    body: JSON.stringify(body),
    headers: { Accept: "text/event-stream" },
    signal,
  });
  if (!response.ok) return rejectPre200(response);
  if (!response.body) throw new StreamInterruptedError("closed");

  const reader = response.body.getReader();
  const decoder = new TextDecoder("utf-8");
  let idleMs = IDLE_HEARTBEATS * DEFAULT_HEARTBEAT_INTERVAL_S * 1000;
  let idleTimer: ReturnType<typeof setTimeout> | undefined;
  let timedOut = false;
  // The conversation `meta` announced: named by a cut so the caller can adopt it.
  let announcedConversationId: string | null = null;
  let outcome: { final: QueryResponse } | { error: Error } | null = null;

  const armIdleTimer = () => {
    clearTimeout(idleTimer);
    idleTimer = setTimeout(() => {
      timedOut = true;
      // Cancelling resolves the pending `read()` with `done`, which ends the loop.
      void reader.cancel().catch(() => {});
    }, idleMs);
  };

  const onAbort = () => {
    clearTimeout(idleTimer);
    void reader.cancel().catch(() => {});
  };
  signal.addEventListener("abort", onAbort);

  const dispatch = (message: SseMessage) => {
    // A terminal already arrived, or the caller aborted: nothing else is delivered.
    if (outcome !== null || signal.aborted) return;
    let data: unknown;
    try {
      data = JSON.parse(message.data);
    } catch {
      return;
    }
    switch (message.event) {
      case "meta": {
        const meta = data as QueryStreamMeta;
        if (typeof meta.conversation_id === "string") announcedConversationId = meta.conversation_id;
        if (typeof meta.heartbeat_interval_s === "number" && meta.heartbeat_interval_s > 0) {
          idleMs = IDLE_HEARTBEATS * meta.heartbeat_interval_s * 1000;
          armIdleTimer();
        }
        onEvent({ event: "meta", data: meta });
        return;
      }
      case "sources":
        onEvent({ event: "sources", data: data as { sources: QuerySource[] } });
        return;
      case "delta":
        onEvent({ event: "delta", data: data as { text: string } });
        return;
      case "final":
        outcome = { final: data as QueryResponse };
        onEvent({ event: "final", data: data as QueryResponse });
        return;
      case "error": {
        const problem = data as ProblemDetail;
        outcome = { error: problemToApiError(problem, problem.status ?? 500) };
        onEvent({ event: "error", data: problem });
        return;
      }
      default:
        return;
    }
  };
  const parser = createSseParser(dispatch);

  try {
    armIdleTimer();
    while (outcome === null) {
      let chunk: ReadableStreamReadResult<Uint8Array>;
      try {
        chunk = await reader.read();
      } catch (cause) {
        // A dropped connection REJECTS the read instead of resolving `done`. Unless the
        // caller aborted, it is the same cut as a close without a terminal: the server
        // keeps the turn, so it must never surface as a retryable "connection error".
        if (signal.aborted) throw abortError();
        throw new StreamInterruptedError("network", {
          conversationId: announcedConversationId,
          cause,
        });
      }
      const { value, done } = chunk;
      if (signal.aborted) throw abortError();
      if (done) break;
      // ANY byte keeps the stream alive, a heartbeat comment included.
      armIdleTimer();
      parser.push(decoder.decode(value, { stream: true }));
    }
    if (signal.aborted) throw abortError();
    // `outcome` is assigned inside the parser callback, which TypeScript's flow
    // analysis cannot see from here.
    const settled = outcome as { final: QueryResponse } | { error: Error } | null;
    if (settled === null) {
      throw new StreamInterruptedError(timedOut ? "idle" : "closed", {
        conversationId: announcedConversationId,
      });
    }
    if ("error" in settled) throw settled.error;
    return settled.final;
  } finally {
    clearTimeout(idleTimer);
    signal.removeEventListener("abort", onAbort);
    // After a terminal the server closes; cancelling an already-closed body is a no-op.
    void reader.cancel().catch(() => {});
  }
}
