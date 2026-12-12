/**
 * sourceDownload.test.ts — `downloadSource` (Strict TDD, RED first).
 *
 * Change: inventario-documentos-por-cliente. Spec: chat-query
 * §la-descarga-desde-el-chat-se-cancela-al-desmontar. Plain function, no `useMutation`:
 * a per-call mutate callback is dropped by the next mutate, and a hook-level `onSuccess`
 * outlives the component — the caller's own `AbortController` is the only cancel path.
 */

import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { authStore } from "@/stores/authStore";
import { downloadSource } from "@/lib/api/sourceDownload";

vi.mock("@/lib/auth/oidc", () => ({
  devRenew: vi.fn(),
  login: vi.fn(),
  logout: vi.fn(),
  handleCallback: vi.fn(),
}));

const SOURCE_ID = "3f2c1a9e-0b1d-4c2e-9f00-123456789abc";

let createObjectURL: ReturnType<typeof vi.fn>;
let revokeObjectURL: ReturnType<typeof vi.fn>;
let clicks: Array<{ download: string; href: string }>;

beforeEach(() => {
  authStore.setState({ accessToken: "tok-123" } as never);
  createObjectURL = vi.fn(() => "blob:fake-1");
  revokeObjectURL = vi.fn();
  Object.defineProperty(URL, "createObjectURL", { configurable: true, value: createObjectURL });
  Object.defineProperty(URL, "revokeObjectURL", { configurable: true, value: revokeObjectURL });
  clicks = [];
  vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(function (this: HTMLAnchorElement) {
    clicks.push({ download: this.download, href: this.href });
  });
});

afterEach(() => {
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
});

function fileResponse(headers: Record<string, string>): Response {
  return new Response(new Blob(["contenido"]), { status: 200, headers });
}

describe("downloadSource", () => {
  it("test_download_source_uses_the_server_filename_and_revokes_the_object_url", async () => {
    const fetchMock = vi.fn().mockResolvedValue(
      fileResponse({
        "Content-Disposition":
          "attachment; filename=\"BRD.pdf\"; filename*=UTF-8''BRD%20L%C3%B3pez.pdf",
      })
    );
    vi.stubGlobal("fetch", fetchMock);

    await downloadSource(SOURCE_ID, new AbortController().signal);

    const [url, init] = fetchMock.mock.calls[0] as [string, RequestInit];
    expect(url).toBe(`/sources/${SOURCE_ID}/download`);
    expect((init.headers as Record<string, string>).Authorization).toBe("Bearer tok-123");
    expect(clicks).toEqual([{ download: "BRD López.pdf", href: "blob:fake-1" }]);
    expect(createObjectURL).toHaveBeenCalledTimes(1);
    expect(revokeObjectURL).toHaveBeenCalledTimes(1);
    expect(revokeObjectURL).toHaveBeenCalledWith("blob:fake-1");
    // the temporary anchor does not stay in the document
    expect(document.querySelector("a[download]")).toBeNull();
  });

  it("test_download_source_falls_back_to_filename_then_to_a_safe_default", async () => {
    vi.stubGlobal(
      "fetch",
      vi
        .fn()
        .mockResolvedValueOnce(fileResponse({ "Content-Disposition": 'attachment; filename="plano.xlsx"' }))
        .mockResolvedValueOnce(fileResponse({}))
        .mockResolvedValueOnce(
          fileResponse({ "Content-Disposition": "attachment; filename*=UTF-8''..%2F..%2Fetc%2Fpasswd" })
        )
    );
    const { signal } = new AbortController();
    await downloadSource(SOURCE_ID, signal);
    await downloadSource(SOURCE_ID, signal);
    await downloadSource(SOURCE_ID, signal);
    expect(clicks[0].download).toBe("plano.xlsx");
    expect(clicks[1].download).toBe("documento");
    // a path-looking server name keeps only its basename
    expect(clicks[2].download).toBe("passwd");
  });

  it("test_unmount_during_download_never_creates_the_object_url", async () => {
    let release: (r: Response) => void = () => {};
    vi.stubGlobal(
      "fetch",
      vi.fn().mockReturnValue(new Promise<Response>((res) => (release = res)))
    );
    const controller = new AbortController();
    const pending = downloadSource(SOURCE_ID, controller.signal);

    // the owner unmounts while the request is in flight, then the body still arrives
    controller.abort();
    release(fileResponse({ "Content-Disposition": 'attachment; filename="x.pdf"' }));
    await pending;

    expect(createObjectURL).not.toHaveBeenCalled();
    expect(clicks).toEqual([]);
    expect(revokeObjectURL).not.toHaveBeenCalled();
  });

  it("test_download_source_throws_the_api_error_and_carries_retry_after_on_429", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValueOnce(
        new Response(JSON.stringify({ type: "about:blank", title: "Too Many Requests", status: 429, detail: "x" }), {
          status: 429,
          headers: { "Content-Type": "application/problem+json", "Retry-After": "42" },
        })
      )
    );
    await expect(downloadSource(SOURCE_ID, new AbortController().signal)).rejects.toMatchObject({
      name: "ApiError",
      status: 429,
      problem: { retry_after_s: 42 },
    });
    expect(createObjectURL).not.toHaveBeenCalled();
  });
});
