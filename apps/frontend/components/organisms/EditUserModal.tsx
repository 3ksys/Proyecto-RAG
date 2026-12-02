/**
 * EditUserModal.tsx — Organism: el modal "Asignar acceso" (ledger D.4 pristine
 * / D.5 dirty, frames 943:23559 / 943:23575).
 *
 * PR3b, unidad 3b.4 — EL MODAL PASA A SER "ASIGNAR ACCESO"
 * -----------------------------------------------------------
 * Tenía "Nombre", "Rol" y un switch "Activo". `PATCH /users/{id}` —el endpoint
 * que asigna el sujeto de una fila existente— acepta **sólo** Área, Sub-área y
 * Nivel (el tipo de sujeto lo cambia `PUT /users/{id}/admin`, más abajo):
 *
 * - `display_name` no viaja en ese cuerpo. Se retiró el campo porque "Guardar
 *   cambios" lo descartaba en silencio; volvió en edit-user-display-name con su
 *   PROPIO guardado (sección "Nombre", abajo), nunca como parte del sujeto.
 * - `role` no existe: el enum se retiró.
 * - `status` tampoco: activar es del primer login, y el `UPDATE` nombra
 *   exactamente las dos columnas del sujeto de Miembro, así que el tipo de
 *   sujeto y la activación no pueden cambiar por el `PATCH` ni por accidente.
 *
 * O sea que los tres controles anteriores eran editables en pantalla y CERO de
 * ellos era persistible. Se reemplazan por los mismos tres selectores del alta
 * (`MemberSubjectFields`) — mismas reglas, mismo catálogo, un solo lugar que
 * las declara.
 *
 * EL CONTRATO D.4/D.5 SOBREVIVE
 * ------------------------------
 * "Guardar cambios" se habilita cuando algo cambió respecto del sujeto
 * ORIGINAL — `hasUnsavedChanges` (`lib/users/userEditDirtyCheck.ts`) sigue
 * siendo la función exacta que lo decide, ahora sobre `MemberSubjectDraft` en
 * vez de `name`/`role`/`active`.
 *
 * UN OBJETIVO ADMINISTRADOR NO SE PUEDE ASIGNAR
 * ----------------------------------------------
 * El backend responde 422 si el objetivo es administrador (`users_subject_shape`
 * haría del `UPDATE` un 500 si se lo dejara intentar). El modal lo DICE en vez
 * de ofrecer tres selectores que garantizan un error; lo que sí se le ofrece es
 * quitarle el rol (sección "Tipo de usuario", abajo).
 *
 * "TIPO DE USUARIO": CAMBIAR EL TIPO, CON CONFIRMACIÓN (asignar-rol-administrador, D6)
 * ------------------------------------------------------------------------------------
 * `frontend-app-shell §el-modal-de-usuario-cambia-el-tipo-de-sujeto-con-confirmacion`.
 * A un Miembro o sin asignar se le ofrece "Convertir en administrador"; a un
 * administrador, "Quitar rol de administrador". La sección vive FUERA de la
 * rama del catálogo de Áreas: un 403 de `GET /areas` no la oculta, porque
 * cambiar el tipo no necesita el catálogo. Su botón NO usa el testid
 * `edit-user-modal-submit-btn`, que sigue siendo sólo el envío de asignación.
 *
 * Elegir la acción no llama a nada: pasa a una vista interna de confirmación
 * (`view: "confirm"`, en el mismo `FormModalShell`, no un diálogo anidado) con
 * el texto de `adminRoleChangeText` (`lib/users/adminRoleChange.ts`). "Cancelar"
 * vuelve al formulario; confirmar llama `onSetAdminRole(user.id, !is_admin)`
 * una vez.
 *
 * Si el modal se desmonta antes de que la llamada resuelva —la autodegradación
 * limpia la sesión y `AuthGuard` se lleva la página—, lo que sigue al `await`
 * no corre (`attemptRef`, abajo). El efecto de sesión (`authStore.clear()`) NO
 * vive acá sino en el `onSuccess` de `useSetAdminRole`, que sobrevive al
 * desmontaje.
 *
 * EL PAR INCOMPLETO NO SE PUEDE MANDAR
 * --------------------------------------
 * `memberSubjectDraftProblem` es la MISMA regla que valida el alta: el par
 * `(Área, Nivel)` va completo o ausente. El botón queda deshabilitado mientras
 * el borrador esté sucio pero incompleto — evita un 422 seguro, no inventa una
 * regla más estricta que la del servidor.
 *
 * `onAssignSubject` INYECTABLE, MISMO IDIOMA QUE `NewUserModal`
 * -----------------------------------------------------------------
 * El default resuelve inmediatamente sin llamar a la API — un caller real
 * (`UsersPage`) inyecta el suyo respaldado por `useAssignUserSubject` (`PATCH
 * /users/{id}`), igual que `NewUserModal.onCreateUser` se respalda con
 * `useCreateUser`.
 *
 * "ACCESO" E "INVITACIÓN": EL CICLO DE VIDA (usuarios-invitacion-y-borrado, D9/D10)
 * --------------------------------------------------------------------------------
 * `frontend-app-shell §el-modal-de-usuario-ofrece-invitacion-y-acceso-segun-el-estado`.
 * Según el estado del usuario abierto:
 *
 * - `pending` → "Eliminar usuario" y "Desactivar usuario".
 * - `active`  → "Desactivar usuario"; si es uno mismo, oculto y en su lugar la
 *   nota "No podés desactivar tu propio usuario." (el backend respondería 422).
 * - `inactive` → "Reactivar usuario".
 *
 * Las tres pasan por la MISMA vista interna de confirmación que el cambio de
 * tipo (`view: {confirm: ...}`, en el mismo `FormModalShell`): un diálogo
 * anidado es justamente por qué se retiró el modal separado de desactivación
 * (D10), y su frase de Figma D.6 vive acá. "Cancelar" vuelve al formulario sin llamar a
 * nada; "Confirmar" llama una vez, y el éxito cierra el modal.
 *
 * Un rechazo se explica por su `problem.code` (`userActionErrorCopy`, contexto
 * "action"); sin `code` conocido, el criterio de la asignación de Área y Nivel:
 * el mensaje del `Error` o un genérico.
 *
 * "Reenviar invitación" (sección "Invitación") existe sólo para un `pending` y
 * con `invitationsEnabled`; con el envío apagado NO se dibuja, ni deshabilitado:
 * el backend lo rechazaría con 409 `invitations_disabled`. Llama sin
 * confirmación y muestra el resultado dentro del modal, que sigue abierto.
 *
 * "NOMBRE": SU PROPIO GUARDADO (edit-user-display-name, OpenProject #55744)
 * -------------------------------------------------------------------------
 * `frontend-app-shell §el-modal-de-usuario-edita-el-nombre-con-su-propio-guardado`.
 * Un `TextField` con el `display_name` vigente (tope `DISPLAY_NAME_MAX_LENGTH`) y
 * un botón "Guardar nombre" que llama `onRenameUser(user.id, valorRecortado)`
 * (`PUT /users/{id}/display-name`). Para todo estado, para un administrador y
 * para uno mismo.
 *
 * Es INDEPENDIENTE del formulario del sujeto: su estado (`nameDraft`,
 * `savedName`, `nameStatus`) vive fuera de `original`/`current`, así que editar
 * el nombre nunca habilita "Guardar cambios" ni cuenta para `hasUnsavedChanges`,
 * y "Guardar cambios" nunca lo envía. "Guardar nombre" está deshabilitado con el
 * valor recortado vacío o idéntico al vigente.
 *
 * El éxito NO cierra el modal (no es una acción de ciclo de vida): muestra
 * "Nombre actualizado.", pasa el nombre al encabezado y lo toma como vigente.
 * El error queda dentro de la sección, conservando lo escrito. El nombre de la
 * sesión (si es uno mismo) NO se toca acá: lo escribe el `onSuccess` de
 * `useRenameUser`, que sobrevive al desmontaje.
 *
 * UN RESULTADO VIEJO NO TOCA UN MODAL QUE YA NO ES EL SUYO (`attemptRef`)
 * -----------------------------------------------------------------------
 * Antes había un `mountedRef`, que sólo cubría el desmontaje. No alcanzaba: el
 * modal se puede cerrar y reabrir sobre OTRO usuario sin desmontarse, y un
 * "Eliminar" lento que resolviera recién entonces cerraba el modal reabierto.
 * Ahora cada acción —asignar, cambiar el tipo, eliminar, desactivar, reactivar,
 * reenviar, renombrar— toma el número de intento vigente; abrir, cerrar, cambiar de usuario
 * o desmontar lo avanza, y el resultado (o el error) de un intento viejo se
 * descarta. Mismo idioma que `NewUserModal` (RELIABILITY-001).
 */

"use client";

import { useEffect, useRef, useState } from "react";
import type { FormEvent } from "react";
import { Check } from "lucide-react";
import { FormModalShell } from "@/components/organisms/FormModalShell";
import { MemberSubjectFields } from "@/components/molecules/MemberSubjectFields";
import { TextField } from "@/components/ui/text-field";
import { cn } from "@/lib/utils";
import { hasUnsavedChanges } from "@/lib/users/userEditDirtyCheck";
import { adminRoleChangeText } from "@/lib/users/adminRoleChange";
import { userActionErrorCopy } from "@/lib/users/userActionErrors";
import {
  draftFromSubject,
  isMemberSubjectDraftComplete,
  toSubjectPayload,
} from "@/lib/users/memberSubjectDraft";
import type { MemberSubjectDraft, SubjectPayload } from "@/lib/users/memberSubjectDraft";
import { DISPLAY_NAME_MAX_LENGTH } from "@/types/api";
import type { Area } from "@/types/api";
import type { AssignSubjectTarget } from "@/types/users";

// No parameters: a true no-op never reads them, and a 0-arg function is
// assignable wherever a 2-arg `(userId, subject) => Promise<void>` is expected
// (callers may always pass more arguments than a function declares).
async function defaultAssignSubject(): Promise<void> {
  // Mock-only default. `UsersPage` supplies a real handler backed by
  // `useAssignUserSubject` (`PATCH /users/{id}`); a caller/test that needs the
  // submitting/error states injects its own promise instead.
}

// Same idiom as `defaultAssignSubject`: `UsersPage` injects a real handler
// backed by `useSetAdminRole` (`PUT /users/{id}/admin`).
async function defaultSetAdminRole(): Promise<void> {}

// Mismo idioma: `UsersPage` inyecta handlers respaldados por `useDeleteUser`
// (`DELETE /users/{id}`) y `useSetUserDeactivation` (`PUT /users/{id}/deactivation`).
async function defaultDeleteUser(): Promise<void> {}
async function defaultSetDeactivation(): Promise<void> {}
// Mismo idioma: `UsersPage` inyecta uno respaldado por `useRenameUser`
// (`PUT /users/{id}/display-name`).
async function defaultRenameUser(): Promise<void> {}
// Un mock que no envía nada no puede afirmar que envió: el default es `failed`.
// `UsersPage` inyecta el real, respaldado por `useResendInvitation`.
async function defaultResendInvitation(): Promise<ResendOutcome> {
  return "failed";
}

/** Lo que el reenvío informa (`POST /users/{id}/invitation` → `status`). */
export type ResendOutcome = "sent" | "failed";

/** Las acciones de ciclo de vida que pasan por confirmación. */
type LifecycleAction = "delete" | "deactivate" | "reactivate";

/** El formulario, o la confirmación de una acción — en el mismo `FormModalShell`. */
type ModalView = "form" | { confirm: "role" | LifecycleAction };

const LIFECYCLE_TITLE: Record<LifecycleAction, string> = {
  delete: "Eliminar usuario",
  deactivate: "Desactivar usuario",
  reactivate: "Reactivar usuario",
};

const LIFECYCLE_FALLBACK_ERROR: Record<LifecycleAction, string> = {
  delete: "No se pudo eliminar el usuario. Intentá de nuevo.",
  deactivate: "No se pudo desactivar al usuario. Intentá de nuevo.",
  reactivate: "No se pudo reactivar al usuario. Intentá de nuevo.",
};

/** Las líneas de cada confirmación de ciclo de vida (spec: copia literal). */
function lifecycleConfirmLines(action: LifecycleAction, email: string): string[] {
  if (action === "delete") {
    return ["Si esta persona tiene cuenta de Google de Tekiio, igual va a poder ingresar."];
  }
  if (action === "deactivate") {
    return [
      `Al desactivar al usuario ${email} éste perderá el acceso a la plataforma de forma inmediata.`,
      "Sus datos se conservan. Podés reactivarlo cuando quieras.",
    ];
  }
  return [];
}

/** Copia por `problem.code`; sin `code` conocido, el mensaje del `Error` o el genérico. */
function actionErrorMessage(err: unknown, fallback: string): string {
  return userActionErrorCopy(err, "action") ?? (err instanceof Error ? err.message : fallback);
}

/** Botón secundario de las secciones "Tipo de usuario", "Invitación" y "Acceso". */
const SECONDARY_ACTION_CLASS =
  "self-start rounded-xl border border-border px-4 py-2 text-sm font-medium text-foreground hover:bg-muted focus:outline-none focus:ring-2 focus:ring-ring disabled:cursor-not-allowed disabled:opacity-60";

export interface EditUserModalProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  /** El usuario al que se le asigna acceso — identidad EN LECTURA + el sujeto
   * ACTUAL, del que se derivan los valores ORIGINALES del formulario. */
  user: AssignSubjectTarget;
  /** El catálogo real de `GET /areas` (`useAreas`) — nunca derivado de la lista. */
  areas: Area[];
  /**
   * Por qué el catálogo no está disponible, cuando no está. `GET /areas` está
   * gateado con `asignar_area_subarea_nivel`, distinto del permiso de gestión
   * de usuarios, así que un 403 del catálogo es un caso REAL. Con esto puesto,
   * los tres campos no se dibujan: tres selectores vacíos se leerían como "no
   * hay Áreas".
   */
  areasNotice?: string | null;
  /** Injectable for tests/callers; defaults to a mock that resolves immediately. */
  onAssignSubject?: (userId: string, subject: SubjectPayload) => Promise<void>;
  /**
   * Cambia el tipo de sujeto (`PUT /users/{id}/admin`). Recibe el valor OPUESTO
   * al tipo actual. Injectable; defaults to a mock that resolves immediately.
   */
  onSetAdminRole?: (userId: string, isAdmin: boolean) => Promise<void>;
  /** El usuario abierto es quien está usando la aplicación (`claims.sub`). */
  isSelf?: boolean;
  /** Elimina un `pending` (`DELETE /users/{id}`). Injectable; mock por defecto. */
  onDeleteUser?: (userId: string) => Promise<void>;
  /**
   * Desactiva (`true`) o reactiva (`false`) (`PUT /users/{id}/deactivation`).
   * Injectable; mock por defecto.
   */
  onSetDeactivation?: (userId: string, deactivated: boolean) => Promise<void>;
  /**
   * Reenvía la invitación (`POST /users/{id}/invitation`) y resuelve con su
   * resultado. Injectable; el default resuelve `failed` sin llamar a la API.
   */
  onResendInvitation?: (userId: string) => Promise<ResendOutcome>;
  /** El flag efectivo de envío (`GET /users` → `invitations_enabled`). */
  invitationsEnabled?: boolean;
  /**
   * Renombra (`PUT /users/{id}/display-name`) con el valor YA recortado.
   * Injectable; mock por defecto.
   */
  onRenameUser?: (userId: string, displayName: string) => Promise<void>;
}

export function EditUserModal({
  open,
  onOpenChange,
  user,
  areas,
  areasNotice = null,
  onAssignSubject = defaultAssignSubject,
  onSetAdminRole = defaultSetAdminRole,
  isSelf = false,
  onDeleteUser = defaultDeleteUser,
  onSetDeactivation = defaultSetDeactivation,
  onResendInvitation = defaultResendInvitation,
  invitationsEnabled = false,
  onRenameUser = defaultRenameUser,
}: EditUserModalProps) {
  const original = draftFromSubject(user.subject);
  const [current, setCurrent] = useState<MemberSubjectDraft>(original);
  const [status, setStatus] = useState<"idle" | "pending" | "error">("idle");
  const [error, setError] = useState<string | null>(null);
  const [view, setView] = useState<ModalView>("form");
  const [resendOutcome, setResendOutcome] = useState<ResendOutcome | null>(null);
  // La sección "Nombre": estado PROPIO, fuera del formulario del sujeto.
  const [savedName, setSavedName] = useState(user.display_name);
  const [nameDraft, setNameDraft] = useState(user.display_name);
  const [nameStatus, setNameStatus] = useState<"idle" | "pending" | "saved" | "error">("idle");
  const [nameError, setNameError] = useState<string | null>(null);

  // Número de intento vigente — ver "UN RESULTADO VIEJO" en el docstring.
  const attemptRef = useRef(0);
  // Desmontar también lo avanza: nada escribe estado en un modal que ya no está.
  useEffect(
    () => () => {
      attemptRef.current += 1;
    },
    []
  );

  // Re-sync al sujeto ACTUAL cada vez que el modal (re)abre — mirrors
  // NewUserModal's own re-arm-on-open rationale. Keyed on `user.id` (no en el
  // objeto entero) para que un re-render del padre ajeno a esta edición nunca
  // pise un cambio en curso para el MISMO usuario.
  //
  // Abrir, cerrar o cambiar de usuario invalida cualquier acción en curso.
  useEffect(() => {
    attemptRef.current += 1;
    if (open) {
      setCurrent(draftFromSubject(user.subject));
      setStatus("idle");
      setError(null);
      setView("form");
      setResendOutcome(null);
      setSavedName(user.display_name);
      setNameDraft(user.display_name);
      setNameStatus("idle");
      setNameError(null);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [open, user.id]);

  const isAdmin = user.subject.is_admin;
  const isPendingUser = user.status === "pending";
  const catalogUnavailable = areasNotice !== null;
  const dirty = hasUnsavedChanges(original, current);
  const complete = isMemberSubjectDraftComplete(current);
  const isPending = status === "pending";
  // Ofrecer el envío de asignación para un objetivo Administrador o sin
  // catálogo garantizaría un envío imposible: el primero es 422 por
  // `users_subject_shape`, el segundo no tiene de dónde salir un id válido.
  // Quitarle el rol a un administrador es otra acción, con su propio botón.
  const canSubmit = !isAdmin && !catalogUnavailable && dirty && complete;
  const trimmedName = nameDraft.trim();
  const isRenaming = nameStatus === "pending";
  const canSaveName = trimmedName !== "" && trimmedName !== savedName && !isRenaming;
  const confirmText = adminRoleChangeText({
    makeAdmin: !isAdmin,
    isSelf,
    targetStatus: user.status,
    targetHasLevel: user.subject.level_id !== null,
  });

  async function handleSubmit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    // Defense in depth: the button is already `disabled` while it cannot
    // submit, but a native form can still be submitted (e.g. Enter in a field).
    if (!canSubmit) return;
    const attempt = attemptRef.current;
    setStatus("pending");
    setError(null);
    try {
      await onAssignSubject(user.id, toSubjectPayload(current));
      if (attempt !== attemptRef.current) return;
      setStatus("idle");
      onOpenChange(false);
    } catch (err) {
      if (attempt !== attemptRef.current) return;
      setStatus("error");
      setError(
        err instanceof Error ? err.message : "No se pudo asignar el acceso. Intentá de nuevo."
      );
    }
  }

  async function handleConfirmRoleChange() {
    const attempt = attemptRef.current;
    setStatus("pending");
    setError(null);
    try {
      await onSetAdminRole(user.id, !isAdmin);
      if (attempt !== attemptRef.current) return;
      setStatus("idle");
      onOpenChange(false);
    } catch (err) {
      if (attempt !== attemptRef.current) return;
      setStatus("error");
      setError(
        err instanceof Error
          ? err.message
          : "No se pudo cambiar el tipo de usuario. Intentá de nuevo."
      );
    }
  }

  async function handleConfirmLifecycle(action: LifecycleAction) {
    const attempt = attemptRef.current;
    setStatus("pending");
    setError(null);
    try {
      if (action === "delete") {
        await onDeleteUser(user.id);
      } else {
        await onSetDeactivation(user.id, action === "deactivate");
      }
      if (attempt !== attemptRef.current) return;
      setStatus("idle");
      onOpenChange(false);
    } catch (err) {
      if (attempt !== attemptRef.current) return;
      setStatus("error");
      setError(actionErrorMessage(err, LIFECYCLE_FALLBACK_ERROR[action]));
    }
  }

  async function handleResendInvitation() {
    const attempt = attemptRef.current;
    setStatus("pending");
    setError(null);
    setResendOutcome(null);
    try {
      const outcome = await onResendInvitation(user.id);
      if (attempt !== attemptRef.current) return;
      setStatus("idle");
      setResendOutcome(outcome);
    } catch (err) {
      if (attempt !== attemptRef.current) return;
      setStatus("error");
      setError(actionErrorMessage(err, "No se pudo reenviar la invitación. Intentá de nuevo."));
    }
  }

  async function handleRename() {
    if (!canSaveName) return;
    const attempt = attemptRef.current;
    const name = trimmedName;
    setNameStatus("pending");
    setNameError(null);
    try {
      await onRenameUser(user.id, name);
      if (attempt !== attemptRef.current) return;
      setSavedName(name);
      setNameDraft(name);
      setNameStatus("saved");
    } catch (err) {
      if (attempt !== attemptRef.current) return;
      setNameStatus("error");
      setNameError(
        err instanceof Error ? err.message : "No se pudo guardar el nombre. Intentá de nuevo."
      );
    }
  }

  function openConfirm(confirm: "role" | LifecycleAction) {
    setStatus("idle");
    setError(null);
    setResendOutcome(null);
    setView({ confirm });
  }

  function handleCancelConfirm() {
    setView("form");
    setStatus("idle");
    setError(null);
  }

  const errorAlert =
    status === "error" ? (
      <p className="mt-4 text-xs text-destructive" role="alert">
        {error}
      </p>
    ) : null;

  if (view !== "form") {
    const action = view.confirm;
    const isRole = action === "role";
    const lines = isRole ? [] : lifecycleConfirmLines(action, user.email);
    return (
      <FormModalShell open={open} onOpenChange={onOpenChange} title="Asignar acceso">
        <div className="flex flex-col gap-3">
          <span className="text-base font-medium leading-6 text-foreground">
            {isRole ? confirmText.title : LIFECYCLE_TITLE[action]}
          </span>
          <span className="text-sm text-muted-foreground">
            {savedName} · {user.email}
          </span>
          {isRole ? (
            <ul className="flex list-disc flex-col gap-1 pl-5 text-sm text-foreground">
              {confirmText.consequences.map((line) => (
                <li key={line}>{line}</li>
              ))}
            </ul>
          ) : (
            lines.map((line) => (
              <p key={line} className="text-sm text-foreground">
                {line}
              </p>
            ))
          )}
        </div>

        {errorAlert}

        <div className="flex justify-end gap-[10px] pt-[14px]">
          <button
            type="button"
            onClick={handleCancelConfirm}
            disabled={isPending}
            className="rounded-xl px-4 py-2 text-sm font-medium leading-5 text-foreground hover:bg-muted focus:outline-none focus:ring-2 focus:ring-ring disabled:cursor-not-allowed disabled:opacity-60"
          >
            Cancelar
          </button>
          <button
            type="button"
            onClick={isRole ? handleConfirmRoleChange : () => handleConfirmLifecycle(action)}
            disabled={isPending}
            aria-busy={isPending}
            data-testid={
              isRole ? "edit-user-modal-role-confirm-btn" : "edit-user-modal-lifecycle-confirm-btn"
            }
            className={cn(
              "rounded-xl px-4 py-2 text-sm font-medium focus:outline-none focus:ring-2 focus:ring-ring disabled:cursor-not-allowed",
              action === "reactivate"
                ? "bg-success text-success-foreground hover:bg-success/90"
                : "bg-destructive text-destructive-foreground hover:bg-destructive/90",
              isPending && "opacity-60"
            )}
          >
            {isRole
              ? isPending
                ? "Guardando..."
                : confirmText.confirmLabel
              : isPending
                ? "Confirmando..."
                : "Confirmar"}
          </button>
        </div>
      </FormModalShell>
    );
  }

  return (
    <FormModalShell open={open} onOpenChange={onOpenChange} title="Asignar acceso">
      <form onSubmit={handleSubmit}>
        <div className="flex flex-col gap-5">
          <div className="flex flex-col gap-1">
            <span className="text-base font-medium leading-6 text-foreground">
              {savedName}
            </span>
            <span className="text-sm text-muted-foreground">{user.email}</span>
          </div>

          {/* Su propio guardado: no es parte del formulario del sujeto. */}
          <div
            className="flex flex-col gap-2 border-t border-border pt-4"
            data-testid="edit-user-modal-name-section"
          >
            <TextField
              label="Nombre"
              value={nameDraft}
              maxLength={DISPLAY_NAME_MAX_LENGTH}
              onChange={(e) => {
                setNameDraft(e.target.value);
                if (nameStatus === "saved") setNameStatus("idle");
              }}
              onKeyDown={(e) => {
                // El campo vive dentro del <form> del sujeto: Enter guarda el NOMBRE,
                // nunca envía la asignación.
                if (e.key === "Enter") {
                  e.preventDefault();
                  void handleRename();
                }
              }}
              disabled={isRenaming}
              autoComplete="off"
            />
            <button
              type="button"
              onClick={handleRename}
              disabled={!canSaveName}
              aria-busy={isRenaming}
              data-testid="edit-user-modal-save-name-btn"
              className={SECONDARY_ACTION_CLASS}
            >
              {isRenaming ? "Guardando..." : "Guardar nombre"}
            </button>
            {nameStatus === "saved" && (
              <p className="text-xs text-muted-foreground" role="status">
                Nombre actualizado.
              </p>
            )}
            {nameStatus === "error" && (
              <p className="text-xs text-destructive" role="alert">
                {nameError}
              </p>
            )}
          </div>

          {isAdmin ? (
            <p className="text-xs text-muted-foreground">
              Este usuario es administrador de la organización: no se le puede asignar Área,
              Sub-área ni Nivel.
            </p>
          ) : catalogUnavailable ? (
            <p className="text-xs text-muted-foreground">{areasNotice}</p>
          ) : (
            <MemberSubjectFields
              value={current}
              areas={areas}
              onChange={setCurrent}
              disabled={isPending}
            />
          )}

          {/* Fuera de la rama del catálogo: cambiar el tipo no necesita `GET /areas`. */}
          <div className="flex flex-col gap-2 border-t border-border pt-4">
            <span className="text-sm font-medium text-foreground">Tipo de usuario</span>
            <span className="text-xs text-muted-foreground">
              {isAdmin ? "Administrador de la organización" : "Miembro o sin asignar"}
            </span>
            <button
              type="button"
              onClick={() => openConfirm("role")}
              disabled={isPending}
              data-testid="edit-user-modal-role-btn"
              className={SECONDARY_ACTION_CLASS}
            >
              {isAdmin ? "Quitar rol de administrador" : "Convertir en administrador"}
            </button>
          </div>

          {isPendingUser && invitationsEnabled && (
            <div className="flex flex-col gap-2 border-t border-border pt-4">
              <span className="text-sm font-medium text-foreground">Invitación</span>
              <button
                type="button"
                onClick={handleResendInvitation}
                disabled={isPending}
                aria-busy={isPending}
                data-testid="edit-user-modal-resend-btn"
                className={SECONDARY_ACTION_CLASS}
              >
                Reenviar invitación
              </button>
              {resendOutcome !== null && (
                <p
                  className="text-xs text-muted-foreground"
                  role="status"
                  data-testid="edit-user-modal-resend-result"
                >
                  {resendOutcome === "sent"
                    ? `Invitación enviada a ${user.email}.`
                    : "No pudimos enviar la invitación."}
                </p>
              )}
            </div>
          )}

          <div className="flex flex-col gap-2 border-t border-border pt-4">
            <span className="text-sm font-medium text-foreground">Acceso</span>
            <div className="flex flex-wrap gap-2">
              {isPendingUser && (
                <button
                  type="button"
                  onClick={() => openConfirm("delete")}
                  disabled={isPending}
                  data-testid="edit-user-modal-delete-btn"
                  className={SECONDARY_ACTION_CLASS}
                >
                  Eliminar usuario
                </button>
              )}
              {(isPendingUser || (user.status === "active" && !isSelf)) && (
                <button
                  type="button"
                  onClick={() => openConfirm("deactivate")}
                  disabled={isPending}
                  data-testid="edit-user-modal-deactivate-btn"
                  className={SECONDARY_ACTION_CLASS}
                >
                  Desactivar usuario
                </button>
              )}
              {user.status === "inactive" && (
                <button
                  type="button"
                  onClick={() => openConfirm("reactivate")}
                  disabled={isPending}
                  data-testid="edit-user-modal-reactivate-btn"
                  className={SECONDARY_ACTION_CLASS}
                >
                  Reactivar usuario
                </button>
              )}
            </div>
            {user.status === "active" && isSelf && (
              <p className="text-xs text-muted-foreground">No podés desactivar tu propio usuario.</p>
            )}
          </div>
        </div>

        {errorAlert}

        <div className="flex justify-end gap-[10px] pt-[14px]">
          <button
            type="button"
            onClick={() => onOpenChange(false)}
            disabled={isPending}
            className="rounded-xl px-4 py-2 text-sm font-medium leading-5 text-foreground hover:bg-muted focus:outline-none focus:ring-2 focus:ring-ring disabled:cursor-not-allowed disabled:opacity-60"
          >
            Cancelar
          </button>
          {!isAdmin && !catalogUnavailable && (
            <button
              type="submit"
              disabled={!canSubmit || isPending}
              aria-busy={isPending}
              data-testid="edit-user-modal-submit-btn"
              className={cn(
                "flex items-center gap-2 rounded-xl px-4 py-2 text-sm font-medium focus:outline-none focus:ring-2 focus:ring-ring disabled:cursor-not-allowed",
                dirty && complete
                  ? "bg-success text-success-foreground hover:bg-success/90"
                  : "bg-muted text-muted-foreground",
                isPending && "opacity-60"
              )}
            >
              <Check className="h-5 w-5" aria-hidden="true" />
              {isPending ? "Guardando..." : "Guardar cambios"}
            </button>
          )}
        </div>
      </form>
    </FormModalShell>
  );
}
