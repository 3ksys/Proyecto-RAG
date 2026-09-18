/**
 * SourceSyncStateRefresh.test.tsx — drive-shared-drive-sync, task 3.8/3.9.
 *
 * Spec requirement `tabla-de-fuentes-una-columna-un-hecho`:
 *
 *   "El valor mostrado MUST leerse del servidor (invalidación de query o
 *    polling) y MUST NOT derivarse de un callback de mutación: el sync es
 *    diferido y la fila puede no estar montada cuando resuelve. El refresco
 *    MUST NOT depender de navegar a la misma ruta — un `<Link>` a la URL actual
 *    no produce cambio de estado."
 *
 * WHY THIS IS ITS OWN FILE AND NOT A CASE IN SourceTableRow.test.tsx. The row is
 * a PURE molecule: it renders the prop it is given and could not read a mutation
 * callback if it wanted to. The property under test is about the DATA PATH —
 * that the new value arrives by refetch — so it needs the hook, a QueryClient
 * and a server that answers differently the second time. Asserting it against
 * the pure row would prove nothing about where the value came from.
 *
 * Two measured hazards in this repo motivate the requirement, and both are the
 * reason the test drives the change with ZERO mutations in play:
 *   - TanStack's hook-level `onSuccess` SURVIVES UNMOUNT, which already cost a
 *     CRITICAL here; a cell built on it updates a row that is gone and misses
 *     the one that is showing.
 *   - a `<Link>` to the CURRENT url produces no state change at all ("Nueva
 *     consulta", reported twice).
 */

import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { SourceTableRow } from "@/components/molecules/SourceTableRow";
import { useSources } from "@/lib/api/useSources";
import { apiClient } from "@/lib/api/client";
import type { ListSourcesResponse, SourceSummary, SyncStatus } from "@/types/api";

vi.mock("@/lib/api/client", () => ({
  apiClient: vi.fn(),
}));

const COLLECTION_ID = "col-1";

function sourceWith(syncStatus: SyncStatus): SourceSummary {
  return {
    id: "src-1",
    name: "Acuerdo marco",
    type: "google_drive",
    status: "completed",
    chunk_count: 4,
    sync_status: syncStatus,
    relative_path: "Contratos/acuerdo.docx",
  };
}

/** The smallest consumer that reads the list and renders the cell under test. */
function SourcesTableHarness() {
  const { data } = useSources(COLLECTION_ID);
  if (!data) {
    return <p>cargando</p>;
  }
  return (
    <table>
      <tbody>
        {data.map((source) => (
          <SourceTableRow key={source.id} source={source} collectionName="Tienda Nube" />
        ))}
      </tbody>
    </table>
  );
}

function makeClient() {
  return new QueryClient({
    defaultOptions: { queries: { retry: false, staleTime: 0 } },
  });
}

describe("el estado de sync se refresca desde el servidor", () => {
  beforeEach(() => {
    vi.mocked(apiClient).mockReset();
  });

  it("test_sync_state_refreshes_by_query_invalidation_not_by_mutation_callback", async () => {
    // The server answers `synced` first and `suspended_by_move` after somebody
    // moved the file in Drive — a change produced OUTSIDE this client, which is
    // exactly the case a mutation callback can never observe.
    vi.mocked(apiClient)
      .mockResolvedValueOnce({ sources: [sourceWith("synced")] } satisfies ListSourcesResponse)
      .mockResolvedValueOnce({
        sources: [sourceWith("suspended_by_move")],
      } satisfies ListSourcesResponse);

    const queryClient = makeClient();
    render(
      <QueryClientProvider client={queryClient}>
        <SourcesTableHarness />
      </QueryClientProvider>
    );

    await waitFor(() => {
      expect(screen.getByTestId("sincronizacion-cell")).toHaveTextContent("Sincronizada");
    });

    // NOTHING is mutated here: no useMutation, no onSuccess, no navigation.
    // The only thing that happens is the query being invalidated.
    await queryClient.invalidateQueries({ queryKey: ["sources", COLLECTION_ID] });

    await waitFor(() => {
      expect(screen.getByTestId("sincronizacion-cell")).toHaveTextContent(
        "Suspendida por movimiento"
      );
    });
    // The refetch really happened — the new text did not come from a cache
    // rewrite or a re-render of the same payload.
    expect(vi.mocked(apiClient)).toHaveBeenCalledTimes(2);
  });

  it("test_sync_state_does_not_change_without_a_refetch", async () => {
    // Triangulation, and the half that makes the test above mean something:
    // with the server still answering `synced`, a re-render on its own moves
    // nothing. Without this case, a cell hardcoded to the second label would
    // pass the first test.
    vi.mocked(apiClient).mockResolvedValue({
      sources: [sourceWith("synced")],
    } satisfies ListSourcesResponse);

    const queryClient = makeClient();
    const { rerender } = render(
      <QueryClientProvider client={queryClient}>
        <SourcesTableHarness />
      </QueryClientProvider>
    );

    await waitFor(() => {
      expect(screen.getByTestId("sincronizacion-cell")).toHaveTextContent("Sincronizada");
    });

    rerender(
      <QueryClientProvider client={queryClient}>
        <SourcesTableHarness />
      </QueryClientProvider>
    );

    expect(screen.getByTestId("sincronizacion-cell")).toHaveTextContent("Sincronizada");
    expect(screen.getByTestId("sincronizacion-cell")).not.toHaveTextContent(
      "Suspendida por movimiento"
    );
  });
});
