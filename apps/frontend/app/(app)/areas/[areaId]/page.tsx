"use client";

import { AreaDetail } from "@/components/organisms/AreaDetail";
import { AdminSubjectGate } from "@/components/organisms/AdminSubjectGate";

/**
 * areas/[areaId]/page.tsx — el detalle de un Área (PR6-A-FE, unidad A-FE.2,
 * Figma frames `2413:35248`/`2422:45947`).
 *
 * Shell de ruta puro: toda la composición vive en `AreaDetail.tsx`, mismo
 * patrón que `projects/[projectId]/page.tsx`.
 *
 * Solo el sujeto Admin (admin-acceso-completo-y-shell, D10): ver `areas/page.tsx`.
 */
interface AreaDetailPageProps {
  params: {
    areaId: string;
  };
}

export default function AreaDetailPage({ params }: AreaDetailPageProps) {
  return (
    <AdminSubjectGate>
      <AreaDetail areaId={params.areaId} />
    </AdminSubjectGate>
  );
}
