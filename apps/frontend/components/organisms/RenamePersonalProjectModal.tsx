/**
 * RenamePersonalProjectModal.tsx — E.14, "Renombrar proyecto".
 *
 * Figma `2395:20631` (600×234). Same shell/footer recipe
 * `NewPersonalProjectModal` already uses (`FormModalShell`, `bg-success` +
 * `Check` on submit, borderless text "Cancelar") — this modal only differs
 * in that the field starts PRE-FILLED with the project's current name.
 *
 * PURELY CONTROLLED over its own submission, same split as
 * `NewPersonalProjectModal`: the caller owns `open` and supplies `onRename`,
 * which either resolves (the modal closes) or rejects with a message this
 * modal renders verbatim.
 *
 * SUBMIT IS DISABLED WHEN THE TRIMMED NAME EQUALS `currentName` OR IS BLANK
 * ---------------------------------------------------------------------------
 * There is nothing to save in either case, and issuing a PATCH with the same
 * name would be a request with no effect, indistinguishable from a bug that
 * fires on every open without an edit.
 *
 * No backend gap: `PATCH /personal-projects/{project_id}` already accepts
 * `name` — this modal invents no new endpoint.
 *
 * Spec: personal-projects §fijar-proyecto-es-personal-y-observable.
 */

"use client";

import { useState } from "react";
import { Check } from "lucide-react";
import { FormModalShell } from "@/components/organisms/FormModalShell";
import { TextField } from "@/components/ui/text-field";
import { PROJECT_NAME_MAX_LENGTH } from "@/components/organisms/NewPersonalProjectModal";

export interface RenamePersonalProjectModalProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  /** The project's name before this rename. */
  currentName: string;
  /**
   * Renames the project. Resolves on success (the modal closes); rejects with
   * an `Error` whose message is rendered verbatim as the form's error. The
   * caller maps HTTP status codes to that message — this component never
   * learns them.
   */
  onRename: (name: string) => Promise<void>;
}

export function RenamePersonalProjectModal({
  open,
  onOpenChange,
  currentName,
  onRename,
}: RenamePersonalProjectModalProps) {
  const [name, setName] = useState(currentName);
  const [error, setError] = useState<string | null>(null);
  const [isSubmitting, setIsSubmitting] = useState(false);

  const trimmedName = name.trim();
  const canSubmit =
    trimmedName.length > 0 && trimmedName !== currentName && !isSubmitting;

  function reset() {
    setName(currentName);
    setError(null);
  }

  function close() {
    reset();
    onOpenChange(false);
  }

  async function handleSubmit(event: React.FormEvent) {
    event.preventDefault();
    if (!canSubmit) return;

    setIsSubmitting(true);
    setError(null);
    try {
      await onRename(trimmedName);
      onOpenChange(false);
    } catch (err) {
      setError(
        err instanceof Error && err.message
          ? err.message
          : "No se pudo renombrar el proyecto. Intentá de nuevo."
      );
    } finally {
      setIsSubmitting(false);
    }
  }

  return (
    <FormModalShell
      open={open}
      onOpenChange={(nextOpen) => {
        if (isSubmitting && !nextOpen) return;
        if (!nextOpen) close();
        else onOpenChange(true);
      }}
      title="Renombrar proyecto"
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
            data-testid="rename-personal-project-error"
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
            {isSubmitting ? "Guardando..." : "Guardar"}
          </button>
        </div>
      </form>
    </FormModalShell>
  );
}
