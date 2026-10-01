/**
 * AreaDetail.tsx — Organism: el detalle de un Área (PR6-A-FE, unidad A-FE.2;
 * cableado al detalle real en A-FE.8).
 *
 * Figma frames `2413:35248` (estado mixto, una carpeta "Pendiente") y
 * `2422:45947` (las 3 "Vinculada") — EL MISMO COMPONENTE en dos estados, no
 * dos pantallas (tasks.md, cluster PR6-A-FE). 3 tarjetas de carpeta (P/R/C)
 * + lista de subáreas.
 *
 * EL GAP DE BACKEND DE A-FE.2 SE CERRÓ EN A-FE.7
 * -------------------------------------------------
 * Hasta A-FE.7, `GET /areas` era el ÚNICO endpoint de lectura para Áreas y
 * MUST NOT llevar el link ni la sensibilidad de cada carpeta
 * (api-endpoints:814-816), así que este componente renderizaba las 3
 * tarjetas con `linked={false}` fijo — un placeholder honesto, no una
 * lectura real. `GET /areas/{area_id}` (api-endpoints §get-detalle-de-area)
 * ahora expone exactamente ese detalle, y este componente lo consume via
 * `useAreaDetail(areaId)` en vez de derivar nombre/sub-áreas del catálogo de
 * `useAreas()`.
 *
 * QUÉ MODAL ABRE CADA TARJETA
 * -----------------------------
 * Una carpeta YA vinculada (`linked: true`) abre `EditFolderModal`,
 * precargado con su `drive_link` real. Una carpeta sin vincular abre
 * `LinkFolderModal` en `state="unlinked"`. Los dos comparten el mismo
 * `useLinkFolder()` — el backend no distingue "vincular por primera vez" de
 * "cambiar un link ya vinculado" (UC-A2).
 *
 * ELIMINAR ÁREA (areas-eliminar-y-ordenar, F4)
 * ---------------------------------------------
 * El botón vive en el encabezado, junto al `<h1>`, y sólo existe con
 * `useCan("crear_editar_eliminar_areas")`. La navegación va en el `onSuccess`
 * POR LLAMADA de `mutate`, que TanStack descarta si este componente ya se
 * desmontó: una respuesta tardía no mueve a quien ya navegó a otra pantalla.
 * La invalidación de cachés es del hook (`useDeleteArea`) y corre igual.
 * `router.replace`, no `push`: volver atrás no regresa a un Área borrada.
 */

"use client";

import { useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { ArrowLeft, Plus } from "lucide-react";
import { useAreaDetail } from "@/lib/api/useAreaDetail";
import { useCreateSubarea } from "@/lib/api/useCreateSubarea";
import { useDeleteArea } from "@/lib/api/useDeleteArea";
import { useLinkFolder } from "@/lib/api/useLinkFolder";
import { useCan } from "@/lib/auth/useCan";
import { areaDeleteErrorMessage } from "@/lib/areas/areaDeleteErrors";
import { Spinner } from "@/components/atoms/Spinner";
import type { Sensitivity } from "@/components/atoms/LevelLabel";
import { AreaFolderCard } from "@/components/molecules/AreaFolderCard";
import { DeleteAreaDialog } from "@/components/molecules/DeleteAreaDialog";
import { NewSubareaModal } from "@/components/organisms/NewSubareaModal";
import { LinkFolderModal } from "@/components/organisms/LinkFolderModal";
import { EditFolderModal } from "@/components/organisms/EditFolderModal";
import type { CreateSubareaInput } from "@/lib/api/useCreateSubarea";

/**
 * Las 3 carpetas fijas, en el orden que Figma dibuja (P, R, C), con la
 * sensibilidad del backend que cada una espeja (`domain/value_objects/access.py`
 * `Sensitivity`) para poder buscarla en `AreaDetailResponse.folders`.
 */
const FIXED_FOLDERS: Array<{
  sensitivity: "P" | "R" | "C";
  label: string;
  backendSensitivity: Sensitivity;
}> = [
  { sensitivity: "P", label: "Público interno", backendSensitivity: "publico_interno" },
  { sensitivity: "R", label: "Restringido", backendSensitivity: "restringido" },
  { sensitivity: "C", label: "Confidencial", backendSensitivity: "confidencial" },
];

export interface AreaDetailProps {
  areaId: string;
}

export function AreaDetail({ areaId }: AreaDetailProps) {
  const { data: detail, isLoading, isError, error } = useAreaDetail(areaId);
  const createSubareaMutation = useCreateSubarea();
  const linkFolderMutation = useLinkFolder();
  const deleteAreaMutation = useDeleteArea();
  const canDeleteArea = useCan("crear_editar_eliminar_areas");
  const router = useRouter();

  const [newSubareaOpen, setNewSubareaOpen] = useState(false);
  const [deleteOpen, setDeleteOpen] = useState(false);
  const [linkingSensitivity, setLinkingSensitivity] = useState<"P" | "R" | "C" | null>(null);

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

  // El rechazo viaja INTACTO (RELIABILITY-001): el texto lo arma el modal con
  // `driveLinkErrorMessage`, que lee `problem.type`, `problem.code` y la marca
  // `timeout`. Envolverlo en un `Error` nuevo tiraba los tres, así que ningún
  // mapeo era alcanzable y un timeout se anunciaba como fallo.
  async function handleLinkFolder(input: { areaId: string; sensitivity: string; driveLink: string }) {
    await linkFolderMutation.mutateAsync(input);
  }

  function openDeleteDialog() {
    // Un motivo de un intento anterior no se arrastra a la confirmación nueva.
    deleteAreaMutation.reset();
    setDeleteOpen(true);
  }

  function handleConfirmDelete() {
    deleteAreaMutation.mutate(
      { areaId },
      {
        onSuccess: () => {
          setDeleteOpen(false);
          router.replace("/areas");
        },
      }
    );
  }

  if (isLoading) {
    return (
      <main className="flex min-h-full flex-col gap-6 py-8">
        <div className="flex items-center gap-2 rounded-lg bg-card p-4 shadow-sm border border-border">
          <Spinner label="Cargando área..." />
          <span className="text-xs text-muted-foreground">Cargando…</span>
        </div>
      </main>
    );
  }

  // Read `.status` structurally, without importing `lib/api/client.ts`'s
  // `ApiError` — same idiom as `AreasList.tsx`/`SourcesPanel.tsx`.
  const errorStatus = (error as { status?: number } | null)?.status;

  if (isError || !detail) {
    if (errorStatus === 404) {
      return (
        <main className="flex min-h-full flex-col gap-6 py-8">
          <Link href="/areas" className="text-sm text-foreground hover:underline">
            ← Volver a áreas
          </Link>
          <p role="alert" className="rounded-md bg-destructive/10 border border-destructive/30 p-3 text-sm text-destructive">
            No encontramos esta área. Puede que haya sido eliminada.
          </p>
        </main>
      );
    }
    return (
      <main className="flex min-h-full flex-col gap-6 py-8">
        <Link href="/areas" className="text-sm text-foreground hover:underline">
          ← Volver a áreas
        </Link>
        <p role="alert" className="rounded-md bg-destructive/10 border border-destructive/30 p-3 text-sm text-destructive">
          No pudimos cargar esta área. Intentá de nuevo más tarde.
        </p>
      </main>
    );
  }

  const linkingFolder = FIXED_FOLDERS.find((f) => f.sensitivity === linkingSensitivity) ?? null;
  const linkingDetailFolder = linkingFolder
    ? (detail.folders.find((f) => f.sensitivity === linkingFolder.backendSensitivity) ?? null)
    : null;

  return (
    <main className="flex min-h-full flex-col gap-6 py-8">
      {/* rebrand-tekiio-ui: a Secondary text button (arrow_back 20, 14 Medium). */}
      <Link
        href="/areas"
        className="flex w-fit items-center gap-2 rounded-xl py-2.5 text-label-lg text-accent hover:underline"
      >
        <ArrowLeft className="size-5" aria-hidden="true" />
        Volver a áreas
      </Link>

      <div className="flex flex-wrap items-center justify-between gap-3">
        <h1 className="text-headline-md text-foreground">{detail.name}</h1>
        {canDeleteArea && (
          <button
            type="button"
            onClick={openDeleteDialog}
            className="rounded-xl border border-destructive/40 px-4 py-2 text-sm font-medium text-destructive hover:bg-destructive/10 focus:outline-none focus:ring-2 focus:ring-ring"
          >
            Eliminar área
          </button>
        )}
      </div>

      <section className="flex flex-col gap-4 rounded-lg bg-card p-4 shadow-container">
      <h2 className="text-title-lg text-foreground">Carpetas</h2>
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
        {FIXED_FOLDERS.map((folder) => {
          const detailFolder = detail.folders.find(
            (f) => f.sensitivity === folder.backendSensitivity
          );
          return (
            <AreaFolderCard
              key={folder.sensitivity}
              sensitivity={folder.backendSensitivity}
              linked={detailFolder?.linked ?? false}
              onLinkClick={() => setLinkingSensitivity(folder.sensitivity)}
            />
          );
        })}
      </div>
      </section>

      <section className="flex flex-col gap-4 rounded-lg bg-card p-4 shadow-container">
        <div className="flex items-center justify-between">
          <h2 className="text-title-lg text-foreground">Subáreas</h2>
          {/* Primary text button (Figma 2422:45947). The modal it opens keeps its
              "Nueva subárea" title. */}
          <button
            type="button"
            onClick={() => setNewSubareaOpen(true)}
            className="flex items-center gap-2 rounded-xl px-3 py-2.5 text-label-lg text-primary hover:bg-primary/10 focus:outline-none focus:ring-2 focus:ring-ring"
          >
            <Plus className="size-5" aria-hidden="true" />
            Agregar subárea
          </button>
        </div>

        {detail.subareas.length === 0 ? (
          <p className="text-body-md text-muted-foreground">Esta área todavía no tiene sub-áreas.</p>
        ) : (
          <ul className="flex flex-col">
            {detail.subareas.map((subarea) => (
              <li
                key={subarea.id}
                data-testid="area-subarea-row"
                className="flex min-h-[52px] items-center border-b border-muted px-4 text-label-lg text-card-foreground"
              >
                {subarea.name}
              </li>
            ))}
          </ul>
        )}
      </section>

      {canDeleteArea && (
        <DeleteAreaDialog
          open={deleteOpen}
          areaName={detail.name}
          hasSubareas={detail.subareas.length > 0}
          onConfirm={handleConfirmDelete}
          onOpenChange={setDeleteOpen}
          isPending={deleteAreaMutation.isPending}
          errorMessage={
            deleteAreaMutation.isError ? areaDeleteErrorMessage(deleteAreaMutation.error) : null
          }
        />
      )}

      <NewSubareaModal
        open={newSubareaOpen}
        onOpenChange={setNewSubareaOpen}
        areaId={areaId}
        onCreateSubarea={handleCreateSubarea}
      />

      {linkingFolder && linkingDetailFolder?.linked && (
        <EditFolderModal
          open
          onOpenChange={(open) => {
            if (!open) setLinkingSensitivity(null);
          }}
          areaId={areaId}
          sensitivity={linkingFolder.sensitivity}
          folderLabel={linkingFolder.label}
          driveLink={linkingDetailFolder.drive_link ?? ""}
          onEditFolder={handleLinkFolder}
        />
      )}

      {linkingFolder && !linkingDetailFolder?.linked && (
        <LinkFolderModal
          open
          onOpenChange={(open) => {
            if (!open) setLinkingSensitivity(null);
          }}
          areaId={areaId}
          sensitivity={linkingFolder.sensitivity}
          folderLabel={linkingFolder.label}
          state="unlinked"
          onLinkFolder={handleLinkFolder}
        />
      )}
    </main>
  );
}
