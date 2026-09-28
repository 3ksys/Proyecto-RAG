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
 * TÍTULO: el `<h1>` es el nombre del Área, que viaja en la misma respuesta
 * (`area_name`) porque `GET /areas/{id}` exige `crear_editar_eliminar_areas`,
 * que se puede destildar. Cada Nivel es su propia query sin datos de
 * reemplazo, así que al cambiar de tab `config` queda vacío hasta que llega
 * el nuevo: el nombre ya conocido del Área se conserva para que el título no
 * parpadee. En la primera carga no hay título, no un placeholder.
 *
 * SUJETOS DISJUNTOS (§6.4): esta pantalla NUNCA ofrece los 6 permisos de
 * administración como editables — sólo `RoleAdminDetail.tsx` (B-FE.4) los
 * expone. Cruzarlos es 422 del backend, pero esta UI no llega a intentarlo.
 */

"use client";

import { useRef, useState } from "react";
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

  const { data: config, isLoading, isError } = useLevelConfig(areaId, levelNumber, {
    search: searchTerm,
    page,
  });
  const contentAccessMutation = usePutLevelContentAccess();

  // Last area name seen for THIS areaId — see TÍTULO in the header. Updated
  // during render (React's "adjust state on prop change" idiom), not in an
  // effect, so the title never paints one frame behind the data.
  const [knownAreaName, setKnownAreaName] = useState<{ areaId: string; name: string } | null>(
    null
  );
  if (config && (knownAreaName?.areaId !== areaId || knownAreaName.name !== config.area_name)) {
    setKnownAreaName({ areaId, name: config.area_name });
  }
  const areaName = knownAreaName?.areaId === areaId ? knownAreaName.name : null;
  const platformPermissionsMutation = usePutLevelPlatformPermissions();

  // RESI-003 (review correction) — same fix as RoleAdminDetail.tsx's
  // `pendingBodyRef`/`inFlightCountRef`, applied to the platform-permissions
  // 5-key body: a toggle in flight must never have its successor composed
  // from `config.platform_permissions` (the query cache), which only
  // reflects the LAST *settled* PUT. Deliberately NOT applied to
  // `contentAccessMutation` — each cell there is a single independent key
  // (`granted`), not a composed multi-key body, so this class of staleness
  // does not apply to it.
  const pendingPlatformPermissionsRef = useRef<PlatformPermissionsState | null>(null);
  const platformPermissionsInFlightRef = useRef(0);
  // Bumped on every level switch so a settle callback from a PUT started on
  // the level being LEFT can recognize it is stale (see the `generation`
  // guard in `handleTogglePlatformPermission`'s `.finally()`) and skip
  // touching the NEW level's already-reset in-flight state.
  const platformPermissionsGenerationRef = useRef(0);

  function handleSelectLevel(next: 1 | 2 | 3) {
    setLevelNumber(next);
    setSearchTerm("");
    setPage(1);
    // A pending body belongs to the level being left — a DIFFERENT level's
    // config must never be composed from it.
    platformPermissionsGenerationRef.current += 1;
    pendingPlatformPermissionsRef.current = null;
    platformPermissionsInFlightRef.current = 0;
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
    const base =
      pendingPlatformPermissionsRef.current ?? (config ? config.platform_permissions : null);
    if (!base) return;
    const state: PlatformPermissionsState = { ...base, [key]: checked };
    pendingPlatformPermissionsRef.current = state;
    platformPermissionsInFlightRef.current += 1;
    const generation = platformPermissionsGenerationRef.current;
    // RESI-003-FIX (scoped correction unit) — same defect and same fix as
    // RoleAdminDetail.tsx's `handleToggle`: `mutate(vars, { onSettled })`'s
    // per-call `onSettled` lives in the MutationObserver's single shared
    // `_mutateOptions` slot, so a second `mutate()` call before the first
    // settles overwrites it and detaches the observer from the FIRST
    // Mutation — that first click's `onSettled` never fires, the counter
    // gets stuck above zero, and `pendingPlatformPermissionsRef` never
    // clears again. `mutateAsync()` returns THIS call's own promise,
    // settling independently of the observer's current attachment, so
    // `.finally()` fires exactly once per call.
    platformPermissionsMutation
      .mutateAsync({ areaId, levelNumber, state })
      .finally(() => {
        // A stale settle from a PUT started on a level the user already
        // left must never touch the (different) level's already-reset
        // in-flight state — `handleSelectLevel` bumps the generation
        // synchronously when the tab changes.
        if (generation !== platformPermissionsGenerationRef.current) return;
        platformPermissionsInFlightRef.current -= 1;
        if (platformPermissionsInFlightRef.current <= 0) {
          platformPermissionsInFlightRef.current = 0;
          pendingPlatformPermissionsRef.current = null;
        }
      })
      .catch(() => {
        // Swallow — `mutateAsync` (unlike `mutate`) rejects on failure, and
        // the failure is already surfaced reactively via
        // `platformPermissionsMutation.isError` (RESI-002's banner).
      });
  }

  // Reflects the pending (uncommitted) desired state while a platform-permission
  // toggle is in flight — same source `handleTogglePlatformPermission` composes
  // from, mirroring RoleAdminDetail.tsx's `displayPermissions`.
  const displayPlatformPermissions = config
    ? (pendingPlatformPermissionsRef.current ?? config.platform_permissions)
    : null;

  return (
    <main className="flex min-h-full flex-col gap-6 py-8">
      <Link
        href="/roles-permissions"
        className="flex w-fit items-center gap-1 text-sm text-foreground hover:underline"
      >
        <ArrowLeft className="size-4" aria-hidden="true" />
        Volver a roles y permisos
      </Link>

      {areaName && <h1 className="text-2xl font-medium text-foreground">{areaName}</h1>}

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

      {/* RESI-002 (review correction) — the initial load's `isError` was
          never read: same isLoading/isError banner idiom as
          `AreasList.tsx`/`RolesList.tsx`. */}
      {!isLoading && isError && (
        <p role="alert" className="rounded-md bg-destructive/10 border border-destructive/30 p-3 text-sm text-destructive">
          No pudimos cargar la configuración del nivel. Intentá de nuevo más tarde.
        </p>
      )}

      {/* RESI-002 — neither mutation's `isError` was read either: a failed
          toggle produced no signal at all, indistinguishable from a click
          that never registered. */}
      {(contentAccessMutation.isError || platformPermissionsMutation.isError) && (
        <p role="alert" className="rounded-md bg-destructive/10 border border-destructive/30 p-3 text-sm text-destructive">
          No pudimos guardar el cambio. Intentá de nuevo.
        </p>
      )}

      {!isLoading && !isError && config && displayPlatformPermissions && (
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
            state={displayPlatformPermissions}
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
