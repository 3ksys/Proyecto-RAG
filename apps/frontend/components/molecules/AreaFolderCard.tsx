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
 */

export interface AreaFolderCardProps {
  /** Nombre legible de la sensibilidad (p. ej. "Confidencial"). */
  label: string;
  /** Estado de vinculación real de esta carpeta — resuelto por el llamante. */
  linked: boolean;
  onLinkClick: () => void;
}

export function AreaFolderCard({ label, linked, onLinkClick }: AreaFolderCardProps) {
  return (
    <div
      data-testid="area-folder-card"
      className="flex flex-col gap-2 rounded-lg border border-border bg-card p-4 shadow-sm"
    >
      <p className="text-sm font-medium text-card-foreground">{label}</p>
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
