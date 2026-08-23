/**
 * NewUserModal.tsx — Organism: the "Nuevo usuario" modal (ledger D.3, frame 943:23543,
 * openspec/metrics/figma-migration-ledger.json batch D — sub-batch D-ii).
 *
 * Shell: `FormModalShell` (extracted from `CreateSourceModal.tsx`, ledger C.3) — D.3's
 * own ledger note confirms "Same shell as C.3's 'Cargar nueva fuente' modal: surface,
 * radius, elevation, header and actions patterns are identical."
 *
 * Fields: Nombre / Email (both `components/ui/text-field.tsx`, already adopted by
 * `CreateSourceModal.tsx`), Rol (`RoleSelectField`, shared with `EditUserModal.tsx`),
 * and an "Activo" switch (`components/ui/switch.tsx`, hand-rolled — see that file's own
 * docstring for why no Radix dependency was added). The switch defaults ON, matching
 * the Figma frame's own default state.
 *
 * MOCK-ONLY (no `users.py` backend router exists anywhere — see `types/users.ts`):
 * `onCreateUser` defaults to a no-op that resolves immediately. Every state the brief
 * requires is modeled explicitly:
 *   - pristine: freshly opened, empty Nombre/Email, no Rol selected, switch ON.
 *   - dirty: any field edited, via the controlled inputs below. Unlike the edit modal,
 *     nothing in this Figma frame gates the submit button on this (no required-field
 *     validation is specified), so this state has no separate enabled/disabled
 *     contract to encode beyond the render itself.
 *   - submitting: `onCreateUser`'s promise is in flight — submit AND Cancelar are both
 *     disabled (Cancelar too, so a close mid-flight can never let the mock promise
 *     resolve/reject against an unmounted component).
 *   - error: the promise rejected — an inline `role="alert"` message renders (the same
 *     `text-xs text-destructive` recipe `CreateSourceForm.tsx` already ships), the
 *     modal stays open, and both controls re-enable.
 *
 * Every field resets to its pristine default each time the modal transitions from
 * closed to open (not just on first mount) — otherwise a stale error message or a
 * half-filled form from a previous open would leak into the next one, since this
 * component stays mounted across `open`/`onOpenChange` toggles (only `FormModalShell`'s
 * Radix `Dialog` portal unmounts/remounts its content).
 */

"use client";

import { useEffect, useState } from "react";
import type { FormEvent } from "react";
import { Check } from "lucide-react";
import { FormModalShell } from "@/components/organisms/FormModalShell";
import { TextField } from "@/components/ui/text-field";
import { RoleSelectField } from "@/components/molecules/RoleSelectField";
import { Switch } from "@/components/ui/switch";
import type { NewUserInput, UserRole } from "@/types/users";

// No parameter: a true no-op never reads its input, and a 0-arg function is
// assignable wherever a 1-arg `(input: NewUserInput) => Promise<void>` is expected
// (callers may always pass more arguments than a function declares).
async function defaultCreateUser(): Promise<void> {
  // Mock-only: no users backend exists yet (figma-migration-ledger.json batch D,
  // "backend" note). Resolves immediately; a caller that needs to exercise the
  // submitting/error states injects its own `onCreateUser` promise instead.
}

const PRISTINE_FORM: NewUserInput = { name: "", email: "", role: "", active: true };

export interface NewUserModalProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  /** Injectable for tests/callers; defaults to a mock that resolves immediately. */
  onCreateUser?: (input: NewUserInput) => Promise<void>;
}

export function NewUserModal({
  open,
  onOpenChange,
  onCreateUser = defaultCreateUser,
}: NewUserModalProps) {
  const [form, setForm] = useState<NewUserInput>(PRISTINE_FORM);
  const [status, setStatus] = useState<"idle" | "pending" | "error">("idle");
  const [error, setError] = useState<string | null>(null);

  // Re-arm to pristine every time the modal (re)opens — see module docstring.
  useEffect(() => {
    if (open) {
      setForm(PRISTINE_FORM);
      setStatus("idle");
      setError(null);
    }
  }, [open]);

  const isPending = status === "pending";

  async function handleSubmit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    setStatus("pending");
    setError(null);
    try {
      await onCreateUser(form);
      setStatus("idle");
      onOpenChange(false);
    } catch (err) {
      setStatus("error");
      setError(
        err instanceof Error ? err.message : "No se pudo crear el usuario. Intentá de nuevo."
      );
    }
  }

  return (
    <FormModalShell open={open} onOpenChange={onOpenChange} title="Nuevo usuario">
      <form onSubmit={handleSubmit}>
        <div className="flex flex-col gap-5">
          <TextField
            label="Nombre"
            placeholder="Nombre Apellido"
            value={form.name}
            onChange={(e) => setForm((f) => ({ ...f, name: e.target.value }))}
            disabled={isPending}
          />

          <TextField
            label="Email"
            type="email"
            placeholder="correo@tekiio.com"
            value={form.email}
            onChange={(e) => setForm((f) => ({ ...f, email: e.target.value }))}
            disabled={isPending}
          />

          <RoleSelectField
            value={form.role}
            onChange={(role: UserRole) => setForm((f) => ({ ...f, role }))}
            disabled={isPending}
          />

          <div className="flex items-center gap-3">
            <Switch
              checked={form.active}
              onCheckedChange={(active) => setForm((f) => ({ ...f, active }))}
              disabled={isPending}
              aria-label="Activo"
              data-testid="new-user-modal-active-switch"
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
            disabled={isPending}
            aria-busy={isPending}
            data-testid="new-user-modal-submit-btn"
            className="flex items-center gap-2 rounded-xl bg-success px-4 py-2 text-sm font-medium text-success-foreground hover:bg-success/90 focus:outline-none focus:ring-2 focus:ring-ring disabled:cursor-not-allowed disabled:opacity-60"
          >
            <Check className="h-5 w-5" aria-hidden="true" />
            {isPending ? "Enviando..." : "Crear y enviar invitación"}
          </button>
        </div>
      </form>
    </FormModalShell>
  );
}
