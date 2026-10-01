/**
 * AreasList.tsx — Organism: la pantalla de lista de Áreas (PR6-A-FE, unidad
 * A-FE.1, Figma frame `2411:33336`).
 *
 * Consume `useAreas()` (`GET /areas`, AMPLIADO con `folders_linked_count` —
 * api-endpoints §get-areas-catalogo-asignable-con-niveles-y-subareas, "cada
 * Área lleva su estado de conexión de carpetas") y `useCreateArea()`
 * (`POST /areas`) para "+ Nueva área".
 *
 * BUSCADOR Y FILTRO SON CLIENT-SIDE, IGUAL QUE `GET /users`
 * ------------------------------------------------------------
 * `GET /areas` no tiene ningún query param de filtrado — el mismo motivo que
 * `UsersPage.tsx` filtra client-side. `lib/areas/areasFilter.ts` concentra la
 * lógica pura.
 *
 * ORDEN POR COLUMNA (areas-eliminar-y-ordenar, G3)
 * --------------------------------------------------
 * Se ordena DESPUÉS del buscador y del filtro, sobre la lista completa (no
 * paginada) con `lib/areas/areasSort.ts`. Dos estados por columna, Nombre
 * ascendente al entrar, sin persistir. Cada encabezado ordenable es un
 * `SortHeaderButton` dentro de un `<th>` con `aria-sort`; la columna de la
 * flecha no tiene datos y no lo declara.
 *
 * `app/(app)/areas/page.tsx` es sólo el shell de ruta; toda la composición
 * vive acá para que el harness dirigido (`npm run test -- AreasList`)
 * apunte a un módulo con nombre estable, mismo patrón que
 * `UsersPage`/`UsersTableSection`.
 *
 * Container-presentational: este organismo lee hooks/estado; `AreasFilterBar`
 * y `AreaTableRow` son moléculas puras.
 */

"use client";

import { useState } from "react";
import { useAreas } from "@/lib/api/useAreas";
import { useCreateArea } from "@/lib/api/useCreateArea";
import { Spinner } from "@/components/atoms/Spinner";
import { AreasFilterBar } from "@/components/molecules/AreasFilterBar";
import { AreaTableRow } from "@/components/molecules/AreaTableRow";
import { SortHeaderButton, ariaSortFor } from "@/components/molecules/SortHeaderButton";
import { NewAreaModal } from "@/components/organisms/NewAreaModal";
import {
  filterAreasByConnectionStatus,
  filterAreasBySearchTerm,
} from "@/lib/areas/areasFilter";
import type { ConnectionStatusFilter } from "@/lib/areas/areasFilter";
import { DEFAULT_AREAS_SORT, sortAreas, toggleAreasSort } from "@/lib/areas/areasSort";
import type { AreaSortKey, AreasSortState } from "@/lib/areas/areasSort";
import type { CreateAreaRequest } from "@/types/api";

const SORTABLE_COLUMNS: Array<{ key: AreaSortKey; label: string }> = [
  { key: "name", label: "Nombre" },
  { key: "subareas", label: "Subáreas" },
  { key: "connection", label: "Estado de conexión" },
];

export function AreasList() {
  const { data: areas, isLoading, isError } = useAreas();
  const createAreaMutation = useCreateArea();

  const [searchTerm, setSearchTerm] = useState("");
  const [connectionStatusFilter, setConnectionStatusFilter] =
    useState<ConnectionStatusFilter>("all");
  const [newAreaOpen, setNewAreaOpen] = useState(false);
  const [sort, setSort] = useState<AreasSortState>(DEFAULT_AREAS_SORT);

  const bySearch = filterAreasBySearchTerm(areas ?? [], searchTerm);
  const filtered = filterAreasByConnectionStatus(bySearch, connectionStatusFilter);
  const sorted = sortAreas(filtered, sort);

  async function handleCreateArea(input: CreateAreaRequest) {
    try {
      await createAreaMutation.mutateAsync(input);
    } catch (err) {
      const status = (err as { status?: number } | null)?.status;
      if (status === 409) {
        throw new Error("Ya existe un área con ese nombre.");
      }
      if (status === 403) {
        throw new Error("No tenés permisos para crear áreas.");
      }
      throw new Error("No se pudo crear el área. Intentá de nuevo.");
    }
  }

  // `min-h-full`, not `min-h-screen` — same fix and same reason as
  // `users/page.tsx`. Guarded by
  // `tests/unit/no-viewport-height-in-app-shell-pages.test.ts`.
  return (
    <main className="flex min-h-full flex-col gap-6 py-8">
      <div>
        <h1 className="text-headline-md text-foreground">Áreas</h1>
        <p className="text-title-md text-foreground">
          Visualiza y administra las áreas de la organización
        </p>
      </div>

      <AreasFilterBar
        searchTerm={searchTerm}
        onSearchTermChange={setSearchTerm}
        connectionStatusFilter={connectionStatusFilter}
        onConnectionStatusFilterChange={setConnectionStatusFilter}
        onNewArea={() => setNewAreaOpen(true)}
      />

      {isLoading && (
        <div className="flex items-center gap-2 rounded-lg bg-card p-4 shadow-sm border border-border">
          <Spinner label="Cargando áreas..." />
          <span className="text-xs text-muted-foreground">Cargando…</span>
        </div>
      )}

      {!isLoading && isError && (
        <p role="alert" className="rounded-md bg-destructive/10 border border-destructive/30 p-3 text-sm text-destructive">
          No pudimos cargar las áreas. Intentá de nuevo más tarde.
        </p>
      )}

      {!isLoading && !isError && (
        // Surface container, radius 8, p16, container shadow (rebrand-tekiio-ui).
        <div className="rounded-lg bg-card p-4 shadow-container">
        <table className="w-full border-collapse">
          <thead>
            <tr>
              {SORTABLE_COLUMNS.map((column) => {
                const direction = sort.key === column.key ? sort.direction : null;
                return (
                  <th
                    key={column.key}
                    scope="col"
                    aria-sort={ariaSortFor(true, direction)}
                    className="border-b border-border px-4 py-5 text-left text-label-md text-muted-foreground"
                  >
                    <SortHeaderButton
                      label={column.label}
                      direction={direction}
                      onToggle={() => setSort((current) => toggleAreasSort(current, column.key))}
                    />
                  </th>
                );
              })}
              <th className="w-[64px] border-b border-border p-4" />
            </tr>
          </thead>
          <tbody>
            {sorted.map((area) => (
              <AreaTableRow key={area.id} area={area} />
            ))}
          </tbody>
        </table>
        </div>
      )}

      <NewAreaModal
        open={newAreaOpen}
        onOpenChange={setNewAreaOpen}
        onCreateArea={handleCreateArea}
      />
    </main>
  );
}
