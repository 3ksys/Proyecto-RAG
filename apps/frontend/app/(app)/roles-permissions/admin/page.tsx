"use client";

import { RoleAdminDetail } from "@/components/organisms/RoleAdminDetail";
import { useAuth } from "@/lib/auth/useAuth";
import { canDo } from "@/lib/auth/useCan";

/**
 * roles-permissions/admin/page.tsx — el detalle rol-admin (PR6-B-FE, unidad
 * B-FE.4, Figma frame `2436:47719`, UC-R2b).
 *
 * Shell de ruta puro: toda la composición vive en `RoleAdminDetail.tsx`,
 * mismo patrón que `roles-permissions/page.tsx`.
 *
 * PR6-C (ADICIONAL, riesgo declarado por el clúster PR6-B-FE): mismo gate de
 * navegación client-side que `roles-permissions/area/[areaId]/page.tsx` — ver
 * ese archivo para el razonamiento completo. Mismo permiso
 * (`configurar_roles_y_permisos`), porque el backend gatea las escrituras de
 * este mismo permiso.
 */
export default function RoleAdminDetailPage() {
  const { claims } = useAuth();

  if (!canDo("configurar_roles_y_permisos", claims)) {
    return (
      <main className="flex min-h-full flex-col gap-4 py-8">
        <p
          role="alert"
          className="rounded-md bg-destructive/10 border border-destructive/30 p-3 text-sm text-destructive"
        >
          No tenés permisos para ver esta sección. Pedile a un administrador que
          te otorgue acceso.
        </p>
      </main>
    );
  }

  return <RoleAdminDetail />;
}
