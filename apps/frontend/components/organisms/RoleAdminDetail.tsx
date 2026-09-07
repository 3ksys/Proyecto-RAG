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

import Link from "next/link";
import { ArrowLeft } from "lucide-react";
import { useAdminPermissions, usePutAdminPermissions } from "@/lib/api/useAdminPermissions";
import { Switch } from "@/components/ui/switch";
import { Spinner } from "@/components/atoms/Spinner";
import type { AdminPermissionsRequest } from "@/types/api";

const DESTILDABLE_PERMISSIONS: Array<{ key: keyof AdminPermissionsRequest; label: string }> = [
  { key: "crear_editar_eliminar_areas", label: "Crear, editar y eliminar áreas" },
  { key: "vincular_carpetas_drive", label: "Vincular carpetas de Drive" },
  { key: "crear_editar_subareas", label: "Crear y editar sub-áreas" },
  { key: "crear_editar_desactivar_usuarios", label: "Crear, editar y desactivar usuarios" },
  { key: "asignar_area_subarea_nivel", label: "Asignar área, sub-área y nivel" },
];

const MINIMUM_PERMISSION_LABEL = "Configurar roles y permisos";

export function RoleAdminDetail() {
  const { data: permissions, isLoading } = useAdminPermissions();
  const mutation = usePutAdminPermissions();

  function handleToggle(key: keyof AdminPermissionsRequest, checked: boolean) {
    if (!permissions) return;
    const body: AdminPermissionsRequest = {
      crear_editar_eliminar_areas: permissions.crear_editar_eliminar_areas,
      vincular_carpetas_drive: permissions.vincular_carpetas_drive,
      crear_editar_subareas: permissions.crear_editar_subareas,
      crear_editar_desactivar_usuarios: permissions.crear_editar_desactivar_usuarios,
      asignar_area_subarea_nivel: permissions.asignar_area_subarea_nivel,
      [key]: checked,
    };
    mutation.mutate(body);
  }

  return (
    <main className="flex min-h-full flex-col gap-6 p-8">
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

      {!isLoading && permissions && (
        <div className="flex flex-col gap-3 rounded-lg border border-border bg-card p-4">
          <h3 className="text-sm font-medium text-foreground">Administración general</h3>
          <ul className="flex flex-col gap-3">
            {DESTILDABLE_PERMISSIONS.map(({ key, label }) => (
              <li key={key} className="flex items-center justify-between gap-4">
                <span className="text-sm text-card-foreground">{label}</span>
                <Switch
                  aria-label={label}
                  checked={permissions[key]}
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
