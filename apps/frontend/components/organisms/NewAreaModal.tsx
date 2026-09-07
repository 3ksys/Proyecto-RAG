/**
 * NewAreaModal.tsx — Organism: el modal "Nueva área" (PR6-A-FE, unidad A-FE.3).
 *
 * Figma frame `2413:35220` — **OJO**: está mal nombrado "nuevo proyecto -
 * modal" en el archivo de Figma; el CONTENIDO (un único campo, el nombre del
 * Área) es lo normativo, no el nombre del frame (tasks.md, cluster
 * PR6-A-FE).
 *
 * `POST /areas` acepta ÚNICAMENTE `{name}` (UC-A1, api-endpoints
 * §post-areas-crea-area-con-tres-carpetas-y-tres-niveles): el servidor crea
 * el Área con sus 3 carpetas sin vincular y sus 3 Niveles sin permisos, en una
 * sola transacción. Este modal no arma ni pide ninguna otra cosa.
 *
 * Shell reutilizado: `FormModalShell` — mismo patrón que `NewUserModal.tsx`
 * (título, campo, error `role="alert"`, estado pendiente, Cancelar/Submit).
 */

"use client";

import { useEffect, useState } from "react";
import type { FormEvent } from "react";
import { Check } from "lucide-react";
import { FormModalShell } from "@/components/organisms/FormModalShell";
import { TextField } from "@/components/ui/text-field";
import type { CreateAreaRequest } from "@/types/api";

// No parameter: a true no-op never reads its input, mirrors NewUserModal.tsx's
// defaultCreateUser. UsersPage's Area equivalent (`AreasList.tsx`) always
// supplies a real handler backed by `useCreateArea`.
async function defaultCreateArea(): Promise<void> {}

export interface NewAreaModalProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  /** Injectable for tests/callers; defaults to a mock that resolves immediately. */
  onCreateArea?: (input: CreateAreaRequest) => Promise<void>;
}

export function NewAreaModal({
  open,
  onOpenChange,
  onCreateArea = defaultCreateArea,
}: NewAreaModalProps) {
  const [name, setName] = useState("");
  const [status, setStatus] = useState<"idle" | "pending" | "error">("idle");
  const [error, setError] = useState<string | null>(null);

  // Re-arm to pristine every time the modal (re)opens — same idiom as
  // NewUserModal.tsx.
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
    // Defense in depth: the button is already `disabled` while incomplete, but
    // a native form can still be submitted (e.g. Enter in the field).
    if (!canSubmit) return;
    setStatus("pending");
    setError(null);
    try {
      await onCreateArea({ name: name.trim() });
      setStatus("idle");
      onOpenChange(false);
    } catch (err) {
      setStatus("error");
      setError(err instanceof Error ? err.message : "No se pudo crear el área. Intentá de nuevo.");
    }
  }

  return (
    <FormModalShell open={open} onOpenChange={onOpenChange} title="Nueva área">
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
            data-testid="new-area-modal-submit-btn"
            className="flex items-center gap-2 rounded-xl bg-success px-4 py-2 text-sm font-medium text-success-foreground hover:bg-success/90 focus:outline-none focus:ring-2 focus:ring-ring disabled:cursor-not-allowed disabled:opacity-60"
          >
            <Check className="h-5 w-5" aria-hidden="true" />
            {isPending ? "Creando..." : "Crear área"}
          </button>
        </div>
      </form>
    </FormModalShell>
  );
}
