/**
 * NewPersonalProjectModal.tsx — UC-P1, "Nuevo proyecto".
 *
 * ONE FIELD, AND THAT IS THE REQUIREMENT
 * ----------------------------------------
 * *"Crear un proyecto MUST requerir únicamente un nombre y MUST NOT tener paso
 * de configuración de compartido."* There is no visibility switch, no area or
 * level selector and no recipient picker in this file, and that absence is the
 * feature: a form that cannot express sharing cannot grow a sharing path by
 * accident. `projects-page.test.tsx`'s `new project form has no sharing
 * configuration` asserts the absence structurally (no checkbox, switch,
 * combobox or radio anywhere in the dialog) rather than by reading this
 * comment.
 *
 * It is a MODAL opened by a button, never a `/projects/new` route. From the
 * projects screen a `<Link>` to a URL the user is already on produces no state
 * change — the "Nueva consulta" defect this repo reported twice.
 *
 * PURELY CONTROLLED over its own submission: the caller owns `open` and
 * supplies `onCreate`, which either resolves (the modal closes) or rejects with
 * a message the modal renders. No hooks beyond React's own, no store reads, no
 * HTTP — same split `NewUserModal`/`users/page.tsx` already follow, so the
 * status-code-to-copy mapping lives with the caller that knows the endpoint.
 *
 * Chrome comes from `FormModalShell`, the repo's shared form-modal recipe.
 *
 * Spec: personal-projects
 *   §crear-proyecto-nace-personal-y-esta-gateado-por-permiso.
 */

"use client";

import { useState } from "react";
import { Check } from "lucide-react";
import { FormModalShell } from "@/components/organisms/FormModalShell";
import { TextField } from "@/components/ui/text-field";

/** Server bound (`api/schemas/personal_projects.py`'s `PROJECT_NAME_MAX_LEN`). */
export const PROJECT_NAME_MAX_LENGTH = 200;

export interface NewPersonalProjectModalProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  /**
   * Creates the project. Resolves on success (the modal closes and resets);
   * rejects with an `Error` whose message is rendered verbatim as the form's
   * error. The caller maps HTTP status codes to that message — this component
   * never learns them.
   */
  onCreate: (name: string) => Promise<void>;
}

export function NewPersonalProjectModal({
  open,
  onOpenChange,
  onCreate,
}: NewPersonalProjectModalProps) {
  const [name, setName] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [isSubmitting, setIsSubmitting] = useState(false);

  const trimmedName = name.trim();
  // A whitespace-only name would satisfy a naive `min_length=1` while naming
  // nothing, so the submit control is disabled on the TRIMMED value.
  const canSubmit = trimmedName.length > 0 && !isSubmitting;

  function close() {
    setName("");
    setError(null);
    onOpenChange(false);
  }

  async function handleSubmit(event: React.FormEvent) {
    event.preventDefault();
    if (!canSubmit) return;

    setIsSubmitting(true);
    setError(null);
    try {
      await onCreate(trimmedName);
      setName("");
      onOpenChange(false);
    } catch (err) {
      setError(
        err instanceof Error && err.message
          ? err.message
          : "No se pudo crear el proyecto. Intentá de nuevo."
      );
    } finally {
      setIsSubmitting(false);
    }
  }

  return (
    <FormModalShell
      open={open}
      onOpenChange={(nextOpen) => {
        // Every dismissal path routes through the same in-flight guard, so a
        // control that looks disabled cannot still discard a pending create.
        if (isSubmitting && !nextOpen) return;
        if (!nextOpen) close();
        else onOpenChange(true);
      }}
      title="Nuevo proyecto"
    >
      <form onSubmit={handleSubmit} className="flex flex-col gap-5">
        <TextField
          label="Nombre del proyecto"
          value={name}
          maxLength={PROJECT_NAME_MAX_LENGTH}
          autoComplete="off"
          onChange={(event) => setName(event.target.value)}
          disabled={isSubmitting}
        />

        {error && (
          <p
            data-testid="new-personal-project-error"
            role="alert"
            className="text-sm text-destructive"
          >
            {error}
          </p>
        )}

        <div className="flex justify-end gap-3 pt-[14px]">
          <button
            type="button"
            onClick={close}
            disabled={isSubmitting}
            className="rounded-md px-4 py-2 text-sm font-medium text-foreground hover:bg-muted focus:outline-none focus:ring-2 focus:ring-ring disabled:opacity-60"
          >
            Cancelar
          </button>
          <button
            type="submit"
            disabled={!canSubmit}
            aria-busy={isSubmitting}
            className="flex items-center gap-2 rounded-md bg-success px-4 py-2 text-sm font-medium text-success-foreground shadow-sm hover:bg-success/90 focus:outline-none focus:ring-2 focus:ring-ring disabled:opacity-60"
          >
            <Check className="h-4 w-4" aria-hidden="true" />
            {isSubmitting ? "Creando..." : "Crear proyecto"}
          </button>
        </div>
      </form>
    </FormModalShell>
  );
}
