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
 */

import { describe, it, expect, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import { useQueryClient } from "@tanstack/react-query";
import Providers from "@/app/providers";

vi.mock("@/lib/auth/oidc", () => ({
  silentRenew: vi.fn().mockResolvedValue(undefined),
}));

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
