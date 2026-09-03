/**
 * DeactivateUserModal.tsx — Organism: the "Desactivar usuario" modal (ledger D.6, frame
 * 943:23591, openspec/metrics/figma-migration-ledger.json batch D — the last item of
 * the batch).
 *
 * Shell: `FormModalShell` (extracted from `CreateSourceModal.tsx`, ledger C.3, already
 * reused by `NewUserModal.tsx`/`EditUserModal.tsx`) — same surface/radius/elevation/
 * header/close recipe, this is its fourth consumer.
 *
 * UNLIKE `NewUserModal`/`EditUserModal`, this modal has no field to edit and nothing to
 * submit via Enter, so it skips their `<form onSubmit>` wrapper. `DeleteConfirmDialog.tsx`
 * (describe the action in one sentence, then Cancelar / a filled confirm button) is the
 * closer structural precedent here, even though that component renders on the base
 * `dialog.tsx` primitives directly rather than through `FormModalShell`.
 *
 * The confirm button is a `success`-role fill (`bg-success`/`text-success-foreground`),
 * the SAME role `EditUserModal`'s own "Guardar cambios" already uses once dirty — NOT the
 * `destructive`/`danger` role `DeleteConfirmDialog.tsx` uses for its irreversible
 * "Eliminar" action. That is deliberate, not an oversight: deactivating a user is
 * REVERSIBLE — `EditUserModal.tsx` ships an "Activo" switch that turns it back on — so
 * this dialog is "confirm this change" (success semantics), not "destroy this thing"
 * (the semantics this repo reserves `destructive`/`danger` for). If a real backend later
 * makes deactivation harder to reverse than a switch flip, this choice should be
 * revisited alongside it.
 *
 * NOT WIRED to any trigger (CORRECTED, PR3b unidad 5): this used to say
 * `EditUserModal` was in the same boat, for the same reason — it no longer is.
 * `api/routers/users.py` now has `PATCH /users/{user_id}` (commit `a44e764`),
 * so `UsersPage` mounts `EditUserModal` and re-purposes `UserTableRow.tsx`'s
 * only action control (`arrow_forward`) to open it. `DeactivateUserModal`
 * stays unmounted because ITS reason still holds: no deactivate endpoint
 * exists anywhere in `api/routers/users.py` (verified by re-reading the
 * router file), and that same `arrow_forward` slot is now spoken for by the
 * assign-access flow — no second, invented row-level control is added next
 * to it. Wiring a real trigger for this modal (e.g. a row-level actions menu
 * with more than one entry) is a follow-up decision for whoever adds the
 * deactivate endpoint, not invented here.
 *
 * MOCK-ONLY: `api/routers/users.py` exists and has four routes today (`GET
 * /users`, `POST /users`, `PATCH /users/{user_id}`, `GET /users/directory`),
 * but none of them deactivates a user — see `types/users.ts` for the full
 * accounting. `onDeactivateUser` defaults to a no-op that resolves
 * immediately. Explicit states:
 *   - closed: renders nothing (Radix Dialog unmounts its content).
 *   - open: nothing here can be half-filled, so "open" IS the ready-to-confirm state —
 *     there is no separate pristine/dirty pair like the edit modal.
 *   - submitting: `onDeactivateUser`'s promise is in flight — Confirmar AND Cancelar are
 *     both disabled, same unmounted-component-write rationale as the sibling modals.
 *   - error: the promise rejected — inline `role="alert"` message renders, the modal
 *     stays open, and both controls re-enable.
 *
 * Cancelar calls `onOpenChange(false)` directly and NEVER `onDeactivateUser` — there is
 * no code path that ties the two together. This is the sub-batch's designated
 * mutation-test target (see `DeactivateUserModal.test.tsx`).
 */

"use client";

import { useEffect, useState } from "react";
import { Check } from "lucide-react";
import { FormModalShell } from "@/components/organisms/FormModalShell";
import type { DeactivateUserTarget } from "@/types/users";

// No parameter: a true no-op never reads its input, and a 0-arg function is assignable
// wherever a 1-arg `(userId: string) => Promise<void>` is expected (callers may always
// pass more arguments than a function declares).
async function defaultDeactivateUser(): Promise<void> {
  // Mock-only: no users backend exists yet (figma-migration-ledger.json batch D,
  // "backend" note). Resolves immediately; a caller that needs to exercise the
  // submitting/error states injects its own `onDeactivateUser` promise instead.
}

export interface DeactivateUserModalProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  /** The user about to be deactivated — supplies `id` (the mock call's argument) and
   * `email` (interpolated into the confirmation copy). */
  user: DeactivateUserTarget;
  /** Injectable for tests/callers; defaults to a mock that resolves immediately. */
  onDeactivateUser?: (userId: string) => Promise<void>;
}

export function DeactivateUserModal({
  open,
  onOpenChange,
  user,
  onDeactivateUser = defaultDeactivateUser,
}: DeactivateUserModalProps) {
  const [status, setStatus] = useState<"idle" | "pending" | "error">("idle");
  const [error, setError] = useState<string | null>(null);

  // Re-arm every time the modal (re)opens — mirrors NewUserModal/EditUserModal's own
  // reopen rationale, keyed on `user.id` so reusing one modal instance for a different
  // user never leaks a previous error into the new confirmation.
  useEffect(() => {
    if (open) {
      setStatus("idle");
      setError(null);
    }
  }, [open, user.id]);

  const isPending = status === "pending";

  function handleCancel() {
    onOpenChange(false);
  }

  async function handleConfirm() {
    setStatus("pending");
    setError(null);
    try {
      await onDeactivateUser(user.id);
      setStatus("idle");
      onOpenChange(false);
    } catch (err) {
      setStatus("error");
      setError(
        err instanceof Error ? err.message : "No se pudo desactivar al usuario. Intentá de nuevo."
      );
    }
  }

  return (
    <FormModalShell open={open} onOpenChange={onOpenChange} title="Desactivar usuario">
      <div className="flex flex-col gap-4">
        <p className="text-base font-medium leading-6 tracking-[0.5px] text-foreground">
          {`Al desactivar al usuario ${user.email} éste perderá el acceso a la plataforma de forma inmediata.`}
        </p>

        {status === "error" && (
          <p className="text-xs text-destructive" role="alert">
            {error}
          </p>
        )}

        <div className="flex justify-end gap-[10px] pt-[14px]">
          <button
            type="button"
            onClick={handleCancel}
            disabled={isPending}
            className="rounded-xl px-4 py-2 text-sm font-medium leading-5 text-foreground hover:bg-muted focus:outline-none focus:ring-2 focus:ring-ring disabled:cursor-not-allowed disabled:opacity-60"
          >
            Cancelar
          </button>
          <button
            type="button"
            onClick={handleConfirm}
            disabled={isPending}
            aria-busy={isPending}
            data-testid="deactivate-user-modal-submit-btn"
            className="flex items-center gap-2 rounded-xl bg-success px-4 py-2 text-sm font-medium text-success-foreground hover:bg-success/90 focus:outline-none focus:ring-2 focus:ring-ring disabled:cursor-not-allowed disabled:opacity-60"
          >
            <Check className="h-5 w-5" aria-hidden="true" />
            {isPending ? "Confirmando..." : "Confirmar"}
          </button>
        </div>
      </div>
    </FormModalShell>
  );
}
