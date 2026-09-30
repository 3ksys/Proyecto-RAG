/**
 * EditFolderModal.tsx — Organism: el modal "Editar carpeta" (PR6-A-FE, unidad
 * A-FE.6, Figma frame `2422:46211`).
 *
 * Cambia el link de una carpeta YA vinculada (UC-A2), reutilizando el MISMO
 * `PUT /areas/{area_id}/folders/{sensitivity}/link` que `LinkFolderModal.tsx`
 * consume vía `useLinkFolder.ts` — el backend no distingue "vincular por
 * primera vez" de "cambiar un link ya vinculado". La diferencia entre los dos
 * modales es de SUPERFICIE de Figma (dos frames distintos: alta vs. edición),
 * no de contrato HTTP.
 *
 * `driveLink` llega como prop OBLIGATORIA (a diferencia de `LinkFolderModal`,
 * este modal siempre parte de un link existente — lo abre `AreaDetail.tsx`
 * para una carpeta que el usuario ya sabe vinculada) y se pre-carga en el
 * campo.
 */

"use client";

import { useEffect, useState } from "react";
import type { FormEvent } from "react";
import { Check } from "lucide-react";
import { FormModalShell } from "@/components/organisms/FormModalShell";
import { TextField } from "@/components/ui/text-field";
import type { LinkFolderInput } from "@/lib/api/useLinkFolder";
import { driveLinkErrorMessage } from "@/lib/areas/driveLinkErrors";

async function defaultEditFolder(): Promise<void> {}

export interface EditFolderModalProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  areaId: string;
  /** Código de matriz P/R/C — viaja tal cual en la URL. */
  sensitivity: string;
  /** Nombre legible de la carpeta (p. ej. "Confidencial"). */
  folderLabel: string;
  /** El link YA vinculado — precarga el campo. */
  driveLink: string;
  /** Injectable for tests/callers; defaults to a mock that resolves immediately. */
  onEditFolder?: (input: LinkFolderInput) => Promise<void>;
}

export function EditFolderModal({
  open,
  onOpenChange,
  areaId,
  sensitivity,
  folderLabel,
  driveLink,
  onEditFolder = defaultEditFolder,
}: EditFolderModalProps) {
  const [value, setValue] = useState(driveLink);
  const [status, setStatus] = useState<"idle" | "pending" | "error">("idle");
  const [error, setError] = useState<string | null>(null);

  // Re-arm to the caller's current link every time the modal (re)opens —
  // same idiom as NewAreaModal.tsx's pristine reset.
  useEffect(() => {
    if (open) {
      setValue(driveLink);
      setStatus("idle");
      setError(null);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [open]);

  const isPending = status === "pending";
  const canSubmit = value.trim().length > 0;

  async function handleSubmit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    if (!canSubmit) return;
    setStatus("pending");
    setError(null);
    try {
      await onEditFolder({ areaId, sensitivity, driveLink: value.trim() });
      setStatus("idle");
      onOpenChange(false);
    } catch (err) {
      setStatus("error");
      setError(driveLinkErrorMessage(err, "No se pudo actualizar el enlace. Intentá de nuevo."));
    }
  }

  return (
    <FormModalShell open={open} onOpenChange={onOpenChange} title="Editar carpeta">
      <form onSubmit={handleSubmit}>
        <div className="flex flex-col gap-5">
          <p className="text-sm text-foreground">{folderLabel}</p>

          <TextField
            label="Enlace de Drive"
            value={value}
            onChange={(e) => setValue(e.target.value)}
            disabled={isPending}
          />
        </div>

        {status === "error" && (
          <p className="mt-4 text-xs text-destructive" role="alert">
            {error}
          </p>
        )}

        <div className="flex justify-end gap-[10px] pt-[14px]">
          <button
            type="button"
            onClick={() => onOpenChange(false)}
            disabled={isPending}
            className="rounded-xl px-4 py-2 text-sm font-medium leading-5 text-foreground hover:bg-muted focus:outline-none focus:ring-2 focus:ring-ring disabled:cursor-not-allowed disabled:opacity-60"
          >
            Cancelar
          </button>
          <button
            type="submit"
            disabled={isPending || !canSubmit}
            aria-busy={isPending}
            data-testid="edit-folder-modal-submit-btn"
            className="flex items-center gap-2 rounded-xl bg-success px-4 py-2 text-sm font-medium text-success-foreground hover:bg-success/90 focus:outline-none focus:ring-2 focus:ring-ring disabled:cursor-not-allowed disabled:opacity-60"
          >
            <Check className="h-5 w-5" aria-hidden="true" />
            {isPending ? "Guardando..." : "Guardar cambios"}
          </button>
        </div>
      </form>
    </FormModalShell>
  );
}
