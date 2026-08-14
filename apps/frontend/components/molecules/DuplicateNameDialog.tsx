/**
 * DuplicateNameDialog.tsx — Pure presentation molecule over
 * components/ui/dialog.tsx, same shape as `DeleteConfirmDialog`.
 *
 * Renders the decision point for a duplicate-name conflict raised by either
 * a real server 409 (`type: "https://mobeats.io/problems/duplicate-source-name"`,
 * source-duplicate-detection design.md D3) OR the non-authoritative client
 * precheck against the `useSources` cache (task 3.8) — the caller
 * (`CreateSourceForm`, organism) decides which and supplies the props
 * either way. This component never distinguishes the two: it only renders
 * what it is told.
 *
 * Each action renders IF AND ONLY IF the caller enabled it:
 *   - "Sobrescribir" iff `canOverwrite` — mirrors the server's
 *     `overwrite_available`, which is CONDICIONAL hoy (D1b, ya entregado):
 *     el endpoint multipart lo calcula como `conflicting.source_type ===
 *     "manual"`, mientras que el endpoint JSON lo deja en `false` fijo — eso
 *     último es diseño (D6: overwrite es multipart-only), no una pendiente.
 *   - "Guardar como nueva versión" iff `suggestedName` is not `null` — the
 *     server's bounded `" (2)".." (100)"` search (design.md D5) can be
 *     exhausted, or the client precheck (task 3.8) may not know one at all.
 * Both can be hidden at once (the client-precheck case): the dialog still
 * renders, with only "Cancelar" available — not a dead end, since the user
 * can still close it and pick a different name themselves.
 *
 * PURE: no hooks beyond React's own, no store reads, no HTTP calls, no
 * mutation state of its own — `CreateSourceForm` owns both possible
 * resubmits (overwrite / suffix) and is the exclusive owner of conflict
 * state (design.md "Frontend" contract).
 *
 * Spec requirement: duplicate-name-dialog-molecule-pura-controlada
 */

import {
  Dialog,
  DialogContent,
  DialogHeader,
  DialogTitle,
  DialogDescription,
  DialogFooter,
} from "@/components/ui/dialog";

// ---------------------------------------------------------------------------
// Props
// ---------------------------------------------------------------------------

export interface DuplicateNameDialogProps {
  /** Controlled open state — the caller decides when to close it. */
  open: boolean;
  /** The exact name the user attempted to submit (never a generic label). */
  attemptedName: string;
  /**
   * The `source_type` of the row that already owns `attemptedName`, when
   * known — `null` for the client precheck if the cached summary somehow
   * lacks it (defensive; `SourceSummary.type` is required in practice).
   */
  existingSourceType: string | null;
  /**
   * The server-suggested, sufixed free name (design.md D5), or `null` when
   * unknown (client precheck) or exhausted (server searched 99 candidates
   * and found none free). Gates "Guardar como nueva versión".
   */
  suggestedName: string | null;
  /**
   * Whether an overwrite resubmit is offered. Mirrors the server's
   * `overwrite_available` — `false` for every JSON conflict and every
   * non-`manual` multipart conflict today (design.md D6), and always
   * `false` for the client precheck (it cannot know this authoritatively).
   * Gates "Sobrescribir".
   */
  canOverwrite: boolean;
  /** Called when the user confirms overwriting the existing source. */
  onOverwrite: () => void;
  /** Called when the user confirms saving as a new, suffixed name. */
  onSaveAsNewVersion: () => void;
  /** Called with `false` on cancel/dismiss; the caller applies it to `open`. */
  onOpenChange: (open: boolean) => void;
  /** True while a resubmit mutation is in flight — disables both confirm actions. */
  isPending?: boolean;
  /**
   * True when a resubmit (overwrite o suffix) falló con este diálogo abierto.
   *
   * R2-012: acá vivía además `errorStatus?: number | null`, declarada,
   * documentada y ejercitada por un test que le pasaba `500` — pero
   * `errorMessageFor` NUNCA la recibía, así que el test discriminaba por
   * `isTimeout` y no por lo que su nombre decía medir. Se eliminó en vez de
   * cablearla: la copia genérica no depende del status, y una prop que el
   * render ignora es peor que no tenerla, porque un test verde sugiere lo
   * contrario.
   */
  hasError?: boolean;
  /**
   * True when the resubmit failure was a client-side timeout, not a
   * confirmed server rejection — takes precedence over the generic copy,
   * mirrors `DeleteConfirmDialog`'s same non-committal-copy discipline
   * (design.md D5, sources-debt-paydown precedent).
   */
  isTimeout?: boolean;
}

// ---------------------------------------------------------------------------
// Error copy
// ---------------------------------------------------------------------------

const RESUBMIT_TIMEOUT_COPY =
  "No pudimos confirmar el resultado de la operación. Puede que ya se haya completado. Actualizá la lista de fuentes antes de volver a intentarlo.";

function errorMessageFor(
  hasError: boolean,
  isTimeout: boolean
): string | null {
  if (!hasError) return null;
  if (isTimeout) return RESUBMIT_TIMEOUT_COPY;
  return "No se pudo completar la acción. Intentá de nuevo más tarde.";
}

// ---------------------------------------------------------------------------
// DuplicateNameDialog
// ---------------------------------------------------------------------------

export function DuplicateNameDialog({
  open,
  attemptedName,
  existingSourceType,
  suggestedName,
  canOverwrite,
  onOverwrite,
  onSaveAsNewVersion,
  onOpenChange,
  isPending = false,
  hasError = false,
  isTimeout = false,
}: DuplicateNameDialogProps) {
  const errorMessage = errorMessageFor(hasError, isTimeout);

  // Same dismissal guard as DeleteConfirmDialog (RESIL-106 precedent):
  // Radix still fires onOpenChange on overlay click / Escape / the header's
  // X even when the footer buttons are disabled — route every dismiss
  // request through this so a control that LOOKS disabled actually IS.
  function handleOpenChange(nextOpen: boolean) {
    if (isPending && !nextOpen) return;
    onOpenChange(nextOpen);
  }

  return (
    <Dialog open={open} onOpenChange={handleOpenChange}>
      <DialogContent closeDisabled={isPending}>
        <DialogHeader>
          <DialogTitle>{`Ya existe una fuente llamada "${attemptedName}"`}</DialogTitle>
          <DialogDescription>
            {existingSourceType
              ? `Ya hay una fuente activa de tipo "${existingSourceType}" con este nombre en el proyecto. Elegí cómo continuar.`
              : "Ya hay una fuente activa con este nombre en el proyecto. Elegí cómo continuar."}
          </DialogDescription>
        </DialogHeader>

        {errorMessage && (
          <p
            data-testid="duplicate-dialog-error-message"
            role="alert"
            className="text-sm text-danger"
          >
            {errorMessage}
          </p>
        )}

        <DialogFooter>
          <button
            type="button"
            onClick={() => handleOpenChange(false)}
            disabled={isPending}
            className="rounded-md border border-input px-4 py-2 text-sm font-medium text-foreground shadow-sm hover:bg-muted focus:outline-none focus:ring-2 focus:ring-ring disabled:opacity-60"
          >
            Cancelar
          </button>
          {suggestedName !== null && (
            <button
              type="button"
              onClick={onSaveAsNewVersion}
              disabled={isPending}
              aria-busy={isPending}
              className="rounded-md border border-input px-4 py-2 text-sm font-medium text-foreground shadow-sm hover:bg-muted focus:outline-none focus:ring-2 focus:ring-ring disabled:opacity-60"
            >
              {`Guardar como nueva versión (${suggestedName})`}
            </button>
          )}
          {canOverwrite && (
            <button
              type="button"
              onClick={onOverwrite}
              disabled={isPending}
              aria-busy={isPending}
              className="rounded-md bg-cta px-4 py-2 text-sm font-medium text-cta-foreground shadow-sm hover:bg-cta-hover focus:outline-none focus:ring-2 focus:ring-ring disabled:opacity-60"
            >
              Sobrescribir
            </button>
          )}
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
