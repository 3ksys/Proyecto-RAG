/**
 * NewUserModal.tsx — Organism: el modal "Nuevo usuario" (ledger D.3, frame
 * 943:23543). Shell: `FormModalShell`.
 *
 * PR3b — EL CUERPO DEL ALTA CAMBIÓ ENTERO
 * ----------------------------------------
 * `CreateUserRequest` ya no es `{email, role}`: es nombre, apellido, email y la
 * disyunción **Administrador / Área+Nivel (+Sub-área opcional)**.
 *
 * - **"Nombre" VUELVE, y "Apellido" con él.** La versión anterior los había
 *   quitado con un argumento correcto para su momento —el cuerpo aceptaba sólo
 *   `{email, role}` y `display_name` se derivaba del local-part del email, así
 *   que un input "Nombre" habría sido tipeado y descartado en silencio—. Ahora
 *   el cuerpo los pide y `display_name` se deriva de los dos.
 * - **"Rol" MUERE** con el enum: `RoleSelectField` ofrecía 5 valores que el
 *   servidor ya no acepta.
 * - **"Activo" sigue afuera**, por la razón de siempre: el usuario nace
 *   `pending` y se activa en su primer login
 *   (`users_active_requires_idp_subject` lo hace imposible de otra forma).
 *
 * UC-R1 — CON LA MARCA TILDADA, LOS TRES CAMPOS NO SE MUESTRAN
 * -------------------------------------------------------------
 * No "se muestran deshabilitados": el cuerpo de un administrador MUST NOT
 * aceptar Área/Sub-área/Nivel —el servidor responde 422, no los ignora—, así
 * que un control presente prometería una configuración que el alta rechaza.
 *
 * Y tildarla **LIMPIA** lo ya elegido. Es la parte que un test tiene que fijar:
 * un campo oculto con estado vivo es la forma más común de mandar exactamente
 * lo que el usuario cree haber descartado.
 *
 * EL SUJETO ES OPCIONAL — DIVERGENCIA DECLARADA DE UC-R1
 * ------------------------------------------------------
 * UC-R1 dice textualmente que sin la marca los tres campos son *obligatorios*.
 * Este formulario no lo cumple, a propósito y de acuerdo con el backend: el
 * auto-aprovisionamiento no obliga a asignar Área, así que la creación tampoco.
 * Quien se crea sin sujeto queda en el mismo estado que un auto-aprovisionado y
 * `PATCH /users/{id}` es la vía de asignación.
 *
 * LO QUE EL BOTÓN DE SUBMIT GATEA, Y POR QUÉ NO ES INVENTAR REGLAS
 * ----------------------------------------------------------------
 * Identidad completa (los tres no en blanco) y el sujeto en una forma que el
 * servidor acepta (par completo o ausente). No es una regla más estricta que la
 * del backend: es la MISMA, escrita una vez en
 * `lib/users/memberSubjectDraft.ts`. Lo que evita es el viaje a un 422 seguro y,
 * más importante, que la UI permita ARMAR la disyunción inválida.
 */

"use client";

import { useEffect, useState } from "react";
import type { FormEvent } from "react";
import { Check } from "lucide-react";
import { FormModalShell } from "@/components/organisms/FormModalShell";
import { TextField } from "@/components/ui/text-field";
import { MemberSubjectFields } from "@/components/molecules/MemberSubjectFields";
import {
  EMPTY_MEMBER_SUBJECT_DRAFT,
  isMemberSubjectDraftComplete,
} from "@/lib/users/memberSubjectDraft";
import type { MemberSubjectDraft } from "@/lib/users/memberSubjectDraft";
import type { Area } from "@/types/api";
import type { CreateUserFormInput } from "@/types/users";

// No parameter: a true no-op never reads its input, and a 0-arg function is
// assignable wherever a 1-arg `(input: CreateUserFormInput) => Promise<void>` is
// expected (callers may always pass more arguments than a function declares).
async function defaultCreateUser(): Promise<void> {
  // Runtime default when no caller supplies a real handler. `UsersPage` always
  // supplies one backed by `useCreateUser` (POST /users); this only fires for a
  // caller/test that mounts the modal standalone.
}

const PRISTINE_FORM: CreateUserFormInput = {
  first_name: "",
  last_name: "",
  email: "",
  is_admin: false,
  subject: EMPTY_MEMBER_SUBJECT_DRAFT,
};

export interface NewUserModalProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  /** El catálogo real de `GET /areas` (`useAreas`) — nunca derivado de la lista. */
  areas: Area[];
  /**
   * Por qué el catálogo no está disponible, cuando no está. `GET /areas` está
   * gateado con `asignar_area_subarea_nivel` y el alta con
   * `crear_editar_desactivar_usuarios`, así que un 403 del catálogo es un caso
   * REAL, no defensivo. Con esto puesto, los tres campos no se dibujan: tres
   * selectores vacíos se leerían como "no hay Áreas".
   */
  areasNotice?: string | null;
  /** Injectable for tests/callers; defaults to a mock that resolves immediately. */
  onCreateUser?: (input: CreateUserFormInput) => Promise<void>;
}

export function NewUserModal({
  open,
  onOpenChange,
  areas,
  areasNotice = null,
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
  const identityComplete =
    form.first_name.trim().length > 0 &&
    form.last_name.trim().length > 0 &&
    form.email.trim().length > 0;
  // Con la marca tildada el sujeto no participa: el estado ya está limpio
  // (`setAdmin` lo limpia), y volver a consultarlo acá invitaría a que un
  // borrador residual decidiera si el botón se habilita.
  const canSubmit =
    identityComplete && (form.is_admin || isMemberSubjectDraftComplete(form.subject));

  /**
   * Tildar la marca LIMPIA el sujeto en el mismo `setState` que la enciende.
   *
   * Escrito así y no en dos efectos separados: un `useEffect` que limpiara al
   * ver `is_admin: true` dejaría un render intermedio con los dos vivos, y ese
   * render es exactamente el que puede enviarse si el usuario aprieta Enter.
   */
  function setAdmin(isAdmin: boolean) {
    setForm((f) => ({ ...f, is_admin: isAdmin, subject: EMPTY_MEMBER_SUBJECT_DRAFT }));
  }

  function setSubject(subject: MemberSubjectDraft) {
    setForm((f) => ({ ...f, subject }));
  }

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
            label="Nombre"
            value={form.first_name}
            onChange={(e) => setForm((f) => ({ ...f, first_name: e.target.value }))}
            disabled={isPending}
          />

          <TextField
            label="Apellido"
            value={form.last_name}
            onChange={(e) => setForm((f) => ({ ...f, last_name: e.target.value }))}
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

          <div className="flex flex-col gap-1">
            <label className="flex items-center gap-3 text-sm text-foreground">
              <input
                type="checkbox"
                checked={form.is_admin}
                onChange={(e) => setAdmin(e.target.checked)}
                disabled={isPending}
                className="size-4 rounded border-input bg-background text-accent focus:ring-2 focus:ring-ring"
              />
              Es administrador de la organización
            </label>
            {/* Figma V2, D.3 — sub-línea del checkbox de administrador. */}
            <p className="pl-7 text-xs text-muted-foreground">
              Acceso completo a la plataforma, sin restricción de área
            </p>
          </div>

          {/* UC-R1: con la marca tildada, los tres campos NO se muestran. */}
          {!form.is_admin &&
            (areasNotice !== null ? (
              <p className="text-xs text-muted-foreground">{areasNotice}</p>
            ) : (
              <MemberSubjectFields
                value={form.subject}
                areas={areas}
                onChange={setSubject}
                disabled={isPending}
              />
            ))}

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
