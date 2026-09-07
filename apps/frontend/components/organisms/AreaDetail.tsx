/**
 * AreaDetail.tsx — Organism: el detalle de un Área (PR6-A-FE, unidad A-FE.2).
 *
 * Figma frames `2413:35248` (estado mixto, una carpeta "Pendiente") y
 * `2422:45947` (las 3 "Vinculada") — EL MISMO COMPONENTE en dos estados, no
 * dos pantallas (tasks.md, cluster PR6-A-FE). 3 tarjetas de carpeta (P/R/C)
 * + lista de subáreas.
 *
 * GAP DE BACKEND DOCUMENTADO — REPORTADO EN EL apply-progress DE ESTE CLUSTER
 * -----------------------------------------------------------------------------
 * `GET /areas` es el ÚNICO endpoint de lectura para Áreas, y
 * api-endpoints:814-816 (`get-areas-catalogo-asignable-con-niveles-y-subareas`,
 * "cada Área lleva su estado de conexión de carpetas") declara EXPLÍCITAMENTE
 * que MUST NOT llevar el link ni la sensibilidad de cada carpeta: "ese detalle
 * es del endpoint de detalle de Área". Ese endpoint de detalle NO EXISTE:
 * `apps/backend/src/mobeats_kb/api/routers/areas.py` no tiene ninguna ruta
 * `GET /areas/{area_id}` ni `GET .../folders` (verificado por grep de
 * `@router.` sobre el archivo completo — sólo hay `GET/POST/PATCH/DELETE
 * /areas`, `POST/PATCH/DELETE /subareas` y `PUT
 * .../folders/{sensitivity}/link`, que ESCRIBE pero no LEE el estado previo).
 *
 * Consecuencia: esta pantalla NO PUEDE mostrar cuál de las 3 carpetas está
 * realmente vinculada — sólo el AGREGADO (`folders_linked_count`, que la
 * lista SÍ tiene) existe hoy. Las 3 tarjetas se renderizan con
 * `linked={false}` fijo (un placeholder honesto, "Pendiente" para las 3) en
 * vez de fabricar un estado por carpeta que no se puede derivar de un conteo
 * agregado — inventar CUÁL de las 3 está vinculada sería peor que declarar
 * que no se sabe. `LinkFolderModal` se abre siempre en `state="unlinked"`
 * por la misma razón.
 *
 * **Recomendación para el mantenedor**: una unidad de backend nueva (p. ej.
 * `GET /areas/{area_id}` devolviendo las 3 carpetas con `sensitivity` +
 * `drive_link`) antes de que esta pantalla sea funcionalmente correcta.
 *
 * `areaId` SE BUSCA EN `useAreas()`, NO EN UN GET DEDICADO
 * ------------------------------------------------------------
 * Sin un endpoint de detalle, el Área (nombre + subáreas) se busca por id en
 * el catálogo que `useAreas()` ya trae completo — el mismo catálogo que
 * `AreasList.tsx` consume para la tabla.
 */

"use client";

import { useState } from "react";
import Link from "next/link";
import { ArrowLeft } from "lucide-react";
import { useAreas } from "@/lib/api/useAreas";
import { useCreateSubarea } from "@/lib/api/useCreateSubarea";
import { useLinkFolder } from "@/lib/api/useLinkFolder";
import { Spinner } from "@/components/atoms/Spinner";
import { AreaFolderCard } from "@/components/molecules/AreaFolderCard";
import { NewSubareaModal } from "@/components/organisms/NewSubareaModal";
import { LinkFolderModal } from "@/components/organisms/LinkFolderModal";
import type { CreateSubareaInput } from "@/lib/api/useCreateSubarea";

/** Las 3 carpetas fijas, en el orden que Figma dibuja (P, R, C). */
const FIXED_FOLDERS: Array<{ sensitivity: "P" | "R" | "C"; label: string }> = [
  { sensitivity: "P", label: "Público interno" },
  { sensitivity: "R", label: "Restringido" },
  { sensitivity: "C", label: "Confidencial" },
];

export interface AreaDetailProps {
  areaId: string;
}

export function AreaDetail({ areaId }: AreaDetailProps) {
  const { data: areas, isLoading } = useAreas();
  const createSubareaMutation = useCreateSubarea();
  const linkFolderMutation = useLinkFolder();

  const [newSubareaOpen, setNewSubareaOpen] = useState(false);
  const [linkingSensitivity, setLinkingSensitivity] = useState<"P" | "R" | "C" | null>(null);

  const area = (areas ?? []).find((a) => a.id === areaId);

  async function handleCreateSubarea(input: CreateSubareaInput) {
    try {
      await createSubareaMutation.mutateAsync(input);
    } catch (err) {
      const status = (err as { status?: number } | null)?.status;
      if (status === 409) {
        throw new Error("Ya existe una sub-área con ese nombre.");
      }
      throw new Error("No se pudo crear la sub-área. Intentá de nuevo.");
    }
  }

  async function handleLinkFolder(input: { areaId: string; sensitivity: string; driveLink: string }) {
    try {
      await linkFolderMutation.mutateAsync(input);
    } catch {
      throw new Error("No se pudo vincular la carpeta. Intentá de nuevo.");
    }
  }

  if (isLoading) {
    return (
      <main className="flex min-h-full flex-col gap-6 p-8">
        <div className="flex items-center gap-2 rounded-lg bg-card p-4 shadow-sm border border-border">
          <Spinner label="Cargando área..." />
          <span className="text-xs text-muted-foreground">Cargando…</span>
        </div>
      </main>
    );
  }

  if (!area) {
    return (
      <main className="flex min-h-full flex-col gap-6 p-8">
        <Link href="/areas" className="text-sm text-foreground hover:underline">
          ← Volver a áreas
        </Link>
        <p role="alert" className="rounded-md bg-destructive/10 border border-destructive/30 p-3 text-sm text-destructive">
          No encontramos esta área. Puede que haya sido eliminada.
        </p>
      </main>
    );
  }

  const linkingFolder = FIXED_FOLDERS.find((f) => f.sensitivity === linkingSensitivity) ?? null;

  return (
    <main className="flex min-h-full flex-col gap-6 p-8">
      <Link
        href="/areas"
        className="flex w-fit items-center gap-1 text-sm text-foreground hover:underline"
      >
        <ArrowLeft className="size-4" aria-hidden="true" />
        Volver a áreas
      </Link>

      <h1 className="text-2xl font-medium text-foreground">{area.name}</h1>

      <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
        {FIXED_FOLDERS.map((folder) => (
          <AreaFolderCard
            key={folder.sensitivity}
            label={folder.label}
            // Placeholder honesto — ver el docstring del módulo para el gap
            // de backend completo. NUNCA fabricar cuál de las 3 está
            // vinculada a partir de `folders_linked_count`.
            linked={false}
            onLinkClick={() => setLinkingSensitivity(folder.sensitivity)}
          />
        ))}
      </div>

      <div className="flex flex-col gap-3">
        <div className="flex items-center justify-between">
          <h2 className="text-lg font-medium text-foreground">Subáreas</h2>
          <button
            type="button"
            onClick={() => setNewSubareaOpen(true)}
            className="rounded-xl bg-accent px-4 py-2 text-sm font-medium text-accent-foreground"
          >
            Nueva subárea
          </button>
        </div>

        {area.subareas.length === 0 ? (
          <p className="text-sm text-muted-foreground">Esta área todavía no tiene sub-áreas.</p>
        ) : (
          <ul className="flex flex-col gap-2">
            {area.subareas.map((subarea) => (
              <li
                key={subarea.id}
                data-testid="area-subarea-row"
                className="rounded-lg border border-border bg-card p-3 text-sm text-card-foreground"
              >
                {subarea.name}
              </li>
            ))}
          </ul>
        )}
      </div>

      <NewSubareaModal
        open={newSubareaOpen}
        onOpenChange={setNewSubareaOpen}
        areaId={areaId}
        onCreateSubarea={handleCreateSubarea}
      />

      {linkingFolder && (
        <LinkFolderModal
          open
          onOpenChange={(open) => {
            if (!open) setLinkingSensitivity(null);
          }}
          areaId={areaId}
          sensitivity={linkingFolder.sensitivity}
          folderLabel={linkingFolder.label}
          // Siempre "unlinked" — ver el docstring del módulo para el gap de
          // backend: no hay forma de saber si esta carpeta YA está vinculada.
          state="unlinked"
          onLinkFolder={handleLinkFolder}
        />
      )}
    </main>
  );
}
