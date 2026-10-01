/**
 * AreaTableRow.tsx — Pure presentation molecule. PR6-A-FE, unidad A-FE.1.
 *
 * Figma frame `2411:33336` — una fila de la tabla de Áreas: Nombre / Subáreas
 * / Estado de conexión / →. El nombre y la flecha son el MISMO destino
 * (`/areas/{id}`, `AreaDetail.tsx`) — mismo idioma que `PersonalProjectRow.tsx`
 * ("the name IS a link").
 *
 * "Estado de conexión" lee `folders_linked_count` (0-3) vía
 * `connectionStatusLabel`/`connectionStatus` (`lib/areas/areasFilter.ts`) —
 * NUNCA el link de cada carpeta ni cuál de las 3 está pendiente: ese detalle
 * no existe en este payload (ver `AreaDetail.tsx` para el gap documentado).
 *
 * PURE: no hooks, no store reads, no HTTP calls.
 */

import Link from "next/link";
import { ArrowRight } from "lucide-react";
import { connectionStatus, connectionStatusLabel } from "@/lib/areas/areasFilter";
import type { Area } from "@/types/api";

/**
 * rebrand-tekiio-ui (areas-folders-levels §lista-de-areas-contrato-visual-del-rebrand): the
 * connection status is a 6px dot plus 14 Medium text, BOTH in the same colour — Success at
 * 3/3, Warning at 1-2, Error at 0. One entry per status so dot and text cannot diverge.
 */
const STATUS_TONE: Record<ReturnType<typeof connectionStatus>, { text: string; dot: string }> = {
  complete: { text: "text-success", dot: "bg-success" },
  partial: { text: "text-warning", dot: "bg-warning" },
  none: { text: "text-destructive", dot: "bg-destructive" },
};

export interface AreaTableRowProps {
  area: Area;
}

export function AreaTableRow({ area }: AreaTableRowProps) {
  const tone = STATUS_TONE[connectionStatus(area)];
  return (
    <tr data-testid="area-table-row" data-area-id={area.id}>
      {/* Nombre — enlaza al detalle. */}
      <td className="border-b border-muted p-4 align-top text-body-md text-foreground [word-break:break-word]">
        <Link
          href={`/areas/${area.id}`}
          className="rounded-sm font-medium text-foreground hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
        >
          {area.name}
        </Link>
      </td>

      {/* Subáreas — conteo. */}
      <td className="border-b border-muted p-4 align-top text-body-md text-foreground">
        {area.subareas.length}
      </td>

      {/* Estado de conexión — "X de 3", nunca un booleano. */}
      <td className="border-b border-muted p-4 align-top">
        <span className={`inline-flex items-center gap-2 text-label-lg ${tone.text}`}>
          <span
            data-testid="connection-status-dot"
            aria-hidden="true"
            className={`size-1.5 shrink-0 rounded-full ${tone.dot}`}
          />
          {connectionStatusLabel(area)}
        </span>
      </td>

      {/* → — mismo destino que el nombre. */}
      <td className="w-[64px] border-b border-muted px-4 py-[18px] align-middle">
        <div className="flex items-center justify-center">
          <Link
            href={`/areas/${area.id}`}
            aria-label={`Ver detalle de ${area.name}`}
            className="flex size-8 items-center justify-center rounded-full text-foreground hover:bg-muted focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
          >
            <ArrowRight className="size-5" aria-hidden="true" />
          </Link>
        </div>
      </td>
    </tr>
  );
}
