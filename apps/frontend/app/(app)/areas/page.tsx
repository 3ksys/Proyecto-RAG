"use client";

import { AreasList } from "@/components/organisms/AreasList";
import { AdminSubjectGate } from "@/components/organisms/AdminSubjectGate";

/**
 * areas/page.tsx — ruta de la lista de Áreas (PR6-A-FE, unidad A-FE.1, Figma
 * frame `2411:33336`).
 *
 * Shell de ruta puro: toda la composición vive en `AreasList.tsx` (mismo
 * patrón que `projects/[projectId]/page.tsx` delegando en
 * `PersonalProjectDetailPanel`), para que el harness dirigido apunte a un
 * módulo con nombre estable.
 *
 * Alcanzable desde el menú del avatar (frame `2419:36067`) — cableado por
 * `PR6-C`, fuera de esta unidad.
 *
 * Solo el sujeto Admin (admin-acceso-completo-y-shell, D10): `AdminSubjectGate`
 * monta `AreasList` —y con él `useAreas`— sólo para el Admin. Ocultar la entrada
 * del menú no alcanzaba: por URL, un Miembro montaba la lista y disparaba
 * `GET /areas`.
 */
export default function AreasPage() {
  return (
    <AdminSubjectGate>
      <AreasList />
    </AdminSubjectGate>
  );
}
