/**
 * RoleAreaDetail.tsx — Organism: el detalle rol-área (PR6-B-FE, unidad
 * B-FE.2, Figma frame `943:23176`).
 *
 * Shell de tabs Nivel 1/2/3, cada uno consumiendo `GET
 * /areas/{area_id}/levels/{level_number}` (B-BE.5) vía `useLevelConfig`.
 * Tres secciones por tab:
 *
 * 1. "ACCESO A CARPETAS PROPIAS DEL ÁREA" — P/R/C del área a la que
 *    pertenece el Nivel (`own_access`), editado con `usePutLevelContentAccess`
 *    usando `targetAreaId = areaId` (otorgar/revocar la celda propia es el
 *    MISMO endpoint que cualquier otra celda — B-BE.1 no distingue).
 * 2. `PlatformPermissionsPanel` (B-FE.3) — los 5 permisos de plataforma.
 * 3. `ContentAccessMatrix` (B-FE.3) — la tabla paginada/buscable de OTRAS
 *    áreas.
 *
 * SUJETOS DISJUNTOS (§6.4): esta pantalla NUNCA ofrece los 6 permisos de
 * administración como editables — sólo `RoleAdminDetail.tsx` (B-FE.4) los
 * expone. Cruzarlos es 422 del backend, pero esta UI no llega a intentarlo.
 */

"use client";

import { useState } from "react";
import Link from "next/link";
import { ArrowLeft } from "lucide-react";
import { useLevelConfig } from "@/lib/api/useLevelConfig";
import { usePutLevelContentAccess } from "@/lib/api/usePutContentAccess";
import { usePutLevelPlatformPermissions } from "@/lib/api/usePutLevelPlatformPermissions";
import { Switch } from "@/components/ui/switch";
import { Spinner } from "@/components/atoms/Spinner";
import { PlatformPermissionsPanel } from "@/components/molecules/PlatformPermissionsPanel";
import { ContentAccessMatrix } from "@/components/molecules/ContentAccessMatrix";
import type { PlatformPermissionsState, SensitivityAccessState } from "@/types/api";

const LEVELS: Array<{ number: 1 | 2 | 3; label: string }> = [
  { number: 1, label: "Nivel 1" },
  { number: 2, label: "Nivel 2" },
  { number: 3, label: "Nivel 3" },
];

const OWN_ACCESS_COLUMNS: Array<{ key: keyof SensitivityAccessState; label: string }> = [
  { key: "publico_interno", label: "Público interno" },
  { key: "restringido", label: "Restringido" },
  { key: "confidencial", label: "Confidencial" },
];

export interface RoleAreaDetailProps {
  areaId: string;
}

export function RoleAreaDetail({ areaId }: RoleAreaDetailProps) {
  const [levelNumber, setLevelNumber] = useState<1 | 2 | 3>(1);
  const [searchTerm, setSearchTerm] = useState("");
  const [page, setPage] = useState(1);

  const { data: config, isLoading } = useLevelConfig(areaId, levelNumber, {
    search: searchTerm,
    page,
  });
  const contentAccessMutation = usePutLevelContentAccess();
  const platformPermissionsMutation = usePutLevelPlatformPermissions();

  function handleSelectLevel(next: 1 | 2 | 3) {
    setLevelNumber(next);
    setSearchTerm("");
    setPage(1);
  }

  function handleToggleOwnAccess(sensitivity: keyof SensitivityAccessState, granted: boolean) {
    contentAccessMutation.mutate({
      areaId,
      levelNumber,
      targetAreaId: areaId,
      sensitivity,
      granted,
    });
  }

  function handleToggleOtherAreaAccess(
    targetAreaId: string,
    sensitivity: keyof SensitivityAccessState,
    granted: boolean
  ) {
    contentAccessMutation.mutate({ areaId, levelNumber, targetAreaId, sensitivity, granted });
  }

  function handleTogglePlatformPermission(
    key: keyof PlatformPermissionsState,
    checked: boolean
  ) {
    if (!config) return;
    platformPermissionsMutation.mutate({
      areaId,
      levelNumber,
      state: { ...config.platform_permissions, [key]: checked },
    });
  }

  return (
    <main className="flex min-h-full flex-col gap-6 p-8">
      <Link
        href="/roles-permissions"
        className="flex w-fit items-center gap-1 text-sm text-foreground hover:underline"
      >
        <ArrowLeft className="size-4" aria-hidden="true" />
        Volver a roles y permisos
      </Link>

      <div role="tablist" className="flex gap-2 border-b border-border">
        {LEVELS.map((level) => (
          <button
            key={level.number}
            type="button"
            role="tab"
            aria-selected={levelNumber === level.number}
            onClick={() => handleSelectLevel(level.number)}
            className={
              levelNumber === level.number
                ? "border-b-2 border-primary px-4 py-2 text-sm font-medium text-foreground"
                : "px-4 py-2 text-sm font-medium text-muted-foreground hover:text-foreground"
            }
          >
            {level.label}
          </button>
        ))}
      </div>

      {isLoading && (
        <div className="flex items-center gap-2 rounded-lg bg-card p-4 shadow-sm border border-border">
          <Spinner label="Cargando configuración del nivel..." />
          <span className="text-xs text-muted-foreground">Cargando…</span>
        </div>
      )}

      {!isLoading && config && (
        <div className="flex flex-col gap-4">
          <div
            data-testid="own-access-panel"
            className="flex flex-col gap-3 rounded-lg border border-border bg-card p-4"
          >
            <h3 className="text-sm font-medium text-foreground">
              Acceso a carpetas propias del área
            </h3>
            <ul className="flex flex-col gap-3">
              {OWN_ACCESS_COLUMNS.map((col) => (
                <li key={col.key} className="flex items-center justify-between gap-4">
                  <span className="text-sm text-card-foreground">{col.label}</span>
                  <Switch
                    aria-label={col.label}
                    checked={config.own_access[col.key]}
                    onCheckedChange={(checked) => handleToggleOwnAccess(col.key, checked)}
                  />
                </li>
              ))}
            </ul>
          </div>

          <PlatformPermissionsPanel
            state={config.platform_permissions}
            onToggle={handleTogglePlatformPermission}
          />

          <ContentAccessMatrix
            otherAreas={config.other_areas}
            page={config.page}
            pageSize={config.page_size}
            total={config.total}
            searchTerm={searchTerm}
            onSearchTermChange={(value) => {
              setSearchTerm(value);
              setPage(1);
            }}
            onPageChange={setPage}
            onToggle={handleToggleOtherAreaAccess}
          />
        </div>
      )}
    </main>
  );
}
