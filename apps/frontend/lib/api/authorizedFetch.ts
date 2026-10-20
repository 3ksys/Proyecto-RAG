/**
 * authorizedFetch.ts — the bearer + 401 half of `apiClient`, extracted so the SSE
 * reader of `POST /query/stream` (`queryStream.ts`) authenticates EXACTLY like every
 * other request (design.md D9, chat-query
 * §el-cliente-consume-el-stream-con-timeout-de-inactividad-y-cae-a-json).
 *
 * Two pieces, both used by `apiClient` and by `streamQuery`:
 *   - `authorizedFetch(path, init)`: prepends NEXT_PUBLIC_API_URL, attaches
 *     `Authorization: Bearer <token>` from `authStore` (never localStorage), and on
 *     401 runs the dev-autologin retry ONCE before clearing the session and throwing
 *     `ApiError(401)`. Any other response — ok or not — is returned untouched: the
 *     caller decides how to read a 2xx (JSON vs a stream body).
 *   - `throwForErrorResponse(response)`: the non-2xx mapping (403 without redirect,
 *     RFC 7807 problem+json, generic fallback) into `ApiError`.
 *
 * Timeouts are NOT here: `apiClient` bounds a whole request with a tier, while a
 * stream is bounded by inactivity, not by total time (D1). Each caller passes its own
 * `signal` in `init`, and the 401 retry reuses it so it inherits the caller's budget.
 *
 * Architectural boundary: lib/api only — components MUST NOT import this file.
 */

import { authStore } from "@/stores/authStore";
import { devRenew } from "@/lib/auth/oidc";
import { ApiError } from "@/lib/api/client";
import type { ProblemDetail } from "@/types/api";

function buildHeaders(init: RequestInit): Record<string, string> {
  // A FormData body must be sent WITHOUT an explicit Content-Type header so the
  // browser can generate the multipart boundary itself (web-source-upload-and-delete).
  // Caller-supplied headers still win either way.
  const isFormData = init.body instanceof FormData;
  const headers: Record<string, string> = {
    ...(isFormData ? {} : { "Content-Type": "application/json" }),
    ...(init.headers as Record<string, string>),
  };
  // Read token from store — NEVER from localStorage
  const token = authStore.getState().accessToken;
  if (token) {
    headers["Authorization"] = `Bearer ${token}`;
  }
  return headers;
}

export async function authorizedFetch(path: string, init: RequestInit = {}): Promise<Response> {
  const baseUrl = process.env.NEXT_PUBLIC_API_URL ?? "";
  const url = `${baseUrl}${path}`;
  const headers = buildHeaders(init);

  const response = await fetch(url, { ...init, headers });
  if (response.status !== 401) return response;

  // Dev auto-login: try a silent refresh + retry the request ONCE before tearing
  // down the session. This avoids the clear()→AuthGuard→/login flicker when the
  // 15-min access token lapses. The retry reuses the caller's `signal`, so it
  // inherits the ORIGINAL request's remaining time budget rather than getting a
  // fresh one (design.md D4 of sources-debt-paydown).
  if (process.env.NEXT_PUBLIC_DEV_AUTOLOGIN === "true" && (await devRenew())) {
    const newToken = authStore.getState().accessToken;
    const retryHeaders = { ...headers };
    if (newToken) retryHeaders["Authorization"] = `Bearer ${newToken}`;
    const retry = await fetch(url, { ...init, headers: retryHeaders });
    if (retry.ok) return retry;
  }
  // Clear auth state. There is NO renewal to attempt any more (design D8): a 401
  // means the session expired or was revoked, and neither is recoverable without a
  // fresh login. clear() drops the store to 'anon', which is what AuthGuard watches
  // to redirect — so the bounce still happens, one layer up.
  authStore.getState().clear();
  throw new ApiError(401, "Unauthorized", "about:blank", "Unauthorized");
}

export async function throwForErrorResponse(response: Response): Promise<never> {
  const contentType = response.headers.get("Content-Type") ?? "";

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

  throw new ApiError(response.status, response.statusText || "Unknown error", "about:blank");
}

/**
 * The SAME `ApiError` for an HTTP problem body and for a stream `error` event (whose
 * `data` is that body, D1), so a component maps both with one code path (chat-query
 * §un-evento-error-se-maneja-igual-que-el-error-http-equivalente).
 */
export function problemToApiError(
  problem: Partial<ProblemDetail>,
  fallbackStatus: number,
  fallbackDetail = ""
): ApiError {
  return new ApiError(
    problem.status ?? fallbackStatus,
    problem.detail ?? fallbackDetail,
    problem.type ?? "about:blank",
    problem.title,
    problem as Record<string, unknown>
  );
}
