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
 *
 * U-02a (UAT-54779) — EL ALTA NO PROMETE UN MAIL QUE NO SE ENVÍA
 * ---------------------------------------------------------------
 * El botón decía "Crear y enviar invitación", y el sistema no envía ningún mail:
 * `POST /users` sólo crea la fila `pending`. La persona igual puede entrar —su
 * primer login con Google activa la fila—, así que el modal ahora dice "Crear
 * usuario" y, al resolver, NO se cierra solo: muestra el link de la app para que
 * el administrador se lo pase, con "Copiar link" y "Listo". El envío real es
 * U-02b (`docs/planning/pendientes.md`).
 *
 * UNA RESOLUCIÓN TARDÍA NO TOCA UN MODAL QUE YA NO ES EL SUYO. Se puede cerrar
 * con Escape u overlay mientras la creación está en curso. Cada envío toma un
 * número de intento (`attemptRef`); cerrar, reabrir o desmontar lo avanza, y el
 * resultado de un intento viejo se descarta. Sin eso, una creación lenta dejaría
 * el éxito de la persona anterior pegado en el próximo alta. La resolución nunca
 * llama a `onOpenChange`: sólo "Listo" cierra, y nada reabre.
 *
 * EL ÉXITO DICE LO QUE PASÓ CON LA INVITACIÓN (usuarios-invitacion-y-borrado, D9)
 * ------------------------------------------------------------------------------
 * `onCreateUser` resuelve con el `invitation.status` de la creación: `sent`,
 * `failed` o `disabled` (una resolución sin estado se trata como `disabled`, el
 * envío apagado). Sólo `sent` afirma que se envió una invitación; `disabled`
 * conserva el texto de U-02a sin cambios. En los TRES la URL de la app se ve
 * seleccionable, con "Copiar link" y "Listo": si la invitación no salió, el
 * administrador todavía tiene cómo avisarle.
 *
 * Un rechazo con `code` conocido se explica por su `code` (`userActionErrorCopy`,
 * contexto "create"): el 422 de dominio dice qué dominios se aceptan, armados
 * desde `allowed_domains`. Sin `code` conocido, el criterio de siempre: el
 * mensaje del `Error` que mapeó la página, o el genérico.
 */

"use client";

import { useEffect, useRef, useState } from "react";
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
import { userActionErrorCopy } from "@/lib/users/userActionErrors";
import type { Area, InvitationSendStatus } from "@/types/api";
import type { CreateUserFormInput } from "@/types/users";

// No parameter: a true no-op never reads its input, and a 0-arg function is
// assignable wherever a 1-arg `(input: CreateUserFormInput) => Promise<...>` is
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

/** La URL de la app que el administrador le pasa a la persona creada. */
function appUrl(): string {
  return typeof window === "undefined" ? "" : window.location.origin;
}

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
  /**
   * Injectable for tests/callers; defaults to a mock that resolves immediately.
   * Resuelve con el estado de la invitación del alta; sin estado = `disabled`.
   */
  onCreateUser?: (input: CreateUserFormInput) => Promise<InvitationSendStatus | void>;
}

export function NewUserModal({
  open,
  onOpenChange,
  areas,
  areasNotice = null,
  onCreateUser = defaultCreateUser,
}: NewUserModalProps) {
  const [form, setForm] = useState<CreateUserFormInput>(PRISTINE_FORM);
  const [status, setStatus] = useState<"idle" | "pending" | "error" | "success">("idle");
  const [error, setError] = useState<string | null>(null);
  const [copied, setCopied] = useState(false);
  const [invitationStatus, setInvitationStatus] = useState<InvitationSendStatus>("disabled");
  // Número de intento vigente — ver "UNA RESOLUCIÓN TARDÍA" en el docstring.
  const attemptRef = useRef(0);

  // Re-arm to pristine every time the modal (re)opens — see module docstring.
  // Abrir O cerrar invalida cualquier creación en curso.
  useEffect(() => {
    attemptRef.current += 1;
    if (open) {
      setForm(PRISTINE_FORM);
      setStatus("idle");
      setError(null);
      setCopied(false);
      setInvitationStatus("disabled");
    }
  }, [open]);

  // Desmontar también la invalida: nada escribe estado en un componente que ya no está.
  useEffect(
    () => () => {
      attemptRef.current += 1;
    },
    []
  );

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
    const attempt = attemptRef.current;
    setStatus("pending");
    setError(null);
    try {
      const invitation = await onCreateUser(form);
      if (attempt !== attemptRef.current) return;
      setInvitationStatus(invitation ?? "disabled");
      setStatus("success");
    } catch (err) {
      if (attempt !== attemptRef.current) return;
      setStatus("error");
      setError(
        userActionErrorCopy(err, "create") ??
          (err instanceof Error ? err.message : "No se pudo crear el usuario. Intentá de nuevo.")
      );
    }
  }

  async function handleCopyLink() {
    try {
      await navigator.clipboard.writeText(appUrl());
      setCopied(true);
    } catch {
      // Sin portapapeles (permiso denegado, contexto no seguro): el link sigue
      // en pantalla y se puede seleccionar a mano. No se afirma "Copiado".
      setCopied(false);
    }
  }

  if (status === "success") {
    const url = appUrl();
    const link = (
      <span
        className="select-all break-all font-medium text-foreground"
        data-testid="new-user-modal-app-link"
      >
        {url}
      </span>
    );
    return (
      <FormModalShell open={open} onOpenChange={onOpenChange} title="Nuevo usuario">
        <div className="flex flex-col gap-4">
          {invitationStatus === "sent" ? (
            <>
              <p
                className="text-sm text-foreground"
                data-testid="new-user-modal-success"
                role="status"
              >
                Usuario creado. Le enviamos una invitación a {form.email.trim()}.
              </p>
              <p className="text-sm text-foreground">{link}</p>
            </>
          ) : invitationStatus === "failed" ? (
            <p className="text-sm text-foreground" data-testid="new-user-modal-success" role="status">
              Usuario creado, pero no pudimos enviar la invitación. Podés reenviarla desde el
              detalle del usuario o pasarle este link: {link}
            </p>
          ) : (
            <p className="text-sm text-foreground" data-testid="new-user-modal-success" role="status">
              Usuario creado. Todavía no enviamos invitaciones por mail: avisale que ingrese con su
              cuenta de Google en {link}.
            </p>
          )}
          <div className="flex justify-end gap-[10px] pt-[14px]">
            <button
              type="button"
              onClick={handleCopyLink}
              className="rounded-xl px-4 py-2 text-sm font-medium leading-5 text-foreground hover:bg-muted focus:outline-none focus:ring-2 focus:ring-ring"
            >
              {copied ? "Copiado" : "Copiar link"}
            </button>
            <button
              type="button"
              onClick={() => onOpenChange(false)}
              className="flex items-center gap-2 rounded-xl bg-success px-4 py-2 text-sm font-medium text-success-foreground hover:bg-success/90 focus:outline-none focus:ring-2 focus:ring-ring"
            >
              <Check className="h-5 w-5" aria-hidden="true" />
              Listo
            </button>
          </div>
        </div>
      </FormModalShell>
    );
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
            {isPending ? "Creando..." : "Crear usuario"}
          </button>
        </div>
      </form>
    </FormModalShell>
  );
}
