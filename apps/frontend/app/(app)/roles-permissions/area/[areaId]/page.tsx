"use client";

import { RoleAreaDetail } from "@/components/organisms/RoleAreaDetail";
import { useAuth } from "@/lib/auth/useAuth";
import { canDo } from "@/lib/auth/useCan";

/**
 * roles-permissions/area/[areaId]/page.tsx — el detalle rol-área (PR6-B-FE,
 * unidad B-FE.2, Figma frame `943:23176`).
 *
 * Shell de ruta puro: toda la composición vive en `RoleAreaDetail.tsx`,
 * mismo patrón que `areas/[areaId]/page.tsx`.
 *
 * PR6-C (ADICIONAL, riesgo declarado por el clúster PR6-B-FE): gate de
 * NAVEGACIÓN client-side. El backend ya responde 403
 * (`require_org(configurar_roles_y_permisos)`, `get_level_config` en
 * `roles_permissions.py`), así que no hay fuga de datos — pero
 * `RoleAreaDetail.tsx` no tenía ningún manejo de ese error, y un sujeto sin el
 * permiso que navegara acá directamente (sin pasar por el menú, que ya gatea
 * la entrada) caía en una pantalla que revienta. Mismo permiso que el backend
 * exige, para que el gate de cliente nunca sea más estricto ni más laxo que la
 * autoridad que refleja.
 */
interface RoleAreaDetailPageProps {
  params: {
    areaId: string;
  };
}

export default function RoleAreaDetailPage({ params }: RoleAreaDetailPageProps) {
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

  return <RoleAreaDetail areaId={params.areaId} />;
}
