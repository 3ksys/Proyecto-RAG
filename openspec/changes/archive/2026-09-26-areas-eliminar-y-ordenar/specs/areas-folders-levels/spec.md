# Delta for areas-folders-levels

Base: `openspec/specs/areas-folders-levels/spec.md`.

Ningún spec describe hoy las pantallas `/areas` y `/areas/[areaId]` más allá del contrato de datos
(`api-endpoints §get-areas-…`, `§get-detalle-de-area`) y del guard de gutters de
`frontend-app-shell`. Esta capability ya aloja conducta de pantalla sobre Áreas
(`la-pantalla-de-acceso-a-otras-areas-escala-a-cien-areas`), así que los dos requirements nuevos van
acá.

- **ADDED** `el-detalle-de-area-permite-eliminarla-y-explica-el-rechazo`.
- **ADDED** `la-lista-de-areas-se-ordena-por-cualquier-columna`.

## ADDED Requirements

### Requirement: el-detalle-de-area-permite-eliminarla-y-explica-el-rechazo

La pantalla de detalle de un Área MUST ofrecer "Eliminar área" en su encabezado **sólo** a quien
tiene `crear_editar_eliminar_areas`. Activarlo MUST abrir una confirmación que nombra el Área, dice
que el borrado es irreversible y, si el Área tiene subáreas, que las que no tienen usuarios se
eliminan con ella. Sin confirmar MUST NOT emitirse ninguna petición.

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
- _Verificación vitest:_ `test_area_detail_hides_delete_without_the_permission` — **a crear** (`AreaDetail.test.tsx`)

#### Scenario: confirmar borra y reemplaza la ruta por la lista

- **GIVEN** un Área sin uso y un usuario con el permiso
- **WHEN** confirma la eliminación y el servidor responde 204
- **THEN** se llama `router.replace("/areas")` y se invalidan las Áreas, las colecciones y los permisos de administración
- **AND** el detalle del Área se marca obsoleto sin volver a pedirse
- _Verificación vitest:_ `test_delete_area_navigates_with_replace_and_invalidates_its_caches` — **a crear**;
  `test_use_delete_area_treats_404_as_already_deleted` — **a crear** (`useDeleteArea.test.ts`)

#### Scenario: cada code muestra su motivo y el diálogo queda abierto

- **GIVEN** la confirmación abierta
- **WHEN** el servidor responde 409 con `code` = cada valor del conjunto cerrado, y con uno desconocido
- **THEN** la alerta muestra el texto de ese `code` (el de `en_uso` para el desconocido) y el diálogo sigue abierto
- _Verificación vitest:_ `test_area_delete_error_message_has_one_text_per_code` (`areaDeleteErrors.test.ts`) y
  `test_delete_area_dialog_shows_the_reason_and_stays_open` — **a crear**

#### Scenario: una respuesta tardía no navega desde otra pantalla

- **GIVEN** una eliminación pendiente
- **WHEN** el detalle se desmonta y después el servidor responde 204
- **THEN** no se llama `router.replace`, y las cachés igual se invalidan
- _Verificación vitest:_ `test_delete_area_does_not_navigate_after_unmount` — **a crear**

#### Scenario: el tiempo agotado no afirma que no se borró

- **GIVEN** la confirmación abierta
- **WHEN** la petición agota su tiempo
- **THEN** el texto dice que no se pudo confirmar el resultado y las cachés del Área se invalidan
- _Verificación vitest:_ `test_use_delete_area_invalidates_on_timeout` — **a crear**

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
- _Verificación vitest:_ `test_areas_default_order_is_name_ascending_accent_and_case_insensitive` — **a crear** (`areasSort.test.ts`)

#### Scenario: las columnas numéricas ordenan por cantidad y desempatan por nombre ascendente

- **GIVEN** Áreas con cantidades repetidas de subáreas y de carpetas vinculadas
- **WHEN** se ordena por Subáreas y por Estado de conexión, en cada dirección
- **THEN** el orden sigue la cantidad y los empates quedan por Nombre ascendente también en descendente
- _Verificación vitest:_ `test_areas_numeric_columns_sort_by_count_with_name_ascending_ties` — **a crear**

#### Scenario: el encabezado alterna dos estados y se combina con el filtro

- **GIVEN** `/areas` con un término de búsqueda aplicado
- **WHEN** se activa dos veces "Subáreas" y después "Nombre"
- **THEN** Subáreas pasa a `ascending` y luego a `descending`; Nombre queda `ascending` y Subáreas `none`
- **AND** sólo se muestran las filas que pasan el buscador, y la columna de la flecha no declara `aria-sort`
- _Verificación vitest:_ `test_areas_list_sort_header_toggles_and_respects_the_filter` — **a crear** (`AreasList.test.tsx`)

#### Scenario: la tabla de fuentes conserva su conducta con el encabezado compartido

- **GIVEN** la tabla de fuentes usando el mismo componente de encabezado ordenable
- **WHEN** corren sus tests existentes de orden y de `aria-sort`
- **THEN** pasan sin cambios
- _Verificación vitest:_ `SourcesTable.test.tsx` y `SourcesTableSection.test.tsx` — EXISTENTES, sin cambios
