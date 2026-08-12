/**
 * client.ts — The ONLY module that makes fetch calls to the backend.
 *
 * Design §3 (AD-B6-1): fetch wrapper that:
 * 1. Prepends NEXT_PUBLIC_API_URL to every path
 * 2. Attaches Authorization: Bearer <token> from authStore (reads directly from store)
 * 3. Parses RFC 7807 application/problem+json error responses -> ApiError
 * 4. On HTTP 401: calls authStore.clear() + silentRenew()
 * 5. On HTTP 403: throws ApiError (does NOT redirect — UI shows toast)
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
import { silentRenew, devRenew } from "@/lib/auth/oidc";
import type { ProblemDetail } from "@/types/api";

// ---------------------------------------------------------------------------
// ApiError — thrown for all non-2xx HTTP responses
// ---------------------------------------------------------------------------

export class ApiError extends Error {
  constructor(
    public readonly status: number,
    public readonly detail: string,
    public readonly type: string = "about:blank",
    public readonly title?: string
  ) {
    super(`HTTP ${status}: ${detail}`);
    this.name = "ApiError";
  }
}

// ---------------------------------------------------------------------------
// apiClient — typed fetch wrapper
// ---------------------------------------------------------------------------

/**
 * Makes an HTTP request to the backend API.
 *
 * @param path - Relative path (e.g. "/query"). Prepended with NEXT_PUBLIC_API_URL.
 * @param init - Standard RequestInit options (method, body, headers, etc.).
 * @returns Parsed JSON response body on 2xx.
 * @throws ApiError on non-2xx responses.
 */
export async function apiClient<T = unknown>(
  path: string,
  init: RequestInit = {}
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

  const response = await fetch(url, {
    ...init,
    headers,
  });

  if (response.ok) {
    // 204 No Content — return empty
    if (response.status === 204) return undefined as T;
    return response.json() as Promise<T>;
  }

  // Error handling
  const contentType = response.headers.get("Content-Type") ?? "";

  if (response.status === 401) {
    // Dev auto-login: try a silent refresh + retry the request ONCE before tearing
    // down the session. This avoids the clear()→AuthGuard→/login flicker when the
    // 15-min access token lapses. The proactive timer in oidc.ts usually prevents
    // this, but a throttled background tab can still land on a 401.
    if (process.env.NEXT_PUBLIC_DEV_AUTOLOGIN === "true" && (await devRenew())) {
      const newToken = authStore.getState().accessToken;
      const retryHeaders = { ...headers };
      if (newToken) retryHeaders["Authorization"] = `Bearer ${newToken}`;
      const retry = await fetch(url, { ...init, headers: retryHeaders });
      if (retry.ok) {
        if (retry.status === 204) return undefined as T;
        return retry.json() as Promise<T>;
      }
    }
    // Clear auth state and attempt silent renewal
    authStore.getState().clear();
    await silentRenew();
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
        problem.title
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
}
