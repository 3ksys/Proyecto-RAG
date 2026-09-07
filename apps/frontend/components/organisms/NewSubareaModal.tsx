/**
 * NewSubareaModal.tsx — Organism: el modal "Nueva subárea" (PR6-A-FE, unidad
 * A-FE.4).
 *
 * Figma frame `2413:36013` — **OJO**: también está mal nombrado "nuevo
 * proyecto - modal" en Figma; el contenido normativo es el nombre de la
 * Sub-área (tasks.md, cluster PR6-A-FE).
 *
 * `POST /areas/{area_id}/subareas` acepta ÚNICAMENTE `{name}` (UC-A3,
 * api-endpoints §subareas-crud-sin-impacto-de-acceso): la Sub-área es
 * informativa, sin impacto de acceso. `areaId` es una prop fija —el Área ya
 * está determinada por el contexto (el detalle del Área abre este modal), no
 * un selector— y viaja en la URL del request, nunca en el cuerpo.
 *
 * Shell reutilizado: `FormModalShell` — mismo patrón que `NewAreaModal.tsx`.
 */

"use client";

import { useEffect, useState } from "react";
import type { FormEvent } from "react";
import { Check } from "lucide-react";
import { FormModalShell } from "@/components/organisms/FormModalShell";
import { TextField } from "@/components/ui/text-field";
import type { CreateSubareaInput } from "@/lib/api/useCreateSubarea";

async function defaultCreateSubarea(): Promise<void> {}

export interface NewSubareaModalProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  /** El Área bajo la que se crea — fija por contexto, no un selector. */
  areaId: string;
  /** Injectable for tests/callers; defaults to a mock that resolves immediately. */
  onCreateSubarea?: (input: CreateSubareaInput) => Promise<void>;
}

export function NewSubareaModal({
  open,
  onOpenChange,
  areaId,
  onCreateSubarea = defaultCreateSubarea,
}: NewSubareaModalProps) {
  const [name, setName] = useState("");
  const [status, setStatus] = useState<"idle" | "pending" | "error">("idle");
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (open) {
      setName("");
      setStatus("idle");
      setError(null);
    }
  }, [open]);

  const isPending = status === "pending";
  const canSubmit = name.trim().length > 0;

  async function handleSubmit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    if (!canSubmit) return;
    setStatus("pending");
    setError(null);
    try {
      await onCreateSubarea({ areaId, name: name.trim() });
      setStatus("idle");
      onOpenChange(false);
    } catch (err) {
      setStatus("error");
      setError(
        err instanceof Error ? err.message : "No se pudo crear la sub-área. Intentá de nuevo."
      );
    }
  }

  return (
    <FormModalShell open={open} onOpenChange={onOpenChange} title="Nueva subárea">
      <form onSubmit={handleSubmit}>
        <div className="flex flex-col gap-5">
          <TextField
            label="Nombre"
            value={name}
            onChange={(e) => setName(e.target.value)}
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
            data-testid="new-subarea-modal-submit-btn"
            className="flex items-center gap-2 rounded-xl bg-success px-4 py-2 text-sm font-medium text-success-foreground hover:bg-success/90 focus:outline-none focus:ring-2 focus:ring-ring disabled:cursor-not-allowed disabled:opacity-60"
          >
            <Check className="h-5 w-5" aria-hidden="true" />
            {isPending ? "Creando..." : "Crear subárea"}
          </button>
        </div>
      </form>
    </FormModalShell>
  );
}
