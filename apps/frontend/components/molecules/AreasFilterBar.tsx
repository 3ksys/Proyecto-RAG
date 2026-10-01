/**
 * AreasFilterBar.tsx — Pure presentation molecule.
 *
 * PR6-A-FE, unidad A-FE.1, Figma frame `2411:33336`: buscador + filtro por
 * estado de conexión + botón "+ Nueva área".
 *
 * PURE — mismo patrón que `UsersFilterBar.tsx`: sin hooks, sin store, sin
 * HTTP. El llamante (`AreasList.tsx`) posee el estado del buscador y del
 * filtro.
 */

import { Plus, Search } from "lucide-react";
import type { ConnectionStatusFilter } from "@/lib/areas/areasFilter";

const CONNECTION_STATUS_OPTIONS: Array<{ value: ConnectionStatusFilter; label: string }> = [
  { value: "all", label: "Todas" },
  { value: "complete", label: "Completa" },
  { value: "partial", label: "Parcial" },
  { value: "none", label: "Sin vincular" },
];

export interface AreasFilterBarProps {
  searchTerm: string;
  onSearchTermChange: (value: string) => void;
  connectionStatusFilter: ConnectionStatusFilter;
  onConnectionStatusFilterChange: (value: ConnectionStatusFilter) => void;
  onNewArea: () => void;
}

export function AreasFilterBar({
  searchTerm,
  onSearchTermChange,
  connectionStatusFilter,
  onConnectionStatusFilterChange,
  onNewArea,
}: AreasFilterBarProps) {
  return (
    <div className="flex items-center justify-between gap-6">
      <div className="flex flex-wrap items-end gap-6">
        {/* Outlined search with a leading icon (Figma 2411:33336); the label stays for
            assistive tech only. */}
        <label htmlFor="areas-filter-search" className="sr-only">
          Buscar
        </label>
        <div className="relative">
          <Search
            aria-hidden="true"
            className="pointer-events-none absolute left-3 top-1/2 size-6 -translate-y-1/2 text-muted-foreground"
          />
          <input
            id="areas-filter-search"
            type="text"
            aria-label="Buscar"
            placeholder="Buscar área"
            value={searchTerm}
            onChange={(e) => onSearchTermChange(e.target.value)}
            className="h-[50px] w-[425px] max-w-full rounded border border-input bg-background pl-12 pr-4 text-body-lg text-foreground focus:outline-none focus:ring-2 focus:ring-ring"
          />
        </div>

        {/* Outlined select with its label floating on the top border. */}
        <div className="relative">
          <label
            htmlFor="areas-filter-connection"
            className="absolute -top-2 left-3 bg-background px-1 text-body-sm text-muted-foreground"
          >
            Estado de conexión
          </label>
          <select
            id="areas-filter-connection"
            aria-label="Estado de conexión"
            value={connectionStatusFilter}
            onChange={(e) =>
              onConnectionStatusFilterChange(e.target.value as ConnectionStatusFilter)
            }
            className="h-[50px] w-[210px] rounded border border-input bg-background px-4 text-body-lg text-foreground focus:outline-none focus:ring-2 focus:ring-ring"
          >
            {CONNECTION_STATUS_OPTIONS.map((option) => (
              <option key={option.value} value={option.value}>
                {option.label}
              </option>
            ))}
          </select>
        </div>
      </div>

      <button
        type="button"
        onClick={onNewArea}
        className="flex items-center gap-2 rounded-xl bg-accent px-4 py-2.5 text-label-lg text-accent-foreground"
      >
        <Plus className="size-5" aria-hidden="true" />
        Nueva área
      </button>
    </div>
  );
}
