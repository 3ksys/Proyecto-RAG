/**
 * EditUserModal.tsx — Organism: the "Editar usuario" modal, both its pristine (ledger
 * D.4, frame 943:23559) and dirty (ledger D.5, frame 943:23575) states.
 *
 * CORRECTION (verified by screenshot, both frames): frame 943:23559 is NAMED
 * "nuevo usuario - modal" in Figma but its CONTENT reads "Editar usuario" — a
 * designer copy-paste that was never renamed. This component (and its docstring)
 * follow the verified CONTENT, not the stale frame name.
 *
 * D.4 and D.5 are NOT two independent variants — they are the pristine and dirty
 * states of ONE modal, diffed:
 *
 *   |                 | D.4 pristine         | D.5 dirty        |
 *   |-----------------|-----------------------|-------------------|
 *   | Email           | disabled, prefilled  | same              |
 *   | Switch          | ON                    | OFF (toggled)     |
 *   | Guardar cambios | DISABLED (grey)       | ENABLED (green)   |
 *
 * The real contract: "Guardar cambios" enables ONLY once something actually changed
 * relative to the user's ORIGINAL values — see `lib/users/userEditDirtyCheck.ts`'s
 * `hasUnsavedChanges`, the exact function this modal calls to decide it. Neither frame
 * alone shows that; it is only visible by diffing the pair, which is why this component
 * models it as a live comparison instead of two hardcoded variants. The button's FILL
 * COLOR itself changes (grey vs. green), not merely its opacity — matching what was
 * actually verified, rather than the more common "same color, faded when disabled"
 * treatment `CreateSourceModal.tsx`'s submit button uses (that one has no grey/green
 * distinction to honor).
 *
 * Email is DISABLED deliberately — a real design decision (an existing user's email
 * cannot be changed), not a rendering accident. It always shows the REAL email from
 * `initialValues`, never the Figma frame's own filler placeholder text.
 *
 * `active` is modeled as a plain boolean, decoupled from `UserRecord.status`'s 3-way
 * model — see `types/users.ts`'s `EditableUserFields` docstring for why that mapping is
 * deliberately NOT resolved here.
 *
 * No icon on "Guardar cambios": the brief's D.3 description gives "Crear y enviar
 * invitación" an explicit 20×20 check icon, but says nothing of the kind for D.4/D.5 —
 * only the grey/green fill is verified for this button, so no icon is added here
 * without evidence for it.
 *
 * MOCK-ONLY (no `users.py` backend router exists — see `types/users.ts`): `onSaveUser`
 * defaults to a no-op that resolves immediately. Explicit states: pristine (D.4) / dirty
 * (D.5) / submitting (Guardar cambios in flight — both controls disabled, same
 * unmounted-component-write rationale as `NewUserModal.tsx`) / error (rejected promise —
 * inline `role="alert"`, modal stays open).
 */

"use client";

import { useEffect, useState } from "react";
import type { FormEvent } from "react";
import { Check } from "lucide-react";
import { FormModalShell } from "@/components/organisms/FormModalShell";
import { TextField } from "@/components/ui/text-field";
import { RoleSelectField } from "@/components/molecules/RoleSelectField";
import { Switch } from "@/components/ui/switch";
import { cn } from "@/lib/utils";
import { hasUnsavedChanges } from "@/lib/users/userEditDirtyCheck";
import type { EditableUserFields, EditUserChanges, UserRole } from "@/types/users";

// No parameters: a true no-op never reads them, and a 0-arg function is assignable
// wherever a 2-arg `(userId, changes) => Promise<void>` is expected (callers may
// always pass more arguments than a function declares).
async function defaultSaveUser(): Promise<void> {
  // Mock-only: no users backend exists yet (figma-migration-ledger.json batch D,
  // "backend" note). Resolves immediately; a caller that needs to exercise the
  // submitting/error states injects its own `onSaveUser` promise instead.
}

function fieldsFrom(user: EditableUserFields): EditUserChanges {
  return { name: user.name, role: user.role, active: user.active };
}

export interface EditUserModalProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  /** The user being edited — supplies both the disabled Email display and the
   * ORIGINAL values `hasUnsavedChanges` compares against. */
  initialValues: EditableUserFields;
  /** Injectable for tests/callers; defaults to a mock that resolves immediately. */
  onSaveUser?: (userId: string, changes: EditUserChanges) => Promise<void>;
}

export function EditUserModal({
  open,
  onOpenChange,
  initialValues,
  onSaveUser = defaultSaveUser,
}: EditUserModalProps) {
  const [current, setCurrent] = useState<EditUserChanges>(() => fieldsFrom(initialValues));
  const [status, setStatus] = useState<"idle" | "pending" | "error">("idle");
  const [error, setError] = useState<string | null>(null);

  // Re-sync to the user's ORIGINAL values every time the modal (re)opens — mirrors
  // NewUserModal's own re-arm-on-open rationale. Keyed on `initialValues.id` (not the
  // whole object) so an unrelated parent re-render mid-edit never clobbers in-progress
  // changes for the SAME user.
  useEffect(() => {
    if (open) {
      setCurrent(fieldsFrom(initialValues));
      setStatus("idle");
      setError(null);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [open, initialValues.id]);

  const original = fieldsFrom(initialValues);
  const dirty = hasUnsavedChanges(original, current);
  const isPending = status === "pending";
  const saveDisabled = isPending || !dirty;

  async function handleSubmit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    // Defense in depth: the button is already `disabled` while pristine, but a native
    // form can still be submitted (e.g. Enter in a text field) — this guard is the
    // reason that path is not dead code.
    if (!dirty) return;
    setStatus("pending");
    setError(null);
    try {
      await onSaveUser(initialValues.id, current);
      setStatus("idle");
      onOpenChange(false);
    } catch (err) {
      setStatus("error");
      setError(
        err instanceof Error
          ? err.message
          : "No se pudieron guardar los cambios. Intentá de nuevo."
      );
    }
  }

  return (
    <FormModalShell open={open} onOpenChange={onOpenChange} title="Editar usuario">
      <form onSubmit={handleSubmit}>
        <div className="flex flex-col gap-5">
          <TextField
            label="Nombre"
            value={current.name}
            onChange={(e) => setCurrent((f) => ({ ...f, name: e.target.value }))}
            disabled={isPending}
          />

          <TextField
            label="Email"
            type="email"
            value={initialValues.email}
            disabled
            readOnly
            supportingText="El email no se puede modificar en un usuario existente."
            className="disabled:cursor-not-allowed disabled:opacity-60"
          />

          <RoleSelectField
            value={current.role}
            onChange={(role: UserRole) => setCurrent((f) => ({ ...f, role }))}
            disabled={isPending}
          />

          <div className="flex items-center gap-3">
            <Switch
              checked={current.active}
              onCheckedChange={(active) => setCurrent((f) => ({ ...f, active }))}
              disabled={isPending}
              aria-label="Activo"
              data-testid="edit-user-modal-active-switch"
            />
            <span className="text-base font-medium leading-6 text-foreground">Activo</span>
          </div>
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
            disabled={saveDisabled}
            aria-busy={isPending}
            data-testid="edit-user-modal-submit-btn"
            className={cn(
              "flex items-center gap-2 rounded-xl px-4 py-2 text-sm font-medium focus:outline-none focus:ring-2 focus:ring-ring disabled:cursor-not-allowed",
              dirty
                ? "bg-success text-success-foreground hover:bg-success/90"
                : "bg-muted text-muted-foreground",
              isPending && "opacity-60"
            )}
          >
            <Check className="h-5 w-5" aria-hidden="true" />
            {isPending ? "Guardando..." : "Guardar cambios"}
          </button>
        </div>
      </form>
    </FormModalShell>
  );
}
