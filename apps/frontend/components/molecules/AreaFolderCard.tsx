/**
 * AreaFolderCard.tsx — Pure presentation molecule. PR6-A-FE, unidad A-FE.2.
 *
 * Una de las 3 tarjetas de carpeta fijas (P/R/C) del detalle de Área (Figma
 * `2413:35248`/`2422:45947` — el MISMO componente en dos estados: uno mixto
 * con una carpeta "Pendiente", otro con las 3 "Vinculada").
 *
 * `linked` llega SIEMPRE como prop, nunca derivado acá: es el llamante
 * (`AreaDetail.tsx`, vía `useAreaDetail()` / `GET /areas/{area_id}`,
 * api-endpoints §get-detalle-de-area) quien resuelve el estado real de cada
 * carpeta. Este componente sigue siendo puro presentación — no re-deriva ni
 * refetchea nada por su cuenta.
 *
 * PURE: no hooks, no store reads, no HTTP calls.
 *
 * D.2: el label ya no es texto plano — se delega en `LevelLabel` (ícono
 * candado + texto muted, ícono distinto para Confidencial), que también es
 * la única fuente de las 3 etiquetas legibles.
 */

import { LevelLabel, type Sensitivity } from "@/components/atoms/LevelLabel";

export interface AreaFolderCardProps {
  /** Sensibilidad de esta carpeta — resuelve la etiqueta legible vía `LevelLabel`. */
  sensitivity: Sensitivity;
  /** Estado de vinculación real de esta carpeta — resuelto por el llamante. */
  linked: boolean;
  onLinkClick: () => void;
}

export function AreaFolderCard({ sensitivity, linked, onLinkClick }: AreaFolderCardProps) {
  return (
    <div
      data-testid="area-folder-card"
      className="flex flex-col gap-2 rounded-lg border border-border bg-card p-4 shadow-sm"
    >
      <LevelLabel level={sensitivity} />
      <p
        data-testid="area-folder-card-status"
        className={
          linked
            ? "text-xs text-success"
            : "text-xs text-muted-foreground"
        }
      >
        {linked ? "Vinculada" : "Pendiente"}
      </p>
      <button
        type="button"
        onClick={onLinkClick}
        className="mt-2 self-start rounded-md border border-input px-3 py-1.5 text-xs font-medium text-foreground hover:bg-muted focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
      >
        {linked ? "Editar carpeta" : "Vincular carpeta"}
      </button>
    </div>
  );
}
