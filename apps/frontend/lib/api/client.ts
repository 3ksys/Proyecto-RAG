/**
 * client.ts — The ONLY module that makes fetch calls to the backend.
 *
 * Design §3 (AD-B6-1): fetch wrapper that:
 * 1. Prepends NEXT_PUBLIC_API_URL to every path
 * 2. Attaches Authorization: Bearer <token> from authStore (reads directly from store)
 * 3. Parses RFC 7807 application/problem+json error responses -> ApiError
 * 4. On HTTP 401: calls authStore.clear(). There is NO renewal (design D8) —
 *    AuthGuard sees status 'anon' and redirects.
 * 5. On HTTP 403: throws ApiError (does NOT redirect — UI shows toast)
 * 6. Bounds every request with a per-call timeout tier (design.md D1-D4,
 *    sources-debt-paydown). One AbortController + one setTimeout wrap BOTH
 *    fetch sites below (the main call and the dev-autologin retry) so the
 *    retry inherits the ORIGINAL request's remaining budget, never a fresh
 *    one. An abort translates to a typed, statusless ApiTimeoutError — never
 *    a synthetic HTTP status — so it stays structurally distinguishable from
 *    a real server rejection (RESIL-102's lesson: a statusless error must
 *    still render something, never nothing).
 *
 * Architectural boundary: components/ MUST NOT import this file directly,
 * INCLUDING type-only imports (enforced by a regex boundary check in
 * tests/unit/ChatPanel.test.tsx and useQueryKnowledge.test.ts that matches
 * ANY import line from this path). They use per-file hooks instead:
 * lib/api/useQueryKnowledge.ts (F2), lib/api/useCreateSource.ts (F3),
 * lib/api/useSources.ts, lib/api/useSupportedFormats.ts,
 * lib/api/useUploadSource.ts, and lib/api/useDeleteSource.ts
 * (web-source-upload-and-delete).
 */

import { authStore } from "@/stores/authStore";
import { devRenew } from "@/lib/auth/oidc";
import type { ProblemDetail } from "@/types/api";

// ---------------------------------------------------------------------------
// Timeout tiers (design.md D1) — a per-call override with a documented
// default. Each value is derived from a documented number, never a guess.
// ---------------------------------------------------------------------------

/** ~33x the GET /collections/{id}/sources P95 of 300ms (PRD §10). */
export const DEFAULT_TIMEOUT_MS = 10_000;
/**
 * 15x the documented /query P95 SLA of 2000ms (ADR-026, ADR-029).
 *
 * RESIL-004 (review correction) — recorded tradeoff, not a bug: this is a
 * PRODUCT-visible SLA bound, deliberately tighter than the server's own
 * worst-case per-request ceiling for this same endpoint. Depending on
 * `LLM_PROVIDER` the server will keep working well past 30s — the Ollama
 * chat adapter's own timeout is 300s (`settings.ollama_chat_timeout_seconds`,
 * 10x this tier) and the Vertex Gemini adapter's is 120s
 * (`vertex_gemini_adapter.py`, 4x this tier) — so a legitimately slow but
 * eventually-successful self-hosted or Gemini generation CAN be aborted
 * client-side before the server would have given up. Raising this constant
 * to match the server's ceiling was considered and rejected: it would
 * silently widen the P95-driven SLA this number was derived against, for a
 * worst case most requests never hit. Move this number only with a new,
 * equally explicit derivation — never silently to "match the server".
 */
export const QUERY_TIMEOUT_MS = 30_000;
/** Delete fans out to Postgres + OpenSearch + S3; leaves room for one slow dependency. */
export const DELETE_TIMEOUT_MS = 30_000;
/** 25 MiB cap / 180s ≈ 1.16 Mbps minimum sustained uplink (design.md D2). */
export const UPLOAD_TIMEOUT_MS = 180_000;

// ---------------------------------------------------------------------------
// ApiError — thrown for all non-2xx HTTP responses
// ---------------------------------------------------------------------------

export class ApiError extends Error {
  constructor(
    public readonly status: number,
    public readonly detail: string,
    public readonly type: string = "about:blank",
    public readonly title?: string,
    /**
     * The full parsed RFC 7807 body, when one existed (source-duplicate-
     * detection, design.md D4). Additive 5th param — every pre-existing
     * 4-arg call site keeps working untouched. Populated ONLY in the
     * generic `application/problem+json` branch below; the 401/403
     * branches and the non-problem+json fallback leave it `undefined`
     * (there is no parsed body to carry, or the caller doesn't need it
     * yet). Components read extension members (e.g.
     * `existing_source_id`/`overwrite_available`/`suggested_name`) off
     * this via the same structural cast pattern already used for
     * `.status`/`.type` — they MUST NOT import this class.
     */
    public readonly problem?: Record<string, unknown>
  ) {
    super(`HTTP ${status}: ${detail}`);
    this.name = "ApiError";
  }
}

// ---------------------------------------------------------------------------
// ApiTimeoutError — thrown when a request's time bound elapses (design.md
// D3). Deliberately carries NO `status` — synthesizing one (0/408/504) would
// lie about a response that never existed and make a real server 408/504
// indistinguishable from a client-side abort. `timeout` is a structural
// marker components can read via a cast without importing this module.
// ---------------------------------------------------------------------------

export class ApiTimeoutError extends Error {
  readonly timeout = true as const;

  constructor(public readonly timeoutMs: number) {
    super(`Request timed out after ${timeoutMs}ms`);
    this.name = "ApiTimeoutError";
  }
}

export type ApiRequestError = ApiError | ApiTimeoutError;

export function isTimeoutError(e: unknown): e is ApiTimeoutError {
  return e instanceof ApiTimeoutError;
}

// ---------------------------------------------------------------------------
// isAbortError — RESIL-002 + RISK-002 (review correction). The background
// `setTimeout` that drives `timedOut` fires at wall-clock `timeoutMs`
// REGARDLESS of what the code is doing at that moment — including the
// 401-renewal call (`devRenew()` below — `silentRenew()` is retired, design
// D8), which is NOT
// wrapped by `controller.signal`. A slow renewal can let the timer fire
// while it is still pending, flipping `timedOut` to true for a reason
// unrelated to any actual abort. Checking `timedOut` ALONE would then
// discard a deliberately-thrown ApiError (e.g. a real 401) and report a
// timeout instead — misreporting a genuine auth failure. Requiring BOTH
// `timedOut` AND "the caught error IS the abort's own rejection" fixes this.
// Checked via `.name` (structural, like the codebase's other established
// casts) rather than `instanceof DOMException`, because DOMException does
// not reliably subclass Error across environments.
// ---------------------------------------------------------------------------

function isAbortError(e: unknown): boolean {
  return (e as { name?: string } | null)?.name === "AbortError";
}

// ---------------------------------------------------------------------------
// apiClient — typed fetch wrapper
// ---------------------------------------------------------------------------

/**
 * Makes an HTTP request to the backend API.
 *
 * @param path - Relative path (e.g. "/query"). Prepended with NEXT_PUBLIC_API_URL.
 * @param init - Standard RequestInit options (method, body, headers, etc.).
 *   `signal` is deliberately excluded from the type — apiClient owns the
 *   single AbortController for the whole call. Passing `signal` in an
 *   object LITERAL argument (the common case) is now a compile error via
 *   TypeScript's excess-property check. R2-009 (review correction): that
 *   check does NOT apply to a value already typed as the wider `RequestInit`
 *   (e.g. a variable or a cast) — TypeScript allows the wider type to flow
 *   in structurally. Either way, at RUNTIME apiClient's own
 *   `controller.signal` always wins at the fetch call site (it is spread
 *   last), so a caller-supplied `signal` is silently overridden, never
 *   honoured — exactly like before this change, just with a compile-time
 *   nudge for the literal case.
 * @param timeoutMs - Per-call bound in ms. Defaults to DEFAULT_TIMEOUT_MS;
 *   pass one of the other exported tiers for a slower/faster endpoint.
 * @returns Parsed JSON response body on 2xx.
 * @throws ApiError on non-2xx responses.
 * @throws ApiTimeoutError when the request does not settle within timeoutMs.
 */
export async function apiClient<T = unknown>(
  path: string,
  init: Omit<RequestInit, "signal"> = {},
  timeoutMs: number = DEFAULT_TIMEOUT_MS
): Promise<T> {
  const baseUrl = process.env.NEXT_PUBLIC_API_URL ?? "";
  const url = `${baseUrl}${path}`;

  // Read token from store — NEVER from localStorage
  const token = authStore.getState().accessToken;

  // A FormData body must be sent WITHOUT an explicit Content-Type header so
  // the browser can generate the multipart boundary itself — setting it
  // manually produces a body the server cannot parse (web-source-upload-and-delete,
  // design.md client.ts:57-60). Caller-supplied headers still win either way.
  const isFormData = init.body instanceof FormData;

  const headers: Record<string, string> = {
    ...(isFormData ? {} : { "Content-Type": "application/json" }),
    ...(init.headers as Record<string, string>),
  };

  if (token) {
    headers["Authorization"] = `Bearer ${token}`;
  }

  // One AbortController per apiClient invocation, shared by BOTH fetch sites
  // below (design.md D4). `timedOut` is what makes the abort DISTINGUISHABLE
  // from any other reason `fetch` might reject (e.g. an offline TypeError,
  // which must propagate unwrapped — RESIL-102 regression guard).
  const controller = new AbortController();
  let timedOut = false;
  const timer = setTimeout(() => {
    timedOut = true;
    controller.abort();
  }, timeoutMs);

  try {
    const response = await fetch(url, {
      ...init,
      headers,
      signal: controller.signal,
    });

    if (response.ok) {
      // 204 No Content — return empty
      if (response.status === 204) return undefined as T;
      return (await response.json()) as T;
    }

    // Error handling
    const contentType = response.headers.get("Content-Type") ?? "";

    if (response.status === 401) {
      // Dev auto-login: try a silent refresh + retry the request ONCE before tearing
      // down the session. This avoids the clear()→AuthGuard→/login flicker when the
      // 15-min access token lapses. The proactive timer in oidc.ts usually prevents
      // this, but a throttled background tab can still land on a 401. The retry
      // reuses `controller.signal`, so it inherits the ORIGINAL request's
      // remaining time budget rather than getting a fresh one (design.md D4).
      if (process.env.NEXT_PUBLIC_DEV_AUTOLOGIN === "true" && (await devRenew())) {
        const newToken = authStore.getState().accessToken;
        const retryHeaders = { ...headers };
        if (newToken) retryHeaders["Authorization"] = `Bearer ${newToken}`;
        const retry = await fetch(url, {
          ...init,
          headers: retryHeaders,
          signal: controller.signal,
        });
        if (retry.ok) {
          if (retry.status === 204) return undefined as T;
          return (await retry.json()) as T;
        }
      }
      // Clear auth state. There is NO renewal to attempt any more (design D8): a 401
      // means the session expired or was revoked, and neither is recoverable without a
      // fresh login. clear() drops the store to 'anon', which is what AuthGuard watches
      // to redirect — so the bounce still happens, one layer up.
      //
      // This is a real behaviour CHANGE, not a cleanup: a 401 used to attempt recovery.
      authStore.getState().clear();
      // Throw after handling to allow callers to catch and retry if needed
      throw new ApiError(401, "Unauthorized", "about:blank", "Unauthorized");
    }

    if (response.status === 403) {
      // DO NOT redirect — surface for UI toast (design §2, spec api-client)
      let detail = "Forbidden";
      let type = "about:blank";

      if (contentType.includes("application/problem+json")) {
        try {
          const problem = (await response.json()) as Partial<ProblemDetail>;
          detail = problem.detail ?? "Forbidden";
          type = problem.type ?? "about:blank";
        } catch {
          // ignore parse failure
        }
      }
      throw new ApiError(403, detail, type, "Forbidden");
    }

    // Generic error — parse RFC 7807 if available
    if (contentType.includes("application/problem+json")) {
      try {
        const problem = (await response.json()) as Partial<ProblemDetail>;
        throw new ApiError(
          response.status,
          problem.detail ?? response.statusText,
          problem.type ?? "about:blank",
          problem.title,
          problem as Record<string, unknown>
        );
      } catch (e) {
        if (e instanceof ApiError) throw e;
      }
    }

    throw new ApiError(
      response.status,
      response.statusText || "Unknown error",
      "about:blank"
    );
  } catch (e) {
    // Only a timeout-driven abort becomes ApiTimeoutError — verified by BOTH
    // conditions: the timer fired (`timedOut`) AND the caught error IS the
    // abort's own rejection (`isAbortError`), not merely "the timer happened
    // to fire at some point during this call" (RESIL-002 + RISK-002). Any
    // other rejection (a deliberately-thrown ApiError — e.g. a real 401 that
    // raced a slow, unbounded devRenew() call above — or a raw
    // offline TypeError from fetch itself) propagates exactly as-is —
    // RESIL-102 regression guard.
    if (timedOut && isAbortError(e)) {
      throw new ApiTimeoutError(timeoutMs);
    }
    throw e;
  } finally {
    clearTimeout(timer);
  }
}
