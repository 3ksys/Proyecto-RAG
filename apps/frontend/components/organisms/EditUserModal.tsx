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
 * - `display_name` no viaja en el cuerpo: se muestra en LECTURA, igual que el
 *   email.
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
 * no corre (`mountedRef`). El efecto de sesión (`authStore.clear()`) NO vive
 * acá sino en el `onSuccess` de `useSetAdminRole`, que sobrevive al desmontaje.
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
 */

"use client";

import { useEffect, useRef, useState } from "react";
import type { FormEvent } from "react";
import { Check } from "lucide-react";
import { FormModalShell } from "@/components/organisms/FormModalShell";
import { MemberSubjectFields } from "@/components/molecules/MemberSubjectFields";
import { cn } from "@/lib/utils";
import { hasUnsavedChanges } from "@/lib/users/userEditDirtyCheck";
import { adminRoleChangeText } from "@/lib/users/adminRoleChange";
import {
  draftFromSubject,
  isMemberSubjectDraftComplete,
  toSubjectPayload,
} from "@/lib/users/memberSubjectDraft";
import type { MemberSubjectDraft, SubjectPayload } from "@/lib/users/memberSubjectDraft";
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
}: EditUserModalProps) {
  const original = draftFromSubject(user.subject);
  const [current, setCurrent] = useState<MemberSubjectDraft>(original);
  const [status, setStatus] = useState<"idle" | "pending" | "error">("idle");
  const [error, setError] = useState<string | null>(null);
  const [view, setView] = useState<"form" | "confirm">("form");

  // Set on every mount (StrictMode re-runs effects), cleared on unmount.
  const mountedRef = useRef(true);
  useEffect(() => {
    mountedRef.current = true;
    return () => {
      mountedRef.current = false;
    };
  }, []);

  // Re-sync al sujeto ACTUAL cada vez que el modal (re)abre — mirrors
  // NewUserModal's own re-arm-on-open rationale. Keyed on `user.id` (no en el
  // objeto entero) para que un re-render del padre ajeno a esta edición nunca
  // pise un cambio en curso para el MISMO usuario.
  useEffect(() => {
    if (open) {
      setCurrent(draftFromSubject(user.subject));
      setStatus("idle");
      setError(null);
      setView("form");
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [open, user.id]);

  const isAdmin = user.subject.is_admin;
  const catalogUnavailable = areasNotice !== null;
  const dirty = hasUnsavedChanges(original, current);
  const complete = isMemberSubjectDraftComplete(current);
  const isPending = status === "pending";
  // Ofrecer el envío de asignación para un objetivo Administrador o sin
  // catálogo garantizaría un envío imposible: el primero es 422 por
  // `users_subject_shape`, el segundo no tiene de dónde salir un id válido.
  // Quitarle el rol a un administrador es otra acción, con su propio botón.
  const canSubmit = !isAdmin && !catalogUnavailable && dirty && complete;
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
    setStatus("pending");
    setError(null);
    try {
      await onAssignSubject(user.id, toSubjectPayload(current));
      setStatus("idle");
      onOpenChange(false);
    } catch (err) {
      setStatus("error");
      setError(
        err instanceof Error ? err.message : "No se pudo asignar el acceso. Intentá de nuevo."
      );
    }
  }

  async function handleConfirmRoleChange() {
    setStatus("pending");
    setError(null);
    try {
      await onSetAdminRole(user.id, !isAdmin);
      if (!mountedRef.current) return;
      setStatus("idle");
      onOpenChange(false);
    } catch (err) {
      if (!mountedRef.current) return;
      setStatus("error");
      setError(
        err instanceof Error
          ? err.message
          : "No se pudo cambiar el tipo de usuario. Intentá de nuevo."
      );
    }
  }

  function handleCancelRoleChange() {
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

  if (view === "confirm") {
    return (
      <FormModalShell open={open} onOpenChange={onOpenChange} title="Asignar acceso">
        <div className="flex flex-col gap-3">
          <span className="text-base font-medium leading-6 text-foreground">
            {confirmText.title}
          </span>
          <span className="text-sm text-muted-foreground">
            {user.display_name} · {user.email}
          </span>
          <ul className="flex list-disc flex-col gap-1 pl-5 text-sm text-foreground">
            {confirmText.consequences.map((line) => (
              <li key={line}>{line}</li>
            ))}
          </ul>
        </div>

        {errorAlert}

        <div className="flex justify-end gap-[10px] pt-[14px]">
          <button
            type="button"
            onClick={handleCancelRoleChange}
            disabled={isPending}
            className="rounded-xl px-4 py-2 text-sm font-medium leading-5 text-foreground hover:bg-muted focus:outline-none focus:ring-2 focus:ring-ring disabled:cursor-not-allowed disabled:opacity-60"
          >
            Cancelar
          </button>
          <button
            type="button"
            onClick={handleConfirmRoleChange}
            disabled={isPending}
            aria-busy={isPending}
            data-testid="edit-user-modal-role-confirm-btn"
            className={cn(
              "rounded-xl bg-destructive px-4 py-2 text-sm font-medium text-destructive-foreground hover:bg-destructive/90 focus:outline-none focus:ring-2 focus:ring-ring disabled:cursor-not-allowed",
              isPending && "opacity-60"
            )}
          >
            {isPending ? "Guardando..." : confirmText.confirmLabel}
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
              {user.display_name}
            </span>
            <span className="text-sm text-muted-foreground">{user.email}</span>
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
              onClick={() => {
                setStatus("idle");
                setError(null);
                setView("confirm");
              }}
              disabled={isPending}
              data-testid="edit-user-modal-role-btn"
              className="self-start rounded-xl border border-border px-4 py-2 text-sm font-medium text-foreground hover:bg-muted focus:outline-none focus:ring-2 focus:ring-ring disabled:cursor-not-allowed disabled:opacity-60"
            >
              {isAdmin ? "Quitar rol de administrador" : "Convertir en administrador"}
            </button>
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
