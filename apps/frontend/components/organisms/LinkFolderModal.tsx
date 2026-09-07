/**
 * LinkFolderModal.tsx — Organism: el modal "Vincular carpeta" (PR6-A-FE,
 * unidad A-FE.5).
 *
 * TRES ESTADOS DE FIGMA, UN SOLO COMPONENTE
 * -------------------------------------------
 * `2419:36271` sin vínculo, `2422:45866` vinculada, `2419:36321` error —
 * parametrizados por la prop `state`, no tres componentes (tasks.md, cluster
 * PR6-A-FE). El estado inicial LLEGA como prop: el llamante (`AreaDetail.tsx`)
 * es quien sabe si la carpeta ya tiene un link, porque **no existe ningún
 * endpoint que exponga el link o el estado de UNA carpeta individual** — ver
 * el docstring de `AreaDetail.tsx` para el gap completo.
 *
 * `PUT /areas/{area_id}/folders/{sensitivity}/link` MUST NOT validar
 * accesibilidad del link (api-endpoints §put-carpetas-vincula-o-cambia-el-link-de-drive):
 * este modal persiste el string tal cual, sin ninguna validación de formato
 * más allá de "no vacío".
 */

"use client";

import { useEffect, useState } from "react";
import type { FormEvent } from "react";
import { Check } from "lucide-react";
import { FormModalShell } from "@/components/organisms/FormModalShell";
import { TextField } from "@/components/ui/text-field";
import type { LinkFolderInput } from "@/lib/api/useLinkFolder";

async function defaultLinkFolder(): Promise<void> {}

export type LinkFolderModalState = "unlinked" | "linked" | "error";

export interface LinkFolderModalProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  areaId: string;
  /** Código de matriz P/R/C — viaja tal cual en la URL. */
  sensitivity: string;
  /** Nombre legible de la carpeta (p. ej. "Confidencial"). */
  folderLabel: string;
  /** El estado inicial, provisto por el llamante — ver el docstring del módulo. */
  state: LinkFolderModalState;
  /** El link actual, cuando `state === "linked"`. */
  driveLink?: string | null;
  /** El mensaje a mostrar cuando `state === "error"`. */
  errorMessage?: string;
  /** Injectable for tests/callers; defaults to a mock that resolves immediately. */
  onLinkFolder?: (input: LinkFolderInput) => Promise<void>;
}

export function LinkFolderModal({
  open,
  onOpenChange,
  areaId,
  sensitivity,
  folderLabel,
  state,
  driveLink = null,
  errorMessage,
  onLinkFolder = defaultLinkFolder,
}: LinkFolderModalProps) {
  const [value, setValue] = useState(driveLink ?? "");
  const [status, setStatus] = useState<"idle" | "pending" | "error">(
    state === "error" ? "error" : "idle"
  );
  const [error, setError] = useState<string | null>(
    state === "error" ? (errorMessage ?? "No se pudo vincular la carpeta.") : null
  );

  // Re-arm every time the modal (re)opens, seeded from the caller's state —
  // same idiom as NewAreaModal.tsx's pristine reset.
  useEffect(() => {
    if (open) {
      setValue(driveLink ?? "");
      setStatus(state === "error" ? "error" : "idle");
      setError(state === "error" ? (errorMessage ?? "No se pudo vincular la carpeta.") : null);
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
      await onLinkFolder({ areaId, sensitivity, driveLink: value.trim() });
      setStatus("idle");
      onOpenChange(false);
    } catch (err) {
      setStatus("error");
      setError(
        err instanceof Error ? err.message : "No se pudo vincular la carpeta. Intentá de nuevo."
      );
    }
  }

  return (
    <FormModalShell open={open} onOpenChange={onOpenChange} title="Vincular carpeta">
      <form onSubmit={handleSubmit}>
        <div className="flex flex-col gap-5">
          <p className="text-sm text-foreground">{folderLabel}</p>

          {state === "linked" && (
            <p className="text-xs text-muted-foreground">Vinculada</p>
          )}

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
            data-testid="link-folder-modal-submit-btn"
            className="flex items-center gap-2 rounded-xl bg-success px-4 py-2 text-sm font-medium text-success-foreground hover:bg-success/90 focus:outline-none focus:ring-2 focus:ring-ring disabled:cursor-not-allowed disabled:opacity-60"
          >
            <Check className="h-5 w-5" aria-hidden="true" />
            {isPending ? "Vinculando..." : "Vincular"}
          </button>
        </div>
      </form>
    </FormModalShell>
  );
}
