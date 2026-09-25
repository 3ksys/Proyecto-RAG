/**
 * SortHeaderButton.tsx — el control de orden de un encabezado de tabla,
 * compartido por `SourcesTable` y `AreasList` (areas-eliminar-y-ordenar, G2;
 * extraído de `SourcesTable.tsx` sin cambiar su conducta).
 *
 * Un `<button>` real DENTRO del `<th>`, nunca un `onClick` sobre el `<th>`: una
 * celda de encabezado no es enfocable ni activable por teclado, así que un
 * handler ahí deja la columna inalcanzable sin mouse.
 *
 * El nombre accesible es sólo la etiqueta; la DIRECCIÓN la anuncia `aria-sort`
 * sobre el `<th>` (patrón W3C de tablas ordenables), así que el nombre del botón
 * no cambia bajo el usuario entre toques. El chevron es `aria-hidden`: duplica
 * `aria-sort` para quien ve y sumaría ruido al nombre.
 *
 * La lógica de estados queda en cada tabla (`SourcesTable` alterna tres
 * estados, `AreasList` dos): este componente sólo pinta la dirección que le
 * pasan y avisa el toque.
 */

import { ChevronDown, ChevronUp, ChevronsUpDown } from "lucide-react";

export type SortHeaderDirection = "asc" | "desc";

export interface SortHeaderButtonProps {
  label: string;
  /** La dirección si ESTA columna es la activa; `null` si no lo es. */
  direction: SortHeaderDirection | null;
  onToggle: () => void;
}

export function SortHeaderButton({ label, direction, onToggle }: SortHeaderButtonProps) {
  const isActive = direction !== null;
  const Icon = !isActive ? ChevronsUpDown : direction === "asc" ? ChevronUp : ChevronDown;

  return (
    <button
      type="button"
      onClick={onToggle}
      className="inline-flex items-center gap-1 rounded-md focus:outline-none focus:ring-2 focus:ring-ring"
    >
      {label}
      <Icon
        className={isActive ? "size-4 text-foreground" : "size-4 text-muted-foreground"}
        aria-hidden="true"
      />
    </button>
  );
}

/**
 * `aria-sort` va SÓLO en una columna que se puede ordenar. Emitir `"none"` en
 * una que no se puede anunciaría "ordenable, sólo que no activa" — lo contrario
 * de la verdad —, así que esas celdas no llevan el atributo.
 */
export function ariaSortFor(sortable: boolean, direction: SortHeaderDirection | null) {
  if (!sortable) return undefined;
  if (direction === null) return "none" as const;
  return direction === "asc" ? ("ascending" as const) : ("descending" as const);
}
