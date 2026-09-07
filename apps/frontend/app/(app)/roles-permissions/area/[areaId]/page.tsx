"use client";

import { RoleAreaDetail } from "@/components/organisms/RoleAreaDetail";

/**
 * roles-permissions/area/[areaId]/page.tsx — el detalle rol-área (PR6-B-FE,
 * unidad B-FE.2, Figma frame `943:23176`).
 *
 * Shell de ruta puro: toda la composición vive en `RoleAreaDetail.tsx`,
 * mismo patrón que `areas/[areaId]/page.tsx`.
 */
interface RoleAreaDetailPageProps {
  params: {
    areaId: string;
  };
}

export default function RoleAreaDetailPage({ params }: RoleAreaDetailPageProps) {
  return <RoleAreaDetail areaId={params.areaId} />;
}
