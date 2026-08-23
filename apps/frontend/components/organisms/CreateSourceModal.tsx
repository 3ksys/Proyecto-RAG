/**
 * CreateSourceModal.tsx — Organism: the "Cargar nueva fuente" modal shell.
 *
 * Figma migration ledger C.3 ("nueva fuente - modal", frame 939:22972, file
 * 7325bmdNoMfqj4s4vtkvyV) — see openspec/metrics/figma-migration-ledger.json.
 * That exact frame was NOT present in the saved design-context artifact this
 * batch could read (which only covered the "Gestión de fuentes" page/C.1 and
 * the row/C.2); this component was built from the orchestrator's own written
 * frame description instead. Flagged here for visibility, not as a blocker.
 *
 * RESTYLES, DOES NOT REIMPLEMENT: every field, every mutation, every error/
 * duplicate-conflict path is `CreateSourceForm` (organism), rendered here
 * UNCHANGED apart from two additive, opt-in props it now accepts
 * (`hideHeading`, `renderActions` — see CreateSourceForm.tsx) so this shell
 * can supply its own Figma-styled header/footer without a duplicated
 * heading or a second, competing submit button. This modal owns none of
 * the create-source state itself.
 *
 * DEVIATIONS FROM THE FIGMA FRAME, and why:
 *
 * 1. Fields 4/5 ("File name" / "Content Type" as free-text) are NOT
 *    rendered as free-text. `CreateSourceForm`'s `manual` branch already has
 *    a JSON config shape with exactly those two fields
 *    (`ManualConfig { filename, content_type }`, types/api.ts) — but per
 *    that component's own docstring, it is "a knowingly retained, separate
 *    failing path this change does not touch": the REAL manual flow submits
 *    a `content_type` <select> plus an actual `<input type="file">` via
 *    `useUploadSource` (multipart), never the two free-text fields. The
 *    Figma frame's field 3 = "Manual" state appears to model that dead JSON
 *    path, not the shipped upload flow. Reusing the real, tested component
 *    means this modal shows the WORKING select+file-picker pair instead —
 *    correct behaviour, imperfect pixel match.
 * 2. "Tipo de fuente" renders as a native `<select>` (browser-drawn arrow),
 *    not a custom control with a Figma `arrow_drop_down` glyph — same
 *    reason: it is `CreateSourceForm`'s real, tested `SourceTypeSelector`.
 * 3. The header close control stays 24×24 via `DialogContent`'s new
 *    `closeIconClassName` prop (additive — see ui/dialog.tsx) rather than a
 *    second, duplicate close button.
 *
 * "Proyecto/s" — BACKEND-BLOCKED, same root cause as `SourceTableRow`'s
 * "Proyecto" column: `POST /projects/{project_id}/sources` creates under
 * exactly ONE project by path (verified in
 * apps/backend/.../api/routers/sources.py and schemas/sources.py — the
 * request body has no project-list field at all). The Figma frame draws
 * this as a multi-select ("Seleccionar uno o mas proyectos" +
 * `arrow_drop_down`); building that control for real would either silently
 * drop every selection but the first, or require inventing an endpoint that
 * does not exist. Instead this renders the ONE project the source will
 * actually be created in — a TRUE statement under the real endpoint — as a
 * disabled field, so it never reads as an editable control it is not.
 *
 * Spec/ledger: openspec/metrics/figma-migration-ledger.json batch C (C.3).
 */

"use client";

import { Check, ChevronDown } from "lucide-react";
import {
  Dialog,
  DialogContent,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { TextField } from "@/components/ui/text-field";
import { CreateSourceForm } from "@/components/organisms/CreateSourceForm";
import { useActiveProjectId } from "@/stores/projectStore";
import { useProjects } from "@/lib/api/useProjects";

// ---------------------------------------------------------------------------
// Props
// ---------------------------------------------------------------------------

export interface CreateSourceModalProps {
  /** Controlled open state — the caller (future ledger C.1 page) owns it. */
  open: boolean;
  /** Called with `false` on Cancelar/overlay/Escape/header X. */
  onOpenChange: (open: boolean) => void;
}

// ---------------------------------------------------------------------------
// CreateSourceModal
// ---------------------------------------------------------------------------

export function CreateSourceModal({ open, onOpenChange }: CreateSourceModalProps) {
  const activeProjectId = useActiveProjectId();
  const { data: projects } = useProjects();
  const activeProjectName =
    projects?.find((p) => p.id === activeProjectId)?.name ?? activeProjectId ?? "—";

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent
        closeIconClassName="h-6 w-6"
        className="max-w-lg gap-0 rounded-xl bg-card p-0 shadow-m3-1 sm:rounded-xl"
      >
        <DialogHeader className="space-y-0 px-8 pt-6">
          <DialogTitle className="text-2xl font-medium leading-8 text-card-foreground">
            Cargar nueva fuente
          </DialogTitle>
        </DialogHeader>

        <div className="flex flex-col gap-5 px-8 pb-6 pt-4">
          {/* Proyecto/s — see module docstring. Disabled: not a real
              multi-select, and not editable at all (there is nothing else
              to pick from the create-source form's own POV). */}
          <TextField
            label="Proyecto/s"
            value={activeProjectName}
            readOnly
            disabled
            trailingIcon={<ChevronDown className="h-4 w-4" />}
            supportingText="Esta fuente se crea en el proyecto activo únicamente: POST /sources no admite varios proyectos por fuente."
            className="disabled:cursor-not-allowed disabled:opacity-60"
            data-testid="create-source-modal-project-field"
          />

          {/* The real creation form/logic — restyled, not reimplemented. */}
          <CreateSourceForm
            hideHeading
            renderActions={({ isPending }) => (
              <div className="flex justify-end gap-[10px] pt-[14px]">
                <button
                  type="button"
                  onClick={() => onOpenChange(false)}
                  className="rounded-xl px-4 py-2 text-sm font-medium leading-5 text-foreground hover:bg-muted focus:outline-none focus:ring-2 focus:ring-ring"
                >
                  Cancelar
                </button>
                <button
                  type="submit"
                  disabled={isPending}
                  aria-busy={isPending}
                  data-testid="create-source-modal-submit-btn"
                  className="flex items-center gap-2 rounded-xl bg-success px-4 py-2 text-sm font-medium text-success-foreground hover:bg-success/90 focus:outline-none focus:ring-2 focus:ring-ring disabled:cursor-not-allowed disabled:opacity-60"
                >
                  <Check className="h-5 w-5" aria-hidden="true" />
                  {isPending ? "Cargando..." : "Crear fuente"}
                </button>
              </div>
            )}
          />
        </div>
      </DialogContent>
    </Dialog>
  );
}
