"use client";

import { RolesList } from "@/components/organisms/RolesList";

/**
 * roles-permissions/page.tsx — ruta de la lista de Roles y permisos
 * (PR6-B-FE, unidad B-FE.1, Figma frame `943:23078`).
 *
 * Shell de ruta puro: toda la composición vive en `RolesList.tsx`, mismo
 * patrón que `areas/page.tsx`.
 *
 * Alcanzable desde el menú del avatar — cableado por `PR6-C`, fuera de esta
 * unidad.
 */
export default function RolesPermissionsPage() {
  return <RolesList />;
}
