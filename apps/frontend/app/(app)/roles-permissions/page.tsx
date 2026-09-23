"use client";

import { RolesList } from "@/components/organisms/RolesList";
import { AdminSubjectGate } from "@/components/organisms/AdminSubjectGate";

/**
 * roles-permissions/page.tsx — ruta de la lista de Roles y permisos
 * (PR6-B-FE, unidad B-FE.1, Figma frame `943:23078`).
 *
 * Shell de ruta puro: toda la composición vive en `RolesList.tsx`, mismo
 * patrón que `areas/page.tsx`.
 *
 * Alcanzable desde el menú del avatar — cableado por `PR6-C`, fuera de esta
 * unidad.
 *
 * Solo el sujeto Admin (admin-acceso-completo-y-shell, D10): antes esta lista no
 * tenía gate de ruta —`RolesList` se montaba, pedía `GET /areas` y el 403 caía en
 * el banner genérico—. Mismo gate que sus dos subpáginas.
 */
export default function RolesPermissionsPage() {
  return (
    <AdminSubjectGate>
      <RolesList />
    </AdminSubjectGate>
  );
}
