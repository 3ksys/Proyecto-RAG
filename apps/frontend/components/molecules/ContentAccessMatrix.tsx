/**
 * ContentAccessMatrix.tsx — Pure presentation molecule. PR6-B-FE, unidad
 * B-FE.3, Figma frame `943:23176` ("ACCESO A OTRAS ÁREAS").
 *
 * Tabla Área × P/R/C para las OTRAS áreas (no la propia — eso es
 * "ACCESO A CARPETAS PROPIAS DEL ÁREA", en `RoleAreaDetail.tsx` directamente),
 * paginada/buscable contra `GET /areas/{area_id}/levels/{level_number}`
 * (B-BE.5). El requirement `la-pantalla-de-acceso-a-otras-areas-escala-a-cien-areas`
 * fija el COMPORTAMIENTO —búsqueda por nombre, paginación, un Nivel nuevo
 * arranca sin acceso a ninguna otra área— y declara explícitamente que el
 * diseño de los controles de búsqueda/paginación NO existe en el Figma V2:
 * la TABLA sí está diseñada (este componente sigue ese frame), los
 * controles usan la disposición más sobria que encaja.
 *
 * PURE: no hooks, no HTTP calls. El llamante (`RoleAreaDetail.tsx`) posee
 * `searchTerm`/`page` y re-consulta `useLevelConfig` cuando cambian.
 *
 * D.2: los headers de columna ya no son texto plano hardcodeado — se
 * delegan en `LevelLabel` (ícono candado + texto muted), que también es la
 * única fuente de las 3 etiquetas legibles.
 */

import { Switch } from "@/components/ui/switch";
import { LevelLabel, LEVEL_LABELS, type Sensitivity } from "@/components/atoms/LevelLabel";
import type { OtherAreaAccessOut, SensitivityAccessState } from "@/types/api";

const SENSITIVITY_COLUMNS: Array<{ key: keyof SensitivityAccessState & Sensitivity }> = [
  { key: "publico_interno" },
  { key: "restringido" },
  { key: "confidencial" },
];

export interface ContentAccessMatrixProps {
  otherAreas: OtherAreaAccessOut[];
  page: number;
  pageSize: number;
  total: number;
  searchTerm: string;
  onSearchTermChange: (value: string) => void;
  onPageChange: (page: number) => void;
  onToggle: (areaId: string, sensitivity: keyof SensitivityAccessState, checked: boolean) => void;
}

export function ContentAccessMatrix({
  otherAreas,
  page,
  pageSize,
  total,
  searchTerm,
  onSearchTermChange,
  onPageChange,
  onToggle,
}: ContentAccessMatrixProps) {
  const totalPages = Math.max(1, Math.ceil(total / pageSize));

  return (
    <div className="flex flex-col gap-3 rounded-lg border border-border bg-card p-4">
      <div className="flex items-center justify-between gap-4">
        <h3 className="text-sm font-medium text-foreground">Acceso a otras áreas</h3>
        <input
          type="search"
          aria-label="Buscar área"
          placeholder="Buscar área"
          value={searchTerm}
          onChange={(e) => onSearchTermChange(e.target.value)}
          className="rounded-md border border-input bg-background px-3 py-1.5 text-sm text-foreground focus:outline-none focus:ring-2 focus:ring-ring"
        />
      </div>

      <table className="w-full border-collapse">
        <thead>
          <tr>
            <th className="p-2 text-left text-xs font-medium text-muted-foreground">Área</th>
            {SENSITIVITY_COLUMNS.map((col) => (
              <th key={col.key} className="p-2 text-left text-xs font-medium">
                <LevelLabel level={col.key} />
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {otherAreas.map((area) => (
            <tr key={area.area_id}>
              <td className="p-2 text-sm text-card-foreground">{area.area_name}</td>
              {SENSITIVITY_COLUMNS.map((col) => (
                <td key={col.key} className="p-2">
                  <Switch
                    aria-label={`${LEVEL_LABELS[col.key]} — ${area.area_name}`}
                    checked={area.access[col.key]}
                    onCheckedChange={(checked) => onToggle(area.area_id, col.key, checked)}
                  />
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>

      <div className="flex items-center justify-between gap-4">
        <span className="text-xs text-muted-foreground">
          Página {page} de {totalPages}
        </span>
        <div className="flex gap-2">
          <button
            type="button"
            onClick={() => onPageChange(page - 1)}
            disabled={page <= 1}
            className="rounded-md border border-input px-3 py-1.5 text-xs font-medium text-foreground hover:bg-muted disabled:cursor-not-allowed disabled:opacity-60"
          >
            Anterior
          </button>
          <button
            type="button"
            onClick={() => onPageChange(page + 1)}
            disabled={page >= totalPages}
            className="rounded-md border border-input px-3 py-1.5 text-xs font-medium text-foreground hover:bg-muted disabled:cursor-not-allowed disabled:opacity-60"
          >
            Siguiente
          </button>
        </div>
      </div>
    </div>
  );
}
