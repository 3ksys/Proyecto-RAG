# Spec: personal-projects

> **Capability nueva.** Spec completo, no delta. Trazabilidad: §2 (definición y reglas), UC-P1 a
> UC-P4, §6.5.3 (pin observado en el Figma), §6.5.6 resolución 4 (el pin entra en el MVP1) y §7.4
> (las reglas del pin no existen).
> **Nota de schema:** hoy `conversations.project_id` es `NOT NULL` con FK compuesta
> (`20260820_0001:126,132`) y el índice de actividad lo lleva adentro
> (`ON conversations (org_id, owner_sub, project_id, updated_at DESC)`, `:179`). Tras el rename esa
> columna es `collection_id`; el agrupador personal es un eje **nuevo y opcional**.
>
> **Producido al archivar `areas-niveles-proyectos-mvp1`** (carril Grande, archivado el 2026-09-07).
> Copia literal del delta de origen `openspec/changes/archive/2026-09-07-areas-niveles-proyectos-mvp1/specs/personal-projects/spec.md`:
> no se reescribio, reordeno ni tradujo nada. Evidencia completa, alcance del review y trabajo
> abierto en `sdd/areas-niveles-proyectos-mvp1/archive-report` (Engram).

## Purpose

El Proyecto del MVP1 es un agrupador **estrictamente personal** de conversaciones, análogo a
"Proyectos" en Claude. No representa un cliente ni una entidad de negocio, no se comparte, y su
eliminación no borra contenido.

## Requirements

### Requirement: el-proyecto-es-estrictamente-personal-y-no-compartible

Un proyecto MUST ser visible, editable y gestionable **solo** por el usuario que lo creó. MUST NOT
existir ningún camino —API, UI ni criterio de área o nivel— para compartirlo. El agrupamiento MUST
ser **opcional**: una conversación MUST poder existir sin pertenecer a ningún proyecto. Un
proyecto MUST poder agrupar conversaciones de **distintas áreas**, incluidas conversaciones en
modo General.

#### Scenario: otro usuario no ve el proyecto ni por API directa

- **GIVEN** un proyecto de la usuaria A
- **AND** un usuario B de la misma área y el mismo Nivel
- **WHEN** B pide ese proyecto por su identificador vía API directa
- **THEN** la respuesta es 403 o 404, nunca el contenido del proyecto
- _Verificación pytest:_ `test_project_is_not_readable_by_another_user_same_area_and_level` — **contradicción con el brief**: no era "a crear". Test EXISTENTE (`tests/integration/test_personal_projects_endpoints.py`), verificado por su docstring propio ("Spec §Scenario: ...") y ejecución

#### Scenario: no existe endpoint ni campo de compartición de proyectos

- **GIVEN** el esquema OpenAPI generado
- **WHEN** se buscan operaciones o campos de compartición sobre el recurso de proyectos
- **THEN** no existe ninguna
- _Verificación pytest:_ `test_openapi_has_no_project_sharing_surface` — **contradicción con el brief**: test EXISTENTE (`tests/unit/test_personal_projects_endpoint.py`), verificado por su docstring propio y ejecución

#### Scenario: un proyecto agrupa conversaciones de áreas distintas y de General

- **GIVEN** un proyecto de la usuaria A
- **AND** una conversación de `Tecnología`, una de `Marketing` y una en General, todas de A
- **WHEN** A las asocia al proyecto
- **THEN** las tres quedan agrupadas
- _Verificación pytest:_ `test_project_groups_conversations_across_areas_and_general` — **contradicción con el brief**: test EXISTENTE (`tests/integration/test_personal_projects_endpoints.py`), verificado por su docstring propio y ejecución

---

### Requirement: quitar-o-eliminar-no-destruye-conversaciones

Quitar una conversación de un proyecto (UC-P3) MUST deshacer solo el agrupamiento: la conversación
MUST persistir intacta en el historial general del usuario. Eliminar un proyecto (UC-P4) MUST
eliminar solo el agrupamiento: **todas** sus conversaciones MUST volver al historial general,
intactas. Las dos acciones MUST pedir confirmación explícita en la UI.

#### Scenario: quitar una conversación la deja en el historial general

- **GIVEN** un proyecto con 3 conversaciones
- **WHEN** la dueña quita una
- **THEN** el proyecto queda con 2
- **AND** la quitada sigue existiendo y aparece en el historial general
- _Verificación pytest:_ `test_removing_conversation_from_project_keeps_it_in_history` — **contradicción con el brief**: test EXISTENTE (`tests/integration/test_personal_projects_endpoints.py`), verificado por su docstring propio y ejecución

#### Scenario: eliminar el proyecto no borra ninguna conversación

- **GIVEN** un proyecto con 3 conversaciones
- **WHEN** la dueña elimina el proyecto
- **THEN** el proyecto no existe
- **AND** las 3 conversaciones siguen existiendo, sin proyecto asociado
- _Verificación pytest:_ `test_deleting_project_preserves_its_conversations` — **contradicción con el brief**: test EXISTENTE (`tests/integration/test_personal_projects_migration.py`), verificado por su docstring propio y ejecución

#### Scenario: la eliminación pide confirmación explicando el alcance

- **GIVEN** la card de un proyecto
- **WHEN** se dispara la acción de eliminar
- **THEN** aparece un modal que aclara que solo se elimina el agrupamiento
- **AND** sin confirmar, no se emite ninguna petición de borrado
- _Verificación vitest:_ `delete project asks for confirmation before issuing the request` — **contradicción con el brief**: test EXISTENTE (`tests/unit/app/projects-page.test.tsx`), ya citado por su propio comentario de puente

---

### Requirement: el-par-que-uc-p3-necesita-viaja-en-la-respuesta

UC-P3 exige ofrecer "quitar del proyecto" sobre una conversación, y esa acción necesita **dos**
identificadores: el de la conversación y el del proyecto que la agrupa. Los dos MUST ser derivables
de datos que la API ya devolvió, sin fabricarlos ni adivinarlos. Concretamente:

1. **Desde el historial general.** Cada elemento del listado de conversaciones MUST transportar el
   proyecto que lo agrupa, o la ausencia de agrupamiento
   (`conversation-endpoints §listado-de-conversaciones-propias-por-persona-ordenado-por-actividad`).
   La UI MUST ofrecer "quitar" **sólo** sobre una conversación agrupada, y MUST NOT ofrecerla sobre
   una que no lo está.
2. **Desde el detalle de un proyecto.** El conjunto de conversaciones de un proyecto MUST ser
   obtenible en **una** petición acotada por ese proyecto, y MUST NOT depender de pedir el historial
   completo y filtrarlo en el cliente. El listado tiene un máximo duro de página y no tiene
   paginación por cursor, así que un filtrado en cliente omitiría conversaciones **en silencio** —y
   una pantalla que omite sin decirlo es peor que una ausente.

La UI MUST NOT derivar el proyecto de una conversación del "proyecto activo" del cliente. Es el
mismo defecto de fila mentirosa que la etiqueta de área también rechaza
(`chat-query §sidebar-area-label-se-lee-de-la-fila-y-general-no-se-resuelve`): un valor de contexto
del cliente presentado como si fuera un dato de la fila.

**El nombre del proyecto SÍ se resuelve en el cliente, y no es una excepción a lo anterior.** Lo que
se prohíbe es tomar el *proyecto activo* como si fuera el de la fila; resolver el **nombre** del
`project_id` que la fila trae contra el catálogo de proyectos personales es otra cosa. Ese catálogo
es completo **por construcción** —los proyectos personales son del propio solicitante— así que no
puede quedar corto ni exige un permiso que un Miembro no tenga. Es la asimetría con `area_name`, que
viaja resuelto desde el servidor porque su catálogo (`GET /areas`) es de Admin.

**Un MUST sin este requirement es un MUST inconstruible.** Antes de este cambio la proyección del
listado tenía exactamente cuatro campos y el único filtro era por colección —otro eje—, de modo que
`quitar-o-eliminar-no-destruye-conversaciones` exigía una acción que ninguna pantalla podía ofrecer.

#### Scenario: una conversación agrupada ofrece quitar y una no agrupada no

- **GIVEN** un historial con una conversación agrupada en un proyecto propio y otra sin agrupar
- **WHEN** se abren las acciones de cada fila
- **THEN** la agrupada ofrece "quitar del proyecto" y la no agrupada no la ofrece
- **AND** la acción de la agrupada se emite con el par (proyecto, conversación) leído de la fila, sin
  usar el proyecto activo del cliente
- _Verificación vitest:_ `remove from project is offered only for a grouped conversation` — **contradicción con el brief**: test EXISTENTE (`tests/unit/components/ConversationRowMenu.test.tsx`)

#### Scenario: el detalle del proyecto pide sus conversaciones acotadas, no el historial entero

Control del punto 2: sin él, una implementación que pida todo y filtre en cliente se ve idéntica en
pantalla mientras el usuario tenga pocas conversaciones, y empieza a omitir recién en producción.

- **GIVEN** la pantalla de detalle de un proyecto propio
- **WHEN** se monta y sus datos resuelven
- **THEN** la petición del listado va acotada a ese proyecto
- **AND** ninguna petición del listado se emite sin ese acotamiento
- _Verificación vitest:_ `project detail requests the project-scoped list, not the whole history` —
  **contradicción con el brief**: test EXISTENTE (`tests/unit/app/project-detail-page.test.tsx`)

#### Scenario: quitar desde el historial deja la fila sin proyecto en la misma pantalla

- **GIVEN** una conversación agrupada visible en el historial
- **WHEN** la dueña confirma "quitar del proyecto"
- **THEN** tras refrescarse el historial, esa fila sigue presente y ya no está agrupada
- **AND** deja de ofrecer la acción de quitar
- _Verificación vitest:_ `removing from a project leaves the row ungrouped in the history` — **contradicción con el brief**: test EXISTENTE (`tests/unit/components/sidebar-person-scoped-history.test.tsx`)

---

### Requirement: crear-proyecto-nace-personal-y-esta-gateado-por-permiso

Crear un proyecto MUST requerir únicamente un nombre y MUST NOT tener paso de configuración de
compartido (UC-P1). La acción MUST estar gateada por el permiso `crear_proyectos` del Nivel del
usuario, en UI **y** en API (ver `level-access-grants`).

#### Scenario: crear un proyecto no ofrece opciones de compartido

- **GIVEN** un usuario con `crear_proyectos` habilitado
- **WHEN** abre el formulario de nuevo proyecto
- **THEN** el único campo requerido es el nombre
- **AND** no hay ningún control de compartición
- _Verificación vitest:_ `new project form has no sharing configuration` — **contradicción con el brief**: test EXISTENTE (`tests/unit/app/projects-page.test.tsx`), ya citado por su propio comentario de puente

#### Scenario: sin el permiso, la acción no está disponible ni por API

- **GIVEN** un usuario con `crear_proyectos` en `false`
- **WHEN** se renderiza la pantalla de Proyectos y luego se llama al endpoint por API directa
- **THEN** el control "Nuevo proyecto" no está en el árbol renderizado
- **AND** el endpoint responde 403 sin crear nada
- _Verificación pytest:_ `test_create_project_forbidden_when_permission_is_off` — **contradicción con el brief**: test EXISTENTE (`tests/integration/test_personal_projects_endpoints.py`), verificado por su docstring propio y ejecución (compartido con `level-access-grants`)

---

### Requirement: fijar-proyecto-es-personal-y-observable

Fijar un proyecto MUST ser una capacidad libre del dueño: MUST NOT ser un permiso de plataforma y
MUST NOT tocar el eje de acceso de contenido. Un proyecto fijado MUST aparecer en el sidebar; uno
no fijado MUST NOT. El estado de fijado MUST ser personal y persistido.

> **Reglas sin definir (§7.4):** máximo de proyectos fijados y criterio de orden entre fijados. La
> propuesta los declara fuera de alcance. Este spec fija **solo el comportamiento observado en el
> Figma**; cualquier límite u orden MUST definirse en un requirement propio antes de
> implementarse, y hasta entonces MUST NOT inventarse en apply.

#### Scenario: fijar un proyecto lo muestra en el sidebar

- **GIVEN** un usuario con 3 proyectos, ninguno fijado
- **WHEN** fija dos de ellos
- **THEN** el sidebar lista exactamente esos dos
- **AND** el tercero no aparece en el sidebar
- _Verificación vitest:_ `sidebar lists only pinned projects` — **contradicción con el brief**: test EXISTENTE (`tests/unit/components/sidebar-pinned-projects.test.tsx`), ya citado por su propio comentario de puente

#### Scenario: el estado de fijado es personal y sobrevive a la recarga

- **GIVEN** una usuaria que fijó un proyecto
- **WHEN** vuelve a cargar la aplicación
- **THEN** el proyecto sigue fijado
- **AND** ningún otro usuario ve ese estado (los proyectos no son visibles para terceros)
- _Verificación pytest:_ `test_pin_state_is_persisted_and_personal` — **contradicción con el brief**: test EXISTENTE (`tests/integration/test_personal_projects_endpoints.py`)

---

### Requirement: el-orden-de-la-lista-viaja-en-la-respuesta

La lista de proyectos se ordena por "última actualización" (§6.5.3). El campo que sostiene ese
orden MUST viajar en la respuesta de la API. Un orden que el cliente no puede reproducir con los
datos recibidos MUST NOT considerarse implementado.

#### Scenario: el campo de orden está en el payload

- **GIVEN** una petición al listado de proyectos
- **WHEN** se inspecciona cada elemento de la respuesta
- **THEN** todos llevan el campo de última actualización
- **AND** el orden devuelto es reproducible ordenando por ese campo
- _Verificación pytest:_ `test_project_list_exposes_the_ordering_field` — **contradicción con el brief**: test EXISTENTE (`tests/integration/test_personal_projects_endpoints.py`)
