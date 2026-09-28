/**
 * SourcesPanel.retry-integration.test.tsx — the panel's "Reintentar" wired to the REAL
 * `useSourcesOfCollections` (RELIABILITY-002).
 *
 * `SourcesPanel.test.tsx` mocks the whole `useSources` module, so each collection's
 * `refetch` there is a spy: it proves the panel calls the right spy, never that the
 * hook's `refetch` re-requests only that collection. Here only the HTTP boundary
 * (`apiClient`) is mocked, so a hook whose `refetch` re-requested every query would put
 * extra paths on the wire and fail this test.
 *
 * Spec: sources-management §union-de-fuentes-por-coleccion-con-fallo-parcial-visible
 */

import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { useState } from "react";
import type { ReactNode } from "react";
import type { SourceSummary } from "@/types/api";

// The spy is hoisted and handed to the factory, so the test never imports
// `@/lib/api/client` — that import trips the `components/ -> lib/api/client` lint boundary.
const { apiClient } = vi.hoisted(() => ({
  apiClient: vi.fn<(path: string) => Promise<unknown>>(),
}));
vi.mock("@/lib/api/client", () => ({ apiClient }));
vi.mock("@/lib/api/useDeleteSource", () => ({
  useDeleteSource: vi.fn(() => ({ mutate: vi.fn(), isPending: false, reset: vi.fn() })),
}));
vi.mock("@/lib/auth/useCan", () => ({
  useCan: vi.fn(() => false),
  useIsAdminSubject: vi.fn(() => false),
}));

import { SourcesPanel } from "@/components/organisms/SourcesPanel";

const TIENDA = { id: "c1", name: "Tienda Nube" };
const OTRO = { id: "c2", name: "Otro Proyecto" };
const LEGALES = { id: "c3", name: "Legales" };

const SOURCES: Record<string, SourceSummary[]> = {
  c1: [
    { id: "src-1", name: "Meeting Notes Q1", type: "manual", status: "completed", chunk_count: 12 },
  ],
  c2: [
    { id: "src-2", name: "Drive Folder", type: "google_drive", status: "queued", chunk_count: 0 },
  ],
  c3: [
    { id: "src-3", name: "Contrato Marco", type: "manual", status: "completed", chunk_count: 4 },
  ],
};

function Wrapper({ children }: { children: ReactNode }) {
  const [client] = useState(
    () =>
      new QueryClient({
        defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
      })
  );
  return <QueryClientProvider client={client}>{children}</QueryClientProvider>;
}

function requestedPaths(): string[] {
  return apiClient.mock.calls.map((call) => call[0]);
}

describe("SourcesPanel + useSourcesOfCollections — retry", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("test_sources_panel_retry_re_requests_only_the_failed_collection_through_the_real_hook", async () => {
    const user = userEvent.setup();
    let c2Fails = true;
    apiClient.mockImplementation(async (path: string) => {
      const id = path.split("/")[2];
      if (id === "c2" && c2Fails) throw new Error("boom");
      return { sources: SOURCES[id] };
    });

    render(
      <Wrapper>
        <SourcesPanel collections={[TIENDA, OTRO, LEGALES]} />
      </Wrapper>
    );

    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent("Otro Proyecto");
    expect(screen.getByText("Meeting Notes Q1")).toBeInTheDocument();
    expect(screen.getByText("Contrato Marco")).toBeInTheDocument();
    expect([...requestedPaths()].sort()).toEqual([
      "/collections/c1/sources",
      "/collections/c2/sources",
      "/collections/c3/sources",
    ]);

    c2Fails = false;
    await user.click(within(alert).getByRole("button", { name: "Reintentar" }));

    expect(await screen.findByText("Drive Folder")).toBeInTheDocument();
    await waitFor(() => expect(screen.queryByRole("alert")).not.toBeInTheDocument());
    // Exactly ONE more request, and it is the failed collection's. The healthy
    // collections are not re-requested.
    expect(requestedPaths()).toHaveLength(4);
    expect(requestedPaths()[3]).toBe("/collections/c2/sources");
  });
});
