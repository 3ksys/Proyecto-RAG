"use client";

import { RoleAreaDetail } from "@/components/organisms/RoleAreaDetail";
import { AdminSubjectGate } from "@/components/organisms/AdminSubjectGate";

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
 * la entrada) caía en una pantalla que revienta.
 *
 * admin-acceso-completo-y-shell (D10): el gate pasó de
 * `canDo("configurar_roles_y_permisos")` a `AdminSubjectGate` (forma del sujeto).
 * No se pierde ningún caso alcanzable: los permisos de administración sólo se
 * conceden al sujeto Admin y `configurar_roles_y_permisos` es su mínimo no
 * destildable (`domain/value_objects/access.py`), así que las dos condiciones
 * coinciden en todo estado real. Dos mecanismos para la misma regla divergen con
 * el tiempo; uno no. El permiso sigue decidiendo qué puede hacer el Admin adentro
 * (el backend responde 403 con `require_org`).
 */
interface RoleAreaDetailPageProps {
  params: {
    areaId: string;
  };
}

export default function RoleAreaDetailPage({ params }: RoleAreaDetailPageProps) {
  return (
    <AdminSubjectGate>
      <RoleAreaDetail areaId={params.areaId} />
    </AdminSubjectGate>
  );
}
