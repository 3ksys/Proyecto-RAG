"use client";

import { PersonalProjectsPanel } from "@/components/organisms/PersonalProjectsPanel";

/**
 * Proyectos — la pantalla del agrupador ESTRICTAMENTE PERSONAL (PR4).
 *
 * Un Proyecto agrupa conversaciones del propio usuario. NO representa un
 * cliente ni una entidad de negocio, no se comparte con nadie, y eliminarlo no
 * borra contenido (`openspec/.../specs/personal-projects/spec.md`).
 *
 * NO ES UN TERCER MÓDULO. `MODULE_REGISTRY` sigue teniendo dos entradas: el
 * requerimiento (§6.3.5) describe los proyectos como una SECCIÓN del sidebar,
 * bajo el rótulo "PROYECTOS", y esa sección la renderiza `AppSidebarClient`
 * con la MISMA lista que esta pantalla — no con un segundo fetch, que podría
 * divergir.
 *
 * La URL es `/projects` en el front y la API es `/personal-projects`. No es un
 * descuido: en la API, `/collections/{id}` (renombrada desde `/projects/{id}`
 * por adr-040-rename-restante) significa COLECCIÓN (`_resolve_collection_id`,
 * renombrada desde `_resolve_project_id`, lo lee y lo pasa a
 * `rbac.authorize(collection_id=...)`), mientras que el espacio de rutas del
 * front es disjunto del de la API y "Proyectos" es el nombre del producto. Hoy
 * no existe ninguna pantalla de colecciones en el front (el selector inline de
 * `/chat` no es una pantalla propia); si algún día existe una, la que se
 * renombra es aquélla, nunca esta.
 *
 * `min-h-full` y NUNCA `min-h-screen`: no hay contenedor de scroll propio acá,
 * así que la página crece y el `<main>` del shell sigue siendo el único
 * scroller. Lo guarda `tests/unit/no-viewport-height-in-app-shell-pages.test.ts`.
 *
 * E.1 (Figma `2392:16824`): el título va SOLO, sin subtítulo. La copy
 * "Agrupá tus conversaciones..." que este encabezado tenía no está en el
 * frame — retirada.
 */
export default function ProjectsPage() {
  return (
    <main className="flex min-h-full flex-col gap-6 py-8">
      <h1 className="text-2xl font-medium text-foreground">Proyectos</h1>

      <PersonalProjectsPanel />
    </main>
  );
}
