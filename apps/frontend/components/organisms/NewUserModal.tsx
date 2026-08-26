/**
 * NewUserModal.tsx — Organism: the "Nuevo usuario" modal (ledger D.3, frame 943:23543,
 * openspec/metrics/figma-migration-ledger.json batch D — sub-batch D-ii).
 *
 * Shell: `FormModalShell` (extracted from `CreateSourceModal.tsx`, ledger C.3).
 *
 * CORRECTION (identity-authz-and-areas, task 5.9 — real `POST /users` wiring):
 * the ORIGINAL mock version of this modal rendered a "Nombre" text field and
 * an "Activo" switch, matching the Figma frame literally. Neither survives
 * real wiring — verified by reading `api/schemas/users.py`'s
 * `CreateUserRequest` directly:
 *   - "Nombre": the request body accepts ONLY `{email, role}`. `display_name`
 *     is NOT part of the contract — the handler derives it from the email's
 *     local part. A "Nombre" input would be typed into, submitted, and
 *     silently DISCARDED by the server — an invented-looking-real control
 *     with no effect, exactly the failure mode this task's brief warns
 *     against. Removed rather than kept as dead input.
 *   - "Activo" switch: a created user's `status` is UNCONDITIONALLY
 *     `"pending"` (`users_active_requires_idp_subject` CHECK makes an active
 *     row without an OIDC subject impossible at the database layer;
 *     activation happens on that person's FIRST login, never at creation). A
 *     switch that implied "you can make this account active right now" would
 *     misrepresent that. Replaced with a static, non-interactive note.
 *
 * Fields: Email (`components/ui/text-field.tsx`) and Rol (`RoleSelectField`,
 * shared with `EditUserModal.tsx`). Submit is disabled until BOTH are filled
 * — not because the design specifies it, but because submitting either blank
 * to the real endpoint is a guaranteed 422 round trip; gating client-side
 * avoids it without inventing a stricter rule than the backend already has
 * (`CreateUserRequest`'s own validators: non-blank email, grantable role).
 *
 * Real wiring, explicit states:
 *   - pristine: freshly opened, empty Email, no Rol selected.
 *   - dirty: either field edited via the controlled inputs below.
 *   - submitting: `onCreateUser`'s promise is in flight — submit AND
 *     Cancelar are both disabled (Cancelar too, so a close mid-flight can
 *     never let the request resolve/reject against an unmounted component).
 *   - error: the promise rejected — an inline `role="alert"` message renders
 *     (the same `text-xs text-destructive` recipe `CreateSourceForm.tsx`
 *     already ships), the modal stays open, and both controls re-enable. The
 *     CALLER (`UsersPage`) is responsible for turning a 409 (duplicate email)
 *     or other HTTP status into a tailored message before it reaches here —
 *     this component stays unaware of `ApiError`/HTTP status (architectural
 *     boundary: components/ MUST NOT import `lib/api/client.ts`, including
 *     type-only imports).
 *
 * Every field resets to its pristine default each time the modal transitions
 * from closed to open (not just on first mount) — otherwise a stale error
 * message or a half-filled form from a previous open would leak into the
 * next one, since this component stays mounted across `open`/`onOpenChange`
 * toggles (only `FormModalShell`'s Radix `Dialog` portal unmounts/remounts
 * its content).
 */

"use client";

import { useEffect, useState } from "react";
import type { FormEvent } from "react";
import { Check } from "lucide-react";
import { FormModalShell } from "@/components/organisms/FormModalShell";
import { TextField } from "@/components/ui/text-field";
import { RoleSelectField } from "@/components/molecules/RoleSelectField";
import type { CreateUserFormInput, UserRole } from "@/types/users";

// No parameter: a true no-op never reads its input, and a 0-arg function is
// assignable wherever a 1-arg `(input: CreateUserFormInput) => Promise<void>` is
// expected (callers may always pass more arguments than a function declares).
async function defaultCreateUser(): Promise<void> {
  // Runtime default when no caller supplies a real handler. `UsersPage` always
  // supplies one backed by `useCreateUser` (POST /users); this only fires for a
  // caller/test that mounts the modal standalone.
}

const PRISTINE_FORM: CreateUserFormInput = { email: "", role: "" };

export interface NewUserModalProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  /** Injectable for tests/callers; defaults to a mock that resolves immediately. */
  onCreateUser?: (input: CreateUserFormInput) => Promise<void>;
}

export function NewUserModal({
  open,
  onOpenChange,
  onCreateUser = defaultCreateUser,
}: NewUserModalProps) {
  const [form, setForm] = useState<CreateUserFormInput>(PRISTINE_FORM);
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
  const canSubmit = form.email.trim().length > 0 && form.role !== "";

  async function handleSubmit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    // Defense in depth: the button is already `disabled` while incomplete, but a
    // native form can still be submitted (e.g. Enter in the email field).
    if (!canSubmit) return;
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

          {/* Static, non-interactive note — replaces the "Activo" switch. See
              module docstring: a created user is ALWAYS `pending`, never active
              at creation, so a control implying otherwise would misrepresent
              what happens on submit. */}
          <p className="text-xs text-muted-foreground">
            El usuario se crea como Pendiente. Podrá acceder cuando inicie sesión por
            primera vez.
          </p>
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
