"use client";

import { RoleAdminDetail } from "@/components/organisms/RoleAdminDetail";
import { AdminSubjectGate } from "@/components/organisms/AdminSubjectGate";

/**
 * roles-permissions/admin/page.tsx — el detalle rol-admin (PR6-B-FE, unidad
 * B-FE.4, Figma frame `2436:47719`, UC-R2b).
 *
 * Shell de ruta puro: toda la composición vive en `RoleAdminDetail.tsx`,
 * mismo patrón que `roles-permissions/page.tsx`.
 *
 * Gate de navegación client-side: mismo que `roles-permissions/area/[areaId]/page.tsx`
 * — ver ese archivo para el razonamiento completo.
 */
export default function RoleAdminDetailPage() {
  return (
    <AdminSubjectGate>
      <RoleAdminDetail />
    </AdminSubjectGate>
  );
}
