"use client";

import { PersonalProjectDetailPanel } from "@/components/organisms/PersonalProjectDetailPanel";

/**
 * projects/[projectId]/page.tsx — el detalle de un proyecto PERSONAL (PR6,
 * frame de Figma `2395:20846`).
 *
 * Muestra el proyecto y las conversaciones que agrupa. El listado se pide
 * ACOTADO al proyecto (`GET /conversations?project_id=`), nunca el historial
 * entero filtrado en el cliente: el tope de página es duro (100) y no hay
 * paginación por cursor, así que filtrar acá empezaría a omitir conversaciones
 * en silencio recién en producción. El detalle está en el header de
 * `PersonalProjectDetailPanel`, que es donde vive esa decisión.
 *
 * `/projects/{id}` EN EL FRONT NO ES `/projects/{id}` EN LA API. Acá el
 * segmento es un proyecto PERSONAL; en la API ese mismo texto ya no
 * significa nada (adr-040-rename-restante lo renombró a
 * `/collections/{collection_id}`, que `_resolve_collection_id` —renombrada
 * desde `_resolve_project_id`— lee y pasa a
 * `rbac.authorize(collection_id=...)`). Los dos espacios de rutas son disjuntos
 * y "Proyectos" es el nombre del producto — la misma decisión que ya tomó
 * `app/(app)/projects/page.tsx`, extendida al detalle. Por eso el panel llama a
 * `/personal-projects/{id}` y a `/conversations?project_id=`, y NUNCA a
 * `/collections/{id}/conversations`, que devolvería el listado de una colección.
 *
 * `min-h-full` y NUNCA `min-h-screen`: el `<main>` del shell es el único
 * scroller. Lo guarda `tests/unit/no-viewport-height-in-app-shell-pages.test.ts`.
 */
interface ProjectDetailPageProps {
  params: {
    projectId: string;
  };
}

export default function ProjectDetailPage({ params }: ProjectDetailPageProps) {
  return (
    <main className="flex min-h-full flex-col gap-6 py-8">
      <PersonalProjectDetailPanel projectId={params.projectId} />
    </main>
  );
}
