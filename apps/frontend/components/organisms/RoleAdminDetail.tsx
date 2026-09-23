/**
 * RoleAdminDetail.tsx — Organism: el detalle rol-admin (PR6-B-FE, unidad
 * B-FE.4, Figma frame `2436:47719`, UC-R2b).
 *
 * Los 6 permisos de administración: los 5 destildables
 * (`AdminPermissionsRequest`) + el mínimo no destildable
 * (`configurar_roles_y_permisos`, design D5). El mínimo se renderiza SIEMPRE
 * tildado y `disabled` — nunca interactivo, y NUNCA incluido en el body del
 * `PUT`: el backend no tiene ni campo para él (`extra="forbid"`), así que
 * mandarlo sería 422 estructural. Esta UI directamente no llega a intentarlo
 * (§6.4, sujetos disjuntos: esta pantalla NUNCA ofrece los 5 permisos de
 * plataforma de un Nivel como editables — eso es `RoleAreaDetail.tsx`).
 *
 * Cada toggle persiste INMEDIATAMENTE (auto-save): el `PUT` espera el body
 * COMPLETO de 5 claves, así que cada click compone el estado actual con el
 * único campo que cambió y lo manda entero — nunca un delta parcial.
 */

"use client";

import { useRef } from "react";
import Link from "next/link";
import { ArrowLeft } from "lucide-react";
import { useAdminPermissions, usePutAdminPermissions } from "@/lib/api/useAdminPermissions";
import { Switch } from "@/components/ui/switch";
import { Spinner } from "@/components/atoms/Spinner";
import type { AdminPermissionsRequest, AdminPermissionsResponse } from "@/types/api";

const DESTILDABLE_PERMISSIONS: Array<{ key: keyof AdminPermissionsRequest; label: string }> = [
  { key: "crear_editar_eliminar_areas", label: "Crear, editar y eliminar áreas" },
  { key: "vincular_carpetas_drive", label: "Vincular carpetas de Drive" },
  { key: "crear_editar_subareas", label: "Crear y editar sub-áreas" },
  { key: "crear_editar_desactivar_usuarios", label: "Crear, editar y desactivar usuarios" },
  { key: "asignar_area_subarea_nivel", label: "Asignar área, sub-área y nivel" },
];

const MINIMUM_PERMISSION_LABEL = "Configurar roles y permisos";

/** Picks exactly the 5 destildable keys off the (wider) GET response. */
function toRequestBody(permissions: AdminPermissionsResponse): AdminPermissionsRequest {
  return {
    crear_editar_eliminar_areas: permissions.crear_editar_eliminar_areas,
    vincular_carpetas_drive: permissions.vincular_carpetas_drive,
    crear_editar_subareas: permissions.crear_editar_subareas,
    crear_editar_desactivar_usuarios: permissions.crear_editar_desactivar_usuarios,
    asignar_area_subarea_nivel: permissions.asignar_area_subarea_nivel,
  };
}

export function RoleAdminDetail() {
  const { data: permissions, isLoading, isError } = useAdminPermissions();
  const mutation = usePutAdminPermissions();

  // RESI-003 (review correction) — a toggle in flight must never compose
  // its successor's body from `permissions` (the query cache): that cache
  // only reflects the LAST *settled* PUT, so a second click before the
  // first invalidate+refetch completes read a stale value and silently
  // reverted the first click when its own PUT landed. `pendingBodyRef`
  // holds the latest LOCALLY known desired body while at least one PUT is
  // in flight (`inFlightCountRef`); it is cleared only once every in-flight
  // PUT has settled, at which point the query cache is trusted again.
  const pendingBodyRef = useRef<AdminPermissionsRequest | null>(null);
  const inFlightCountRef = useRef(0);

  function handleToggle(key: keyof AdminPermissionsRequest, checked: boolean) {
    const base = pendingBodyRef.current ?? (permissions ? toRequestBody(permissions) : null);
    if (!base) return;
    const body: AdminPermissionsRequest = { ...base, [key]: checked };
    pendingBodyRef.current = body;
    inFlightCountRef.current += 1;
    // RESI-003-FIX (scoped correction unit) — `mutate(body, { onSettled })`'s
    // per-call `onSettled` is delivered through the SAME MutationObserver
    // instance's single `_mutateOptions` slot (@tanstack/query-core
    // `mutationObserver.js`). A second `mutate()` call BEFORE the first
    // settles overwrites that slot and detaches the observer from the FIRST
    // Mutation before it settles, so the first click's `onSettled` NEVER
    // fires: two concurrent clicks decrement the counter only once, so it
    // gets stuck above zero and `pendingBodyRef` never clears again.
    // `mutateAsync()` sidesteps this: it returns THIS call's own
    // `Mutation.execute()` promise, which awaits its OWN `this.options`
    // callbacks and resolves/rejects independently of which mutation the
    // observer is currently attached to (`mutation.js` `execute()`) — so
    // `.finally()` chained here fires exactly once per call, regardless of
    // concurrency.
    mutation
      .mutateAsync(body)
      .finally(() => {
        inFlightCountRef.current -= 1;
        if (inFlightCountRef.current <= 0) {
          inFlightCountRef.current = 0;
          pendingBodyRef.current = null;
        }
      })
      .catch(() => {
        // Swallow — `mutateAsync` (unlike `mutate`) rejects on failure, and
        // the failure is already surfaced reactively via `mutation.isError`
        // (RESI-002's banner). Nothing here needs the rejected value.
      });
  }

  // Reflects the pending (uncommitted) desired state while a toggle is in
  // flight, falling back to the server's own state once it settles — same
  // source `handleToggle` composes from, so the switches never show a
  // value that contradicts the body just sent.
  const displayPermissions = pendingBodyRef.current ?? permissions ?? null;

  return (
    <main className="flex min-h-full flex-col gap-6 py-8">
      <Link
        href="/roles-permissions"
        className="flex w-fit items-center gap-1 text-sm text-foreground hover:underline"
      >
        <ArrowLeft className="size-4" aria-hidden="true" />
        Volver a roles y permisos
      </Link>

      <div>
        <h1 className="text-2xl font-medium text-foreground">Configuración Admin</h1>
        <p className="text-base text-foreground">
          Permisos de administración general — el mínimo se mantiene siempre activo
        </p>
      </div>

      {isLoading && (
        <div className="flex items-center gap-2 rounded-lg bg-card p-4 shadow-sm border border-border">
          <Spinner label="Cargando permisos de administración..." />
          <span className="text-xs text-muted-foreground">Cargando…</span>
        </div>
      )}

      {/* RESI-002 (review correction) — the initial load's `isError` was never
          read: same isLoading/isError banner idiom as
          `AreasList.tsx`/`RolesList.tsx`. */}
      {!isLoading && isError && (
        <p role="alert" className="rounded-md bg-destructive/10 border border-destructive/30 p-3 text-sm text-destructive">
          No pudimos cargar los permisos de administración. Intentá de nuevo más tarde.
        </p>
      )}

      {/* RESI-002 — the mutation's `isError` was never read either: a
          failed toggle produced no signal at all, indistinguishable from a
          click that never registered. */}
      {mutation.isError && (
        <p role="alert" className="rounded-md bg-destructive/10 border border-destructive/30 p-3 text-sm text-destructive">
          No pudimos guardar el cambio. Intentá de nuevo.
        </p>
      )}

      {!isLoading && !isError && displayPermissions && (
        <div className="flex flex-col gap-3 rounded-lg border border-border bg-card p-4">
          <h3 className="text-sm font-medium text-foreground">Administración general</h3>
          <ul className="flex flex-col gap-3">
            {DESTILDABLE_PERMISSIONS.map(({ key, label }) => (
              <li key={key} className="flex items-center justify-between gap-4">
                <span className="text-sm text-card-foreground">{label}</span>
                <Switch
                  aria-label={label}
                  checked={displayPermissions[key]}
                  onCheckedChange={(checked) => handleToggle(key, checked)}
                />
              </li>
            ))}
            <li className="flex items-center justify-between gap-4">
              <span className="text-sm text-card-foreground">{MINIMUM_PERMISSION_LABEL}</span>
              <Switch
                aria-label={MINIMUM_PERMISSION_LABEL}
                checked
                disabled
                onCheckedChange={() => {}}
              />
            </li>
          </ul>
        </div>
      )}
    </main>
  );
}
