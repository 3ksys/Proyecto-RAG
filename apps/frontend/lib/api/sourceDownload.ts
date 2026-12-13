/**
 * sourceDownload.ts — `GET /sources/{source_id}/download` as a plain function
 * (inventario-documentos-por-cliente, chat-query
 * §la-descarga-desde-el-chat-se-cancela-al-desmontar).
 *
 * NOT a `useMutation`: a per-call `mutate` callback is dropped by the next `mutate`, and
 * a hook-level `onSuccess` survives the component's unmount — either would let a
 * download that resolves after the chat is gone still save a file. The caller owns an
 * `AbortController` (one per download, aborted in its unmount cleanup) and passes its
 * `signal`; this function re-checks `signal.aborted` AFTER the body resolves, because an
 * already-received response can finish reading after the abort and `fetch` no longer
 * rejects for it. If aborted, no object URL is ever created.
 *
 * Authentication is `authorizedFetch`'s (bearer from `authStore`, never localStorage).
 * Every denial is the same 404 problem+json (D16, no existence oracle) and a 429 carries
 * `Retry-After` seconds, exposed to the component as `problem.retry_after_s`.
 *
 * Architectural boundary: lib/api only — components import `downloadSource`, never
 * `authorizedFetch`/`client`.
 */

import { authorizedFetch, throwForErrorResponse } from "@/lib/api/authorizedFetch";
import { ApiError } from "@/lib/api/client";

/** Used when the server names no usable file. */
const DEFAULT_FILENAME = "documento";

/**
 * The file name from `Content-Disposition`: `filename*` (RFC 5987, percent-encoded
 * UTF-8) wins over `filename`; anything unusable falls through to the safe default.
 * Only the basename is kept and control characters are dropped, so the name can never
 * carry a path into `<a download>`.
 */
export function filenameFromContentDisposition(header: string | null): string {
  if (!header) return DEFAULT_FILENAME;
  const extended = /filename\*\s*=\s*([^;]+)/i.exec(header);
  if (extended) {
    const value = extended[1].trim().replace(/^[^']*'[^']*'/, "");
    try {
      const name = sanitizeFilename(decodeURIComponent(value));
      if (name) return name;
    } catch {
      // malformed percent-encoding: fall back to `filename`
    }
  }
  const plain = /filename\s*=\s*(?:"([^"]*)"|([^;]+))/i.exec(header);
  if (plain) {
    const name = sanitizeFilename((plain[1] ?? plain[2]).trim());
    if (name) return name;
  }
  return DEFAULT_FILENAME;
}

function sanitizeFilename(raw: string): string {
  // eslint-disable-next-line no-control-regex
  const cleaned = raw.replace(/[\u0000-\u001f\u007f]/g, "");
  const basename = cleaned.split(/[\\/]/).pop() ?? "";
  return basename.trim();
}

/** Re-raises a 429 with its `Retry-After` seconds so the caller can word the wait. */
async function throwDownloadError(response: Response): Promise<never> {
  const retryAfter = Number.parseInt(response.headers.get("Retry-After") ?? "", 10);
  try {
    await throwForErrorResponse(response);
  } catch (error) {
    if (error instanceof ApiError && error.status === 429 && Number.isFinite(retryAfter)) {
      throw new ApiError(error.status, error.detail, error.type, error.title, {
        ...(error.problem ?? {}),
        retry_after_s: retryAfter,
      });
    }
    throw error;
  }
  throw new Error("unreachable"); // throwForErrorResponse always throws
}

/**
 * Downloads the original file of a source and hands it to the browser as a save.
 * Resolves without saving anything when `signal` was aborted; rejects with `ApiError`
 * (404 for every denial, 429 with `problem.retry_after_s`, other statuses as RFC 7807)
 * or with the `AbortError` of an aborted request.
 */
export async function downloadSource(sourceId: string, signal: AbortSignal): Promise<void> {
  const response = await authorizedFetch(`/sources/${encodeURIComponent(sourceId)}/download`, {
    method: "GET",
    signal,
  });
  if (!response.ok) await throwDownloadError(response);

  const blob = await response.blob();
  // The owner is gone: the body may still arrive, but nothing may be saved.
  if (signal.aborted) return;

  const filename = filenameFromContentDisposition(response.headers.get("Content-Disposition"));
  const url = URL.createObjectURL(blob);
  try {
    const anchor = document.createElement("a");
    anchor.href = url;
    anchor.download = filename;
    anchor.style.display = "none";
    document.body.appendChild(anchor);
    anchor.click();
    anchor.remove();
  } finally {
    URL.revokeObjectURL(url);
  }
}
