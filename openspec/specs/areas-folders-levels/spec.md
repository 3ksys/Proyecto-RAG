# Spec: areas-folders-levels

> **Capability nueva.** No existe spec previo, así que este archivo es un spec completo, no un
> delta. Trazabilidad: `docs/requirements/casos-de-uso-areas-proyectos-roles-tekiio-v1.0.0.md`
> §1 (modelo y reglas), UC-A1/A2/A3, §3 (niveles fijos, alias), §6.3.4 y §6.5.6.
> **Qué de Google Drive NO vive acá:** el adapter, la validación del link de UC-A2, la detección
> de cambios y la ruta relativa §7.1. **Ya no son exclusiones de alcance del producto** — las
> implementan las capabilities `drive-connector` y `drive-sync`, y el requirement
> `put-carpetas-vincula-o-cambia-el-link-de-drive` de `api-endpoints`. Las tres llegan con el
> cambio `drive-shared-drive-sync`, que además agrega acá el requirement
> `una-carpeta-vinculada-tiene-identidad-de-drive-resuelta`. Dejar el texto anterior convertía en
> falsa una declaración de alcance que el resto del repo cita.
> Las 3 carpetas se crean **sin vincular**, que §1 declara estado válido: eso **sigue siendo
> verdadero** y `carpeta-sin-vincular-no-es-estado-de-error` sigue vigente sin cambios.
>
> **Producido al archivar `areas-niveles-proyectos-mvp1`** (carril Grande, archivado el 2026-09-07).
> Copia literal del delta de origen `openspec/changes/archive/2026-09-07-areas-niveles-proyectos-mvp1/specs/areas-folders-levels/spec.md`:
> no se reescribio, reordeno ni tradujo nada. Evidencia completa, alcance del review y trabajo
> abierto en `sdd/areas-niveles-proyectos-mvp1/archive-report` (Engram).

## Purpose

Modela el eje organizacional del MVP1: Áreas, sus sub-áreas informativas, sus 3 carpetas fijas de
sensibilidad (P/R/C) y sus 3 Niveles fijos. Es la estructura sobre la que `level-access-grants`
resuelve el acceso y sobre la que `general-query-scope` computa el scope de consulta.

## Requirements

### Requirement: area-con-tres-carpetas-y-tres-niveles-creados-automaticamente

Dar de alta un Área MUST requerir únicamente su nombre. La creación MUST generar automáticamente,
en la misma transacción, **exactamente 3 carpetas** con sensibilidad `Público interno`,
`Restringido` y `Confidencial`, y **exactamente 3 Niveles** numerados 1, 2 y 3. Las carpetas MUST
nacer **sin vincular** a Drive y los Niveles MUST nacer **sin grants de acceso de contenido**. El
nombre del Área MUST ser único dentro de la organización.

En la misma transacción, la creación MUST sembrar los grants de contenido del **sujeto Admin** sobre
el área nueva en las 3 sensibilidades, como lo norma
`el-alta-de-un-area-siembra-los-grants-del-admin-en-las-tres-sensibilidades` (`level-access-grants`).
Esas filas son de sujeto Admin y **MUST NOT** contarse como grants de ningún Nivel.
(Previously: el alta no sembraba ningún grant del Admin, contradiciendo
`level-access-grants §el-admin-es-un-sujeto-de-la-misma-tabla-de-grants`, que manda el acceso por
default del Admin a todas las áreas; y los Niveles se describían como *"sin permisos
configurados"*.)

> **Deriva preexistente, declarada y no resuelta acá:** el texto base decía que los Niveles nacen
> *"sin permisos configurados"*, pero `POST /areas` ya siembra los 5 permisos de plataforma de cada
> Nivel en `true` (`api/routers/areas.py:271-283`), porque así lo exige
> `cinco-permisos-de-plataforma-por-area-mas-nivel`. Lo que el scenario siempre verificó es la
> ausencia de **grants de contenido** de Nivel, que es lo que este bloque dice ahora.

#### Scenario: el alta de un área crea 3 carpetas y 3 niveles

- **GIVEN** una organización sin el área `Tecnología`
- **WHEN** un Admin crea el área enviando solo el nombre `Tecnología`
- **THEN** la respuesta es exitosa y el área queda creada
- **AND** existen exactamente 3 carpetas asociadas, una por cada sensibilidad `P`, `R` y `C`
- **AND** existen exactamente 3 niveles asociados, numerados 1, 2 y 3
- **AND** ninguna carpeta tiene vínculo de Drive y ningún nivel tiene grants de acceso de contenido
- **AND** existen exactamente 3 grants de sujeto Admin sobre el área, uno por sensibilidad
- _Verificación pytest:_ `test_post_areas_creates_area_with_three_folders_and_three_levels`
  (`test_areas_write_surface.py`) — **EXISTENTE; si cuenta todas las filas de `level_area_access`
  del área, MUST filtrar por sujeto Nivel**. Comparte propiedad con
  `test_create_area_creates_three_folders_and_three_levels`, y la mitad Admin con
  `test_post_areas_seeds_the_admin_grants_in_the_three_sensitivities` (`level-access-grants`)

#### Scenario: las carpetas de un área no se agregan, quitan ni renombran

- **GIVEN** un área existente con sus 3 carpetas
- **WHEN** se intenta crear una cuarta carpeta, borrar una de las 3, o cambiar su sensibilidad vía API
- **THEN** la operación es rechazada: las rutas de alta y baja de carpeta no existen (404/405), el
  `PUT /areas/{id}/folders/{sensitivity}/link` rechaza una sensibilidad fuera de P/R/C con 422, y
  `PATCH /areas/{id}` solo lee `name` (una clave `folders` en el body se ignora, no se rechaza)
- **AND** la base rechaza una cuarta carpeta aunque se escriba por fuera de la API: el índice único
  `collections_area_sensitivity_uq` sobre `(org_id, area_id, sensitivity)` y el CHECK de
  sensibilidad de `collections`
- **AND** el área sigue teniendo exactamente 3 carpetas con las sensibilidades originales
- _Verificación pytest:_ `test_area_folders_are_fixed_and_immutable` (`test_areas_write_surface.py`)
  — mutación: con el índice único no-único, con el CHECK quitado o con el parámetro `sensitivity`
  del PUT tipado como `str`, el test falla.
  (Previously: el THEN pedía "un error explícito". No hay ningún error de dominio: la inmutabilidad
  se sostiene por AUSENCIA de superficie de escritura más las restricciones de la base, así que
  el rechazo es el genérico de una ruta inexistente.)

#### Scenario: el alta falla completa si el nombre está repetido

- **GIVEN** una organización que ya tiene el área `Tecnología`
- **WHEN** un Admin intenta crear otra área con el mismo nombre
- **THEN** la operación es rechazada
- **AND** no queda ninguna carpeta, nivel ni grant de sujeto Admin huérfano de ese intento
- _Verificación pytest:_ `test_post_areas_duplicate_name_returns_409_without_orphan_rows`
  (`test_areas_write_surface.py`) — **EXISTENTE, se amplía** con el conteo de grants de sujeto
  Admin. Comparte propiedad con `test_duplicate_area_name_rejected_without_partial_rows`

---

### Requirement: carpeta-sin-vincular-no-es-estado-de-error

Una carpeta sin vínculo de Drive MUST considerarse un estado **válido**: MUST NOT bloquear la
creación del área, la configuración de permisos ni la consulta. El sistema simplemente no
encuentra contenido en esa carpeta. La UI MUST NOT usar color de error ni de advertencia para el
conteo de carpetas vinculadas (§6.2, contradicción 4). MUST NOT existir validación cruzada entre
"acceso otorgado" y "carpeta vinculada": otorgar acceso a una carpeta sin vincular MUST ser
posible y MUST NOT emitir advertencia en la matriz de permisos (§3).

#### Scenario: consultar un área con carpetas sin vincular no falla

- **GIVEN** un área cuyas 3 carpetas están sin vincular
- **AND** un usuario cuyo Nivel tiene acceso a `P` en esa área
- **WHEN** el usuario consulta sobre esa área
- **THEN** la respuesta es exitosa con 0 chunks recuperados
- **AND** NO se devuelve un 4xx ni un 500
- _Verificación pytest:_ `test_query_on_a_granted_area_with_an_empty_set_returns_200_with_zero_chunks`
  (`test_query_persists_turn.py:972`) — test EXISTENTE, reapuntado desde
  `test_query_area_with_unlinked_folders_returns_empty_not_error`

#### Scenario: se puede otorgar acceso a una carpeta sin vincular

- **GIVEN** un área con la carpeta `Confidencial` sin vincular
- **WHEN** un Admin otorga acceso `C` a un Nivel de esa área
- **THEN** la operación es exitosa
- **AND** la respuesta NO contiene ninguna advertencia ni bloqueo por el vínculo faltante
- _Verificación pytest:_ `test_put_content_access_grants_a_cell_creates_the_row`
  (`test_roles_permissions_write_surface.py:245`) — test EXISTENTE, reapuntado desde
  `test_grant_on_unlinked_folder_is_allowed_without_warning`

#### Scenario: el conteo de carpetas vinculadas no se pinta como error

- **GIVEN** la lista de áreas con un área en `0 de 3` carpetas vinculadas
- **WHEN** se renderiza la fila
- **THEN** el indicador NO usa el token de color de error ni el de advertencia del design system
- _Verificación vitest:_ `unlinked folder count is not rendered with an error token` — **a crear** en el test del componente de lista de áreas

---

### Requirement: subareas-son-informativas

Las sub-áreas MUST ser un dato informativo: MUST NOT filtrar contenido, MUST NOT participar de
ninguna decisión de acceso y su alta o edición MUST NOT disparar lógica de permisos. Un Admin MUST
poder crear y **editar** el nombre de una sub-área (UC-A3).

#### Scenario: crear o editar una sub-área no cambia ningún acceso

- **GIVEN** un usuario con un conjunto conocido de accesos resueltos
- **WHEN** un Admin crea una sub-área y luego le edita el nombre
- **THEN** el conjunto de accesos resueltos del usuario es idéntico antes y después
- _Verificación pytest:_ `test_subarea_crud_does_not_change_resolved_access` (`test_areas_write_surface.py`)
  — compara el perfil de acceso resuelto (`PostgresIdentityAdapter._access_profile`) antes y
  después de crear la sub-área, asignársela a la persona y renombrarla. Mutación: si la
  resolución leyera `subarea_id`, el test falla.

#### Scenario: la sub-área no participa del filtro de recuperación

- **GIVEN** dos usuarios de la misma área y el mismo Nivel, con sub-áreas distintas
- **WHEN** ambos hacen la misma consulta sobre esa área
- **THEN** el conjunto de chunks recuperados es el mismo para los dos
- _Verificación pytest:_ `test_subarea_does_not_filter_retrieval` (`test_areas_write_surface.py`)
  — verifica la ENTRADA del filtro, no los chunks: el único insumo del retrieval que sale de la
  persona es su perfil de acceso resuelto (`collection_ids` / `area_collection_ids`), y tres
  personas del mismo Nivel (sin sub-área, sub-área A, sub-área B) resuelven el mismo perfil. Con
  el mismo filtro, la misma consulta recupera los mismos chunks.

---

### Requirement: nivel-con-nombre-fijo-y-alias-editable

Los Niveles 1, 2 y 3 MUST existir automáticamente en toda área y MUST NOT poder crearse ni
eliminarse. El **número** (1/2/3) MUST ser la identidad estable del Nivel. El **nombre** del Nivel
MUST derivarse del número y MUST ser de solo lectura (§6.3.4, resuelto). El **alias** MUST ser
opcional y editable, MUST NOT tener efecto funcional, y MUST usarse únicamente como dato de apoyo
en el selector de nivel del alta de usuario (UC-R1).

La configuración de cada Nivel MUST ser **100% independiente por área**: el Nivel 1 de un área
MUST NOT heredar ni compartir configuración con el Nivel 1 de otra.

#### Scenario: el nombre del nivel no es editable

- **GIVEN** el Nivel 1 del área `Tecnología`
- **WHEN** se intenta cambiar su nombre vía API
- **THEN** la operación es rechazada con un error explícito
- **AND** el nombre sigue derivándose del número
- _Verificación pytest:_ `test_level_name_is_read_only` (`test_areas_write_surface.py`)

#### Scenario: editar el alias no cambia ningún acceso ni ninguna referencia

- **GIVEN** el Nivel 1 de `Tecnología` con usuarios asignados y grants configurados
- **WHEN** un Admin le pone el alias `Gerente`
- **THEN** los usuarios asignados y los grants siguen resolviendo igual
- **AND** la clave del Nivel sigue siendo el número 1
- _Verificación pytest:_ `test_level_alias_has_no_functional_effect` (`test_areas_write_surface.py`)

#### Scenario: la configuración del Nivel 1 es independiente entre áreas

- **GIVEN** las áreas `Tecnología` y `Marketing`, ambas con su Nivel 1
- **WHEN** un Admin otorga acceso `C` al Nivel 1 de `Tecnología`
- **THEN** el Nivel 1 de `Marketing` sigue sin acceso `C`
- _Verificación pytest:_ `test_level_config_is_independent_per_area` (`test_areas_write_surface.py`)

#### Scenario: los niveles no se pueden crear ni eliminar

- **GIVEN** un área con sus 3 niveles
- **WHEN** se intenta crear un Nivel 4 o eliminar el Nivel 2 vía API
- **THEN** la operación es rechazada
- _Verificación pytest:_ `test_levels_cannot_be_created_or_deleted` (`test_areas_write_surface.py`)

---

### Requirement: la-pantalla-de-acceso-a-otras-areas-escala-a-cien-areas

La configuración de "Acceso a otras áreas" MUST soportar del orden de **100 áreas** sin obligar a
recorrer la lista completa. La tabla MUST ofrecer **búsqueda** por nombre de área y **paginación**,
y el estado por defecto de un Nivel recién creado MUST ser **explícito**: sin acceso a ninguna otra
área (ausencia de fila, ver `level-access-grants`).

> **El diseño de esta pantalla NO existe en el Figma V2.** §6.3.1 lo deja abierto y la propuesta lo
> declara trabajo de diseño pendiente. Este requirement fija la **propiedad funcional** exigible;
> la disposición visual queda bloqueada hasta que exista diseño. La implementación de la UI MUST NOT
> asumir un layout: lo que MUST cumplirse es el comportamiento de los escenarios de abajo.

#### Scenario: la tabla no carga las 100 áreas de una vez

- **GIVEN** una organización con 100 áreas
- **WHEN** un Admin abre la configuración de un Nivel
- **THEN** la tabla de "Acceso a otras áreas" muestra una página acotada, no las 100 filas
- **AND** existe un control de paginación
- _Verificación vitest:_ `renders a paginated page instead of all 100 areas` — comparte propiedad
  con `test_content_access_matrix_renders_other_areas_paginated`
  (`ContentAccessMatrix.test.tsx`): con 45 áreas y `pageSize=20` renderiza "página 1 de 3", no las
  45 filas

#### Scenario: la búsqueda filtra por nombre de área

- **GIVEN** la tabla con 100 áreas
- **WHEN** el Admin escribe `Comercial` en la búsqueda
- **THEN** solo se listan las áreas cuyo nombre coincide
- _Verificación vitest:_ `search filters the other-areas table by name` — **a crear**

#### Scenario: un Nivel nuevo arranca sin acceso a ninguna otra área

- **GIVEN** un área recién creada
- **WHEN** se consultan los accesos de su Nivel 2
- **THEN** el conjunto de accesos a otras áreas es vacío
- **AND** no existe ninguna fila de grant para ese Nivel
- _Verificación pytest:_ comparte propiedad con `test_get_level_config_returns_defaults_for_a_fresh_level` (`test_roles_permissions_write_surface.py`): `other_areas == []` para un Nivel recién creado es exactamente "sin acceso a ninguna otra área, ausencia de fila".

---

### Requirement: una-carpeta-vinculada-tiene-identidad-de-drive-resuelta

Una carpeta MUST considerarse vinculada **sólo** si, además del link, tiene persistida la identidad
resuelta de Drive (`driveId` y `folderId`) verificada con lectura efectiva de la service account. El
link por sí solo MUST NOT bastar: es texto libre escrito por un humano y no es un identificador
estable.

En consecuencia, el estado de una carpeta MUST ser binario y sin zona gris: o está **sin vincular**
(sin link y sin identidad) o está **vinculada y verificada** (link + identidad). MUST NOT existir el
estado intermedio "tiene link pero no se sabe si sirve", que es lo que el sistema producía antes de
este ciclo.

Desvincular una carpeta MUST limpiar link e identidad juntos, y MUST NOT borrar ni purgar el
contenido ya ingerido desde ella.

#### Scenario: no existe carpeta con link pero sin identidad resuelta

- **GIVEN** cualquier área del sistema tras aplicar el cambio
- **WHEN** se enumeran sus carpetas
- **THEN** ninguna tiene `drive_link` no nulo con `driveId` o `folderId` nulos
- _Verificación pytest:_ `test_no_folder_has_a_link_without_resolved_drive_identity`

#### Scenario: el conteo de carpetas vinculadas cuenta sólo las verificadas

- **GIVEN** un área cuyo intento de vincular `C` fue rechazado por inaccesible
- **WHEN** `GET /areas`
- **THEN** `folders_linked_count` de esa área no incluye a `C`
- _Verificación pytest:_ `test_folders_linked_count_counts_only_verified_links`

#### Scenario: desvincular no destruye el contenido ya ingerido

- **GIVEN** una carpeta vinculada con fuentes ya ingeridas desde Drive
- **WHEN** se desvincula la carpeta
- **THEN** link e identidad quedan nulos
- **AND** las fuentes ingeridas y su copia cruda siguen existiendo
- _Verificación pytest:_ `test_unlinking_a_folder_keeps_the_already_ingested_content`

### Requirement: el-detalle-de-area-permite-eliminarla-y-explica-el-rechazo

La pantalla de detalle de un Área MUST ofrecer "Eliminar área" en su encabezado **sólo** a quien
tiene `crear_editar_eliminar_areas`. Activarlo MUST abrir una confirmación que nombra el Área, dice
que el borrado es irreversible, que también se eliminan los accesos configurados de sus Niveles y los
accesos que Niveles de **otras** Áreas tenían sobre ella, y, si el Área tiene subáreas, que las que no
tienen usuarios se eliminan con ella. El aviso de los accesos va **siempre**, haya o no accesos: la
pantalla no los conoce sin pedirlos, y lo que avisa es configuración de otras Áreas que se pierde
(`api-endpoints §delete-areas-rechaza-si-el-area-esta-en-uso`). Sin confirmar MUST NOT emitirse
ninguna petición.

(Previously: la confirmación no mencionaba los accesos, porque un Área con accesos configurados no
se podía borrar: respondía 409 `acceso_propio` o `acceso_cruzado`.)

- **Éxito** (204, o 404 porque ya no existe): la pantalla MUST reemplazar la entrada del historial
  por `/areas` —volver atrás no regresa a un Área borrada— y la lista MUST dejar de mostrarla. El
  detalle del Área borrada MUST NOT volver a pedirse al servidor mientras se navega.
- **Rechazo 409**: la confirmación MUST quedar abierta y mostrar, como alerta, el motivo que
  corresponde al `code` de la respuesta (un texto por cada valor del conjunto cerrado de
  `api-endpoints §delete-areas-rechaza-si-el-area-esta-en-uso`); un `code` ausente o desconocido
  MUST mostrar el texto de `en_uso`. MUST NOT decir ni insinuar que algo se borró.
- **Tiempo agotado**: el resultado es desconocido; el texto MUST NOT afirmar que el borrado no
  ocurrió, y la información del Área MUST refrescarse.
- **Cualquier otro error**: un texto genérico de fallo.
- Si la respuesta llega cuando la pantalla ya no está montada, MUST NOT navegar.

#### Scenario: sin el permiso no hay botón

- **GIVEN** un usuario sin `crear_editar_eliminar_areas` que ve el detalle de un Área
- **WHEN** se renderiza el encabezado
- **THEN** no existe el control "Eliminar área"
- _Verificación vitest:_ `test_area_detail_hides_delete_without_the_permission` (`AreaDetail.test.tsx`)

#### Scenario: la confirmación avisa que se eliminan los accesos, propios y ajenos

- **GIVEN** la confirmación abierta
- **WHEN** se renderiza
- **THEN** el texto dice que se eliminan los accesos configurados de sus niveles y los que niveles de
  otras áreas tenían sobre esta área
- _Verificación vitest:_ `test_delete_area_dialog_warns_that_access_configuration_is_deleted_too`
  (`DeleteAreaDialog.test.tsx`)

#### Scenario: confirmar borra y reemplaza la ruta por la lista

- **GIVEN** un Área sin uso y un usuario con el permiso
- **WHEN** confirma la eliminación y el servidor responde 204
- **THEN** se llama `router.replace("/areas")` y se invalidan las Áreas, las colecciones y los permisos de administración
- **AND** el detalle del Área se marca obsoleto sin volver a pedirse
- _Verificación vitest:_ `test_delete_area_navigates_with_replace_and_invalidates_its_caches`;
  `test_use_delete_area_treats_404_as_already_deleted` (`useDeleteArea.test.ts`)

#### Scenario: cada code muestra su motivo y el diálogo queda abierto

- **GIVEN** la confirmación abierta
- **WHEN** el servidor responde 409 con `code` = cada valor del conjunto cerrado, y con uno desconocido
- **THEN** la alerta muestra el texto de ese `code` (el de `en_uso` para el desconocido) y el diálogo sigue abierto
- _Verificación vitest:_ `test_area_delete_error_message_has_one_text_per_code` (`areaDeleteErrors.test.ts`) y
  `test_delete_area_dialog_shows_the_reason_and_stays_open`

#### Scenario: una respuesta tardía no navega desde otra pantalla

- **GIVEN** una eliminación pendiente
- **WHEN** el detalle se desmonta y después el servidor responde 204
- **THEN** no se llama `router.replace`, y las cachés igual se invalidan
- _Verificación vitest:_ `test_delete_area_does_not_navigate_after_unmount`

#### Scenario: el tiempo agotado no afirma que no se borró

- **GIVEN** la confirmación abierta
- **WHEN** la petición agota su tiempo
- **THEN** el texto dice que no se pudo confirmar el resultado y las cachés del Área se invalidan
- _Verificación vitest:_ `test_use_delete_area_invalidates_on_timeout`

### Requirement: la-lista-de-areas-se-ordena-por-cualquier-columna

La tabla de `/areas` MUST permitir ordenar por **cada** columna con datos: Nombre, Subáreas (cantidad)
y Estado de conexión (cantidad de carpetas vinculadas, la misma que muestra la columna). El orden
MUST aplicarse **después** del buscador y del filtro, sobre el conjunto completo que devuelve
`GET /areas` (no paginado).

- Cada encabezado ordenable MUST ser un botón dentro de la celda y la celda MUST declarar `aria-sort`;
  la columna sin datos (la flecha) MUST NOT declararlo.
- Activar la columna activa MUST alternar ascendente/descendente; activar otra MUST ordenarla
  ascendente. No hay estado "sin orden".
- Nombre MUST compararse sin distinguir mayúsculas ni acentos y con números en orden natural.
- Todo empate MUST desempatarse por Nombre **ascendente**, en ambas direcciones.
- Al entrar, el orden MUST ser Nombre ascendente; no se persiste entre visitas.

#### Scenario: el orden por defecto es Nombre ascendente, con acentos y números naturales

- **GIVEN** las Áreas "Área 10", "área 2", "Bodega" y "Zeta"
- **WHEN** se abre `/areas`
- **THEN** el orden es "área 2", "Área 10", "Bodega", "Zeta" y Nombre declara `aria-sort="ascending"`
- _Verificación vitest:_ `test_areas_default_order_is_name_ascending_accent_and_case_insensitive` (`areasSort.test.ts`);
  el `aria-sort`: `test_areas_list_default_order_is_name_ascending_with_aria_sort` (`AreasList.test.tsx`)

#### Scenario: las columnas numéricas ordenan por cantidad y desempatan por nombre ascendente

- **GIVEN** Áreas con cantidades repetidas de subáreas y de carpetas vinculadas
- **WHEN** se ordena por Subáreas y por Estado de conexión, en cada dirección
- **THEN** el orden sigue la cantidad y los empates quedan por Nombre ascendente también en descendente
- _Verificación vitest:_ `test_areas_numeric_columns_sort_by_count_with_name_ascending_ties`

#### Scenario: el encabezado alterna dos estados y se combina con el filtro

- **GIVEN** `/areas` con un término de búsqueda aplicado
- **WHEN** se activa dos veces "Subáreas" y después "Nombre"
- **THEN** Subáreas pasa a `ascending` y luego a `descending`; Nombre queda `ascending` y Subáreas `none`
- **AND** sólo se muestran las filas que pasan el buscador, y la columna de la flecha no declara `aria-sort`
- _Verificación vitest:_ `test_areas_list_sort_header_toggles_and_respects_the_filter` (`AreasList.test.tsx`)

#### Scenario: la tabla de fuentes conserva su conducta con el encabezado compartido

- **GIVEN** la tabla de fuentes usando el mismo componente de encabezado ordenable
- **WHEN** corren sus tests existentes de orden y de `aria-sort`
- **THEN** pasan sin cambios
- _Verificación vitest:_ `SourcesTable.test.tsx` y `SourcesTableSection.test.tsx` — EXISTENTES, sin cambios

### Requirement: lista-de-areas-contrato-visual-del-rebrand

La lista de áreas MUST renderizar el título en `headline-md` display y el subtítulo 16 Medium; una
barra de filtros con búsqueda outlined con ícono leading, el select "Estado de conexión" con label
flotante y el botón "Nueva área" con fondo Secondary y texto On Secondary; y la tabla dentro de un
contenedor Surface de radio 8 con sombra. El estado de conexión de cada fila MUST mostrarse como un
punto de 6px más el texto 14 Medium, **ambos del mismo color**: Success con 3/3 carpetas vinculadas,
Warning con 1 o 2, Error con 0.

**Fuera de este requirement (decisión del 2026-10-01):** la lista de áreas no tiene paginación hoy y
este cambio no la agrega. Figma la dibuja, pero es funcionalidad nueva, no presentación; queda como
seguimiento (`tasks.md` → "Out of scope").

#### Scenario: el estado de conexión se colorea por cantidad de carpetas vinculadas

- **GIVEN** tres áreas con 3, 2 y 0 carpetas vinculadas
- **WHEN** la lista renderiza
- **THEN** el punto y el texto de cada fila llevan Success, Warning y Error respectivamente
- **AND** en cada fila el punto y el texto comparten el mismo token de color
- _Verificación vitest:_ `test_areas_list_connection_status_colors_by_linked_folder_count` (`AreasList.test.tsx`) — **a crear**

#### Scenario: Nueva área usa el par Secondary

- **GIVEN** un usuario con permiso para crear áreas
- **WHEN** la lista renderiza
- **THEN** el botón "Nueva área" lleva `bg-accent`/`text-accent-foreground` (rol Secondary)
- _Verificación vitest:_ `test_new_area_button_uses_secondary_pair` — **a crear**

### Requirement: detalle-de-area-contrato-visual-del-rebrand

El detalle de área MUST renderizar un botón de texto "Volver a áreas" (ícono `arrow_back`, color
Secondary), el título en `headline-md` display y dos contenedores Surface de radio 8: Carpetas y
Subáreas. Cada una de las 3 cards de carpeta MUST llevar la state layer Outline al 8% como fondo, radio
8 y sombra; su badge MUST decir `Vinculada` (Success Container / On Success Container) o
`Pendiente` (Warning Container / On Warning Container). Cada card MUST mostrar una línea de
descripción en 14 Regular On Surface con copy **fijo por nivel de sensibilidad** (no es un dato del
área; vive en `messages/{es,en}.json`, decisión del 2026-10-01):

| Nivel | Copy (es) |
|---|---|
| Público interno | Documentación que puede consultar cualquier persona de Tekiio, sin restricciones dentro de la empresa. |
| Restringido | Información sensible del área, visible solo para roles con acceso habilitado, por ej. datos de clientes, propuestas o configuraciones internas. |
| Confidencial | Información crítica o de alto riesgo si se filtra, por ej. contratos, datos financieros o información legal. Acceso limitado al nivel más alto del área. |

Una carpeta vinculada MUST ofrecer
`Cambiar` como botón outlined de ancho completo en On Primary Container; una no vinculada MUST
ofrecer `Vincular carpeta` con fondo Primary y texto On Primary. Subáreas MUST ofrecer "Agregar
subárea" como botón de texto Primary y filas de 52px. Los modales de vincular/editar y sus mensajes
de rechazo (`api-endpoints`) no cambian.

**Fuera de este requirement (decisión del 2026-10-01):** el control de borrado de subárea que dibuja
Figma no existe hoy en el frontend y este cambio no lo agrega: es una acción destructiva gateada por
permiso, no presentación. El backend ya expone `DELETE /subareas/{subarea_id}`
(`apps/backend/src/mobeats_kb/api/routers/areas.py:945`); falta solo el lado del frontend. Queda como
seguimiento (`tasks.md` → "Out of scope").

#### Scenario: el badge y la acción dependen de si la carpeta está vinculada

- **GIVEN** un área con una carpeta vinculada y dos sin vincular
- **WHEN** el detalle renderiza
- **THEN** la vinculada muestra `Vinculada` y `Cambiar`, y las otras dos `Pendiente` y `Vincular carpeta`
- _Verificación vitest:_ `test_area_detail_folder_card_badge_and_action_follow_link_state` (`AreaDetail.test.tsx`) — **a crear**

#### Scenario: cada card muestra el copy fijo de su nivel de sensibilidad

- **GIVEN** un área con sus tres carpetas (Público interno, Restringido, Confidencial)
- **WHEN** el detalle renderiza
- **THEN** cada card muestra el copy de su nivel, en 14 Regular On Surface
- **AND** el copy sale de `messages/{es,en}.json`, con las mismas claves en los dos idiomas
- _Verificación vitest:_ `test_area_detail_folder_cards_show_the_fixed_description_per_sensitivity_level` (`AreaDetail.test.tsx`) — **a crear**

#### Scenario: los badges usan los pares de contenedor

- **GIVEN** el mismo detalle
- **WHEN** se inspeccionan los badges
- **THEN** `Vinculada` lleva el par Success Container y `Pendiente` el par Warning Container
- _Verificación vitest:_ `test_area_detail_badges_use_container_token_pairs` — **a crear**. Los
  contenedores son los valores ajustados por WCAG (`#0e6b52`, `#7a5600`), no los de Figma
  (`frontend-design-system §rebrand-pares-on-color-cumplen-contraste`).
