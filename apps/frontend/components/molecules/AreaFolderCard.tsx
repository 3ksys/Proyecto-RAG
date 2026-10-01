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

import { Pencil } from "lucide-react";
import { useTranslations } from "next-intl";
import { LevelLabel, type Sensitivity } from "@/components/atoms/LevelLabel";

export interface AreaFolderCardProps {
  /** Sensibilidad de esta carpeta — resuelve la etiqueta legible vía `LevelLabel`. */
  sensitivity: Sensitivity;
  /** Estado de vinculación real de esta carpeta — resuelto por el llamante. */
  linked: boolean;
  onLinkClick: () => void;
}

export function AreaFolderCard({ sensitivity, linked, onLinkClick }: AreaFolderCardProps) {
  // Fixed copy per sensitivity level (decision 2026-10-01): not area data, so it is
  // keyed by the level and lives in messages/{es,en}.json.
  const t = useTranslations("areas.folderDescription");
  return (
    // rebrand-tekiio-ui (areas-folders-levels §detalle-de-area-contrato-visual-del-rebrand):
    // Outline state layer at 8% as the fill, radius 8, folder-card shadow; badge on the
    // status container pairs; "Cambiar" outlined in On Primary Container when linked,
    // "Vincular carpeta" filled Primary when not.
    <div
      data-testid="area-folder-card"
      className="flex flex-col gap-5 rounded-lg bg-input/8 p-6 shadow-folder-card"
    >
      <LevelLabel level={sensitivity} className="h-auto gap-2 text-title-lg text-foreground" />
      <p
        data-testid="area-folder-card-status"
        className={
          linked
            ? "inline-flex h-8 w-fit items-center rounded-[20px] bg-success-container px-3 py-1.5 text-label-lg text-on-success-container"
            : "inline-flex h-8 w-fit items-center rounded-[20px] bg-warning-container px-3 py-1.5 text-label-lg text-on-warning-container"
        }
      >
        {linked ? "Vinculada" : "Pendiente"}
      </p>
      <p data-testid="area-folder-card-description" className="text-body-md text-foreground">
        {t(sensitivity)}
      </p>
      {linked ? (
        <button
          type="button"
          onClick={onLinkClick}
          className="flex w-full items-center justify-center gap-2 rounded-xl border border-on-primary-container px-4 py-2.5 text-label-lg text-on-primary-container hover:bg-on-primary-container/8 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
        >
          <Pencil className="size-5" aria-hidden="true" />
          Cambiar
        </button>
      ) : (
        <button
          type="button"
          onClick={onLinkClick}
          className="flex w-full items-center justify-center gap-2 rounded-xl bg-primary px-4 py-2.5 text-label-lg text-primary-foreground hover:bg-primary/90 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
        >
          Vincular carpeta
        </button>
      )}
    </div>
  );
}
