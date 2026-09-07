/**
 * AreaFolderCard.tsx — Pure presentation molecule. PR6-A-FE, unidad A-FE.2.
 *
 * Una de las 3 tarjetas de carpeta fijas (P/R/C) del detalle de Área (Figma
 * `2413:35248`/`2422:45947` — el MISMO componente en dos estados: uno mixto
 * con una carpeta "Pendiente", otro con las 3 "Vinculada").
 *
 * GAP DE BACKEND — leer `AreaDetail.tsx` antes de "corregir" este componente
 * -----------------------------------------------------------------------------
 * `linked` llega SIEMPRE como prop, nunca derivado acá: no existe ningún
 * endpoint que devuelva el estado real de una carpeta individual (ver el
 * docstring de `AreaDetail.tsx` para el gap completo, con evidencia
 * archivo:línea). Mientras ese endpoint no exista, el llamante pasa
 * `linked={false}` para las 3 — un placeholder honesto, no una lectura real.
 *
 * PURE: no hooks, no store reads, no HTTP calls.
 */

export interface AreaFolderCardProps {
  /** Nombre legible de la sensibilidad (p. ej. "Confidencial"). */
  label: string;
  /**
   * Estado de vinculación — ver el docstring del módulo: hoy es SIEMPRE un
   * placeholder (`false`), no una lectura real, porque el dato no existe en
   * ningún endpoint de lectura todavía.
   */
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
