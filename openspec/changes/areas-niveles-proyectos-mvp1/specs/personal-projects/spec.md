# Spec: personal-projects

> **Capability nueva.** Spec completo, no delta. Trazabilidad: §2 (definición y reglas), UC-P1 a
> UC-P4, §6.5.3 (pin observado en el Figma), §6.5.6 resolución 4 (el pin entra en el MVP1) y §7.4
> (las reglas del pin no existen).
> **Nota de schema:** hoy `conversations.project_id` es `NOT NULL` con FK compuesta
> (`20260820_0001:126,132`) y el índice de actividad lo lleva adentro
> (`ON conversations (org_id, owner_sub, project_id, updated_at DESC)`, `:179`). Tras el rename esa
> columna es `collection_id`; el agrupador personal es un eje **nuevo y opcional**.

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
- _Verificación pytest:_ `test_project_is_not_readable_by_another_user_same_area_and_level` — **a crear**

#### Scenario: no existe endpoint ni campo de compartición de proyectos

- **GIVEN** el esquema OpenAPI generado
- **WHEN** se buscan operaciones o campos de compartición sobre el recurso de proyectos
- **THEN** no existe ninguna
- _Verificación pytest:_ `test_openapi_has_no_project_sharing_surface` — **a crear**

#### Scenario: un proyecto agrupa conversaciones de áreas distintas y de General

- **GIVEN** un proyecto de la usuaria A
- **AND** una conversación de `Tecnología`, una de `Marketing` y una en General, todas de A
- **WHEN** A las asocia al proyecto
- **THEN** las tres quedan agrupadas
- _Verificación pytest:_ `test_project_groups_conversations_across_areas_and_general` — **a crear**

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
- _Verificación pytest:_ `test_removing_conversation_from_project_keeps_it_in_history` — **a crear**

#### Scenario: eliminar el proyecto no borra ninguna conversación

- **GIVEN** un proyecto con 3 conversaciones
- **WHEN** la dueña elimina el proyecto
- **THEN** el proyecto no existe
- **AND** las 3 conversaciones siguen existiendo, sin proyecto asociado
- _Verificación pytest:_ `test_deleting_project_preserves_its_conversations` — **a crear**

#### Scenario: la eliminación pide confirmación explicando el alcance

- **GIVEN** la card de un proyecto
- **WHEN** se dispara la acción de eliminar
- **THEN** aparece un modal que aclara que solo se elimina el agrupamiento
- **AND** sin confirmar, no se emite ninguna petición de borrado
- _Verificación vitest:_ `delete project asks for confirmation before issuing the request` — **a crear**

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
- _Verificación vitest:_ `new project form has no sharing configuration` — **a crear**

#### Scenario: sin el permiso, la acción no está disponible ni por API

- **GIVEN** un usuario con `crear_proyectos` en `false`
- **WHEN** se renderiza la pantalla de Proyectos y luego se llama al endpoint por API directa
- **THEN** el control "Nuevo proyecto" no está en el árbol renderizado
- **AND** el endpoint responde 403 sin crear nada
- _Verificación pytest:_ `test_create_project_forbidden_when_permission_is_off` — **a crear** (compartido con `level-access-grants`)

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
- _Verificación vitest:_ `sidebar lists only pinned projects` — **a crear**

#### Scenario: el estado de fijado es personal y sobrevive a la recarga

- **GIVEN** una usuaria que fijó un proyecto
- **WHEN** vuelve a cargar la aplicación
- **THEN** el proyecto sigue fijado
- **AND** ningún otro usuario ve ese estado (los proyectos no son visibles para terceros)
- _Verificación pytest:_ `test_pin_state_is_persisted_and_personal` — **a crear**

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
- _Verificación pytest:_ `test_project_list_exposes_the_ordering_field` — **a crear**
