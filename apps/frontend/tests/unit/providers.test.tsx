/**
 * providers.test.tsx — new (Phase 3, task 3.2). Strict TDD RED first.
 *
 * Req: single-query-client-for-app. The root `QueryClient` mounted in
 * `app/providers.tsx` is the app's ONLY TanStack Query cache (chat/page.tsx's nested
 * one is retired in the same task list, task 3.3). This asserts the root client's
 * `defaultOptions` carry both the pre-existing `queries.staleTime` and the
 * `mutations.retry: false` that used to live only in the retired nested provider.
 *
 * Spec: single-query-client-for-app
 *
 * Also (sesion-multipestana-y-proyectos-admin, frontend-auth delta):
 * auth-guard-redirige-no-autenticados (MODIFIED)
 *   Scenario: con Providers y sin token, el guard no redirige antes de vencer la espera del handoff
 *     _Verificación vitest:_ `test_providers_and_guard_wait_for_the_handoff_before_redirecting`
 */

import { describe, it, expect, vi, beforeEach, afterEach } from "vitest";
import { render, screen, act } from "@testing-library/react";
import { useQueryClient } from "@tanstack/react-query";
import Providers from "@/app/providers";
import AuthGuard from "@/components/organisms/AuthGuard";
import { authStore } from "@/stores/authStore";
import { HANDOFF_CHANNEL_NAME, HANDOFF_WAIT_MS } from "@/lib/auth/sessionHandoff";

vi.mock("@/lib/auth/oidc", () => ({
}));

const mockReplace = vi.fn();

vi.mock("next/navigation", () => ({
  useRouter: () => ({ replace: mockReplace, push: vi.fn() }),
}));

/**
 * A `BroadcastChannel` stand-in with nobody else on the bus: records what this tab
 * posts and whether it was closed. Installed as the GLOBAL, so `Providers` runs the
 * handoff through its real default channel factory.
 */
class FakeBroadcastChannel {
  static instances: FakeBroadcastChannel[] = [];
  onmessage: ((event: MessageEvent) => void) | null = null;
  posted: unknown[] = [];
  closed = false;
  constructor(public name: string) {
    FakeBroadcastChannel.instances.push(this);
  }
  postMessage(message: unknown): void {
    this.posted.push(message);
  }
  close(): void {
    this.closed = true;
  }
}

beforeEach(() => {
  FakeBroadcastChannel.instances = [];
  vi.stubGlobal("BroadcastChannel", FakeBroadcastChannel);
  sessionStorage.clear();
  authStore.setState({ accessToken: null, claims: null, status: "anon" });
  mockReplace.mockClear();
});

afterEach(() => {
  vi.useRealTimers();
  vi.unstubAllGlobals();
});

function DefaultOptionsProbe() {
  const queryClient = useQueryClient();
  const defaultOptions = queryClient.getDefaultOptions();
  return (
    <pre data-testid="default-options">
      {JSON.stringify({
        staleTime: defaultOptions.queries?.staleTime,
        mutationsRetry: defaultOptions.mutations?.retry,
      })}
    </pre>
  );
}

describe("app/providers.tsx — single root QueryClient", () => {
  it("test_root_query_client_has_stale_time_and_mutations_retry_false", () => {
    render(
      <Providers locale="es" messages={{}}>
        <DefaultOptionsProbe />
      </Providers>
    );

    const probe = screen.getByTestId("default-options");
    const parsed = JSON.parse(probe.textContent ?? "{}");
    expect(parsed.staleTime).toBe(60 * 1000);
    expect(parsed.mutationsRetry).toBe(false);
  });
});

describe("app/providers.tsx — the session handoff", () => {
  it("test_providers_and_guard_wait_for_the_handoff_before_redirecting", async () => {
    vi.useFakeTimers();
    const view = render(
      <Providers locale="es" messages={{}}>
        <AuthGuard>
          <div data-testid="protected-content">Protected</div>
        </AuthGuard>
      </Providers>
    );

    // The guard's effect ran FIRST (child before parent) and saw `anon`; its deferred
    // redirect re-reads the store, and by then the handoff already put `authenticating`.
    const [channel] = FakeBroadcastChannel.instances;
    expect(channel?.name).toBe(HANDOFF_CHANNEL_NAME);
    expect(channel?.posted).toEqual([
      expect.objectContaining({ v: 1, type: "session-request" }),
    ]);

    await act(async () => {
      await vi.advanceTimersByTimeAsync(HANDOFF_WAIT_MS - 1);
    });
    expect(authStore.getState().status).toBe("authenticating");
    expect(screen.getByTestId("auth-spinner")).toBeInTheDocument();
    expect(mockReplace).not.toHaveBeenCalled();

    // Nobody answered: the wait expires, the store goes `anon`, the guard redirects.
    await act(async () => {
      await vi.advanceTimersByTimeAsync(1);
    });
    await act(async () => {
      await vi.advanceTimersByTimeAsync(0);
    });
    expect(authStore.getState().status).toBe("anon");
    expect(mockReplace).toHaveBeenCalledWith("/login");
    expect(screen.queryByTestId("protected-content")).not.toBeInTheDocument();

    // Unmounting runs the effect's cleanup: `stop()` closes the channel.
    view.unmount();
    expect(channel?.closed).toBe(true);
  });
});
