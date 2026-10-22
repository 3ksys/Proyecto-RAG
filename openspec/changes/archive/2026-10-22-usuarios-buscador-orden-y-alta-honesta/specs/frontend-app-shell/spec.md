# Delta for frontend-app-shell

Base: `openspec/specs/frontend-app-shell/spec.md`. Carril **Chico** (sin migración, sin capability
nueva, sin auth/RLS; solo frontend): spec delta + tasks inline, sin `proposal` ni `design`.

**Origen.**

- **P-10** (`docs/planning/pendientes.md`, pedido del usuario, 2026-10-22): la tabla de `/users` solo
  filtra por sujeto (`UsersTableSection.tsx`); no tiene buscador general ni orden por columna, a
  diferencia de `/sources`.
- **UAT-54779** (OpenProject 54779, pendiente **U-02a**): "No llega el mail al usuario al crear usuario
  y enviar invitación". El sistema no envía mails: `POST /users` (`api/routers/users.py`) solo crea la
  fila `pending`, y no hay integración de correo en ningún lado. El botón del alta decía "Crear y enviar
  invitación". La persona creada igual puede entrar: su primer login con Google activa la fila
  `pending`. El envío real es **U-02b** y queda fuera de este cambio.

**Texto normativo previo.** Se buscó `enviar invitación`, `invitación`, `invitacion`, `NewUserModal`,
`UsersTableSection` y `UsersFilterBar` en `openspec/specs/`: **ningún requirement** describe el alta de
usuario ni la tabla de `/users` más allá del gate de administración
(`las-pantallas-de-administracion-son-solo-del-admin`) y del modal de edición
(`el-modal-de-usuario-cambia-el-tipo-de-sujeto-con-confirmacion`), y ninguno promete un mail. No hay
MUST colgado que modificar; los dos requirements son ADDED.

## ADDED Requirements

### Requirement: la-tabla-de-usuarios-se-busca-y-se-ordena-sobre-el-dataset-completo

La pantalla `/users` MUST ofrecer un **buscador general** ("Buscar en todas las columnas", el mismo
texto, ubicación y forma que el de `/sources`) que filtre las filas cuyo texto **visible** contenga el
término en al menos una de estas columnas: Nombre (`display_name`), Email, Acceso (la etiqueta del
sujeto que dibuja la fila: "Administrador", "Sin asignar" o "Área — Nivel") y Estado (la etiqueta del
estado: "Activo", "Inactivo", "Pendiente"). La comparación MUST ignorar mayúsculas y acentos, y MUST
hacerse **por celda**: un término no puede matchear cruzando el borde entre dos columnas. Los valores
crudos del enum (`active`, `pending`, …) MUST NOT matchear, porque no aparecen en pantalla. Un término
vacío o solo de espacios MUST NOT filtrar nada. El buscador y el filtro por Acceso MUST combinarse con
AND.

La pantalla MUST ofrecer además un filtro **Estado**, junto al de Acceso y con la misma forma (un
`<select>` rotulado "Estado"), con un conjunto **cerrado** de opciones: "Todos los estados", "Activo",
"Pendiente" e "Inactivo". Las etiquetas MUST ser las mismas que dibuja el `UserStatusPill` de la fila
(`getUserStatusConfig`), no una lista escrita aparte. El filtro MUST comparar el **valor** del estado
(`active`, `pending`, `inactive`) por igualdad exacta: "Activo" MUST NOT devolver filas "Inactivo".
"Todos los estados" MUST NOT filtrar nada. Las opciones MUST ofrecerse todas aunque ninguna fila
cargada tenga ese estado. Buscador, Acceso y Estado MUST combinarse con AND.

El buscador sigue siendo texto libre por **subcadena**, y eso es deliberado: buscar "activo" también
devuelve las filas "Inactivo", porque "activo" está dentro de "Inactivo". Ese comportamiento MUST
mantenerse; la forma de aislar un estado es el filtro Estado (hallazgo RELIABILITY-002 del review).

Las columnas Nombre, Email, Acceso y Estado MUST exponer un control de orden (`SortHeaderButton`,
compartido con `/sources` y `/areas`) dentro de su `<th>`, que lleva `aria-sort` (`none`, `ascending`
o `descending`); la columna de acciones MUST NOT llevar `aria-sort`. El control alterna **tres
estados** sobre la misma columna —ascendente, descendente, sin orden— igual que `/sources`; elegir
otra columna arranca en ascendente. Sin orden es el **orden de llegada** de `GET /users`
(`ORDER BY u.email`): la tabla sin tocar MUST verse exactamente como antes de este cambio. Acceso y
Estado se ordenan por su **etiqueta visible**, no por el valor crudo, con el mismo collator `es`
numérico que `/sources`; los empates se desempatan por nombre ascendente, sin invertir.

El orden de operaciones MUST ser filtrar → ordenar → paginar, sobre la lista completa que trae
`useUsers()` (el endpoint no pagina ni filtra). Todo cambio de búsqueda, de Estado o de orden MUST
volver a la página 1; `clampPage` sigue como red de seguridad.

#### Scenario: la búsqueda matchea cada columna visible, sin acentos ni mayúsculas

- **GIVEN** usuarios con nombre "Lucía Fernández", email `martin.gomez@…`, Acceso "Tecnología — Nivel
  2" y Estado "Pendiente"
- **WHEN** se busca "lucia", "MARTIN.GOMEZ", "tecnologia" o "pendiente"
- **THEN** cada término devuelve la fila cuyo texto visible lo contiene, y solo esa
- _Verificación vitest:_ `test_filter_users_by_search_matches_every_visible_text_column`
  (`tests/unit/lib/usersFilter.test.ts`)
- _Verificación vitest:_ `test_filter_users_by_search_ignores_accents_and_case`
  (`tests/unit/lib/usersFilter.test.ts`)

#### Scenario: un término vacío no filtra y un valor crudo del enum no matchea

- **GIVEN** la lista completa
- **WHEN** se busca `""`, `"   "` o `"active"`
- **THEN** los dos primeros devuelven todas las filas, y `"active"` devuelve solo las filas cuyo texto
  visible lo contiene (ninguna, si no hay un email o nombre que lo lleve)
- _Verificación vitest:_ `test_filter_users_by_search_with_a_blank_query_returns_every_user`
  (`tests/unit/lib/usersFilter.test.ts`)
- _Verificación vitest:_ `test_filter_users_by_search_never_matches_raw_enum_values`
  (`tests/unit/lib/usersFilter.test.ts`)

#### Scenario: cada columna ordena ascendente y descendente, y sin orden respeta la llegada

- **GIVEN** cuatro usuarios en orden de llegada
- **WHEN** se ordena por Nombre, Email, Acceso o Estado en cada dirección, o sin clave de orden
- **THEN** el orden sigue el texto visible en esa dirección; sin clave, el orden es exactamente el de
  llegada; los empates quedan por nombre ascendente en las dos direcciones
- _Verificación vitest:_ `test_sort_users_orders_each_column_ascending_and_descending`
  (`tests/unit/lib/usersSort.test.ts`)
- _Verificación vitest:_ `test_sort_users_null_key_keeps_the_fetch_order`
  (`tests/unit/lib/usersSort.test.ts`)
- _Verificación vitest:_ `test_sort_users_breaks_ties_by_name_ascending_in_both_directions`
  (`tests/unit/lib/usersSort.test.ts`)
- _Verificación vitest:_ `test_toggle_users_sort_cycles_asc_desc_unsorted`
  (`tests/unit/lib/usersSort.test.ts`)

#### Scenario: escribir en el buscador filtra la tabla y vuelve a la página 1

- **GIVEN** `/users` con 12 usuarios, tamaño de página 10, en la página 2
- **WHEN** el administrador escribe un término en "Buscar en todas las columnas"
- **THEN** la tabla muestra solo las filas que matchean y la paginación vuelve a la página 1
- _Verificación vitest:_ `test_users_page_search_filters_rows_and_resets_to_page_1`
  (`tests/unit/app/users-page.test.tsx`)

#### Scenario: el buscador se combina con el filtro por Acceso

- **GIVEN** `/users` con el filtro Acceso en un Área
- **WHEN** se busca un término que matchea filas de esa Área y de otra
- **THEN** solo quedan las filas que cumplen las dos condiciones
- _Verificación vitest:_ `test_users_page_search_combines_with_the_subject_filter`
  (`tests/unit/app/users-page.test.tsx`)

#### Scenario: el filtro Estado aísla "Activo", que el buscador no puede separar de "Inactivo"

- **GIVEN** usuarios Activos, uno Inactivo y uno Pendiente
- **WHEN** se busca "activo" en el buscador, y después se limpia y se elige Estado "Activo"
- **THEN** la búsqueda devuelve las filas Activas **y** la Inactiva (subcadena, a propósito), y el
  filtro Estado devuelve solo las Activas
- _Verificación vitest:_ `test_users_page_estado_activo_isolates_the_active_users`
  (`tests/unit/app/users-page.test.tsx`)
- _Verificación vitest:_ `test_filter_users_by_search_activo_also_matches_inactivo_by_design`
  (`tests/unit/lib/usersFilter.test.ts`)
- _Verificación vitest:_ `test_filter_users_by_status_activo_isolates_active_users_only`
  (`tests/unit/lib/usersFilter.test.ts`)
- _Verificación vitest:_ `test_filter_users_by_status_matches_each_status_exactly`
  (`tests/unit/lib/usersFilter.test.ts`)
- _Verificación vitest:_ `test_filter_users_by_status_todos_returns_every_user`
  (`tests/unit/lib/usersFilter.test.ts`)

#### Scenario: Estado se combina con Acceso y con el buscador, y vuelve a la página 1

- **GIVEN** `/users` con Acceso en un Área y un término de búsqueda
- **WHEN** se elige un Estado
- **THEN** solo quedan las filas que cumplen las tres condiciones, y elegir "Todos los estados"
  devuelve las que cumplen las otras dos
- **AND** con 12 usuarios en la página 2, cambiar el Estado vuelve a la página 1 aunque la 2 siga
  existiendo
- _Verificación vitest:_ `test_users_page_estado_combines_with_acceso_and_search`
  (`tests/unit/app/users-page.test.tsx`)
- _Verificación vitest:_ `test_filter_users_by_status_combines_with_subject_and_search`
  (`tests/unit/lib/usersFilter.test.ts`)
- _Verificación vitest:_ `test_users_table_section_filters_by_status_then_paginates_the_filtered_set`
  (`tests/unit/components/UsersTableSection.test.tsx`)
- _Verificación vitest:_ `test_users_page_estado_change_resets_to_page_1`
  (`tests/unit/app/users-page.test.tsx`)

#### Scenario: el filtro Estado ofrece el conjunto cerrado con las etiquetas de la fila

- **GIVEN** `/users` con usuarios que están todos Activos
- **WHEN** se abre el filtro Estado
- **THEN** ofrece "Todos los estados", "Activo", "Pendiente" e "Inactivo", en ese orden, y elegir una
  opción avisa el valor crudo (`active`, …)
- _Verificación vitest:_ `test_users_page_estado_offers_the_closed_set_even_without_rows_in_that_state`
  (`tests/unit/app/users-page.test.tsx`)
- _Verificación vitest:_ `test_user_status_filter_options_are_the_closed_set_with_the_pill_labels`
  (`tests/unit/lib/usersFilter.test.ts`)
- _Verificación vitest:_ `test_users_filter_bar_renders_the_estado_dropdown_with_the_given_options`
  (`tests/unit/components/UsersFilterBar.test.tsx`)
- _Verificación vitest:_ `test_users_filter_bar_selecting_activo_calls_on_status_filter_change_with_active`
  (`tests/unit/components/UsersFilterBar.test.tsx`)
- _Verificación vitest:_ `test_users_filter_bar_estado_reflects_the_controlled_value`
  (`tests/unit/components/UsersFilterBar.test.tsx`)

#### Scenario: tocar un encabezado ordena la lista entera y lo anuncia con aria-sort

- **GIVEN** `/users` sin tocar
- **WHEN** el administrador toca "Nombre" una vez y después otra
- **THEN** la tabla queda por nombre ascendente con `aria-sort="ascending"` en ese `<th>`, después
  descendente con `aria-sort="descending"`, y los demás encabezados ordenables dicen `none`
- **AND** sin tocar ningún encabezado, las filas están en el orden de llegada
- _Verificación vitest:_ `test_users_page_header_click_sorts_and_sets_aria_sort`
  (`tests/unit/app/users-page.test.tsx`)
- _Verificación vitest:_ `test_users_page_untouched_table_keeps_the_fetch_order`
  (`tests/unit/app/users-page.test.tsx`)
- _Verificación vitest:_ `test_users_table_sets_aria_sort_only_on_sortable_columns`
  (`tests/unit/components/UsersTable.test.tsx`)

### Requirement: el-alta-de-usuario-no-promete-un-mail-que-no-se-envia

El modal "Nuevo usuario" (`NewUserModal`) MUST NOT afirmar ni sugerir que se envía un mail o una
invitación, porque el sistema no envía ninguno (`POST /users` solo crea la fila `pending`). El botón
de envío MUST decir "Crear usuario", y "Creando..." mientras la creación está en curso.

Cuando la creación resuelve, el modal MUST NOT cerrarse solo: MUST mostrar un estado de éxito con el
texto "Usuario creado. Todavía no enviamos invitaciones por mail: avisale que ingrese con su cuenta de
Google en {link}.", donde `{link}` es la URL de la aplicación (`window.location.origin`), seleccionable
como texto. MUST ofrecer "Copiar link", que escribe esa URL en el portapapeles y confirma con
"Copiado"; si el portapapeles falla, MUST NOT mostrar "Copiado" y el link sigue visible y
seleccionable. MUST ofrecer "Listo", que cierra el modal. El camino de error no cambia: el modal queda
abierto con el mensaje.

Una creación que resuelve **después** de que el modal se cerró (Escape, overlay) MUST NOT mostrar el
estado de éxito al reabrirlo ni reabrirlo: la resolución se ata al intento que la originó, no al
modal. Lo mismo vale si la creación abandonada **falla**: su error MUST NOT aparecer en el formulario
reabierto, que sigue vacío y usable (hallazgo RELIABILITY-001 del review).

#### Scenario: el botón dice lo que hace

- **GIVEN** el modal abierto
- **WHEN** se lee el botón de envío, antes y durante la creación
- **THEN** dice "Crear usuario" y después "Creando...", y ningún texto del modal menciona una
  invitación ni un mail enviado
- _Verificación vitest:_ `test_new_user_modal_submit_button_says_crear_usuario_and_never_promises_an_invitation`
  (`tests/unit/components/NewUserModal.test.tsx`)
- _Verificación vitest:_ `test_new_user_modal_submit_shows_pending_ui_and_disables_cancelar`
  (`tests/unit/components/NewUserModal.test.tsx`)

#### Scenario: el éxito muestra el link en vez de cerrar

- **GIVEN** el formulario completo
- **WHEN** la creación resuelve
- **THEN** el modal sigue abierto, muestra "Usuario creado" con la URL de la aplicación, y no llamó a
  `onOpenChange(false)`
- _Verificación vitest:_ `test_new_user_modal_success_shows_the_google_login_link_instead_of_closing`
  (`tests/unit/components/NewUserModal.test.tsx`)

#### Scenario: copiar el link, con y sin portapapeles

- **GIVEN** el estado de éxito
- **WHEN** se toca "Copiar link"
- **THEN** el portapapeles recibe la URL y el botón dice "Copiado"; si el portapapeles rechaza, no
  dice "Copiado" y la URL sigue en pantalla
- _Verificación vitest:_ `test_new_user_modal_copiar_link_writes_the_url_and_says_copiado`
  (`tests/unit/components/NewUserModal.test.tsx`)
- _Verificación vitest:_ `test_new_user_modal_copy_failure_keeps_the_link_visible`
  (`tests/unit/components/NewUserModal.test.tsx`)

#### Scenario: "Listo" cierra

- **GIVEN** el estado de éxito
- **WHEN** se toca "Listo"
- **THEN** se llama `onOpenChange(false)`
- _Verificación vitest:_ `test_new_user_modal_listo_closes_the_modal`
  (`tests/unit/components/NewUserModal.test.tsx`)

#### Scenario: una creación tardía no contamina el modal reabierto

- **GIVEN** una creación en curso
- **WHEN** el modal se cierra, se reabre, y recién entonces la creación resuelve
- **THEN** el modal reabierto sigue en el formulario vacío, sin estado de éxito
- _Verificación vitest:_ `test_new_user_modal_late_resolution_after_close_does_not_show_success`
  (`tests/unit/components/NewUserModal.test.tsx`)

#### Scenario: un rechazo tardío no pinta error en el modal reabierto

- **GIVEN** una creación en curso
- **WHEN** el modal se cierra, se reabre, y recién entonces la creación falla (por ejemplo, email
  duplicado)
- **THEN** el modal reabierto no muestra ningún error, sigue en el formulario vacío con "Crear
  usuario", y se puede completar de nuevo
- _Verificación vitest:_ `test_new_user_modal_late_rejection_after_close_and_reopen_shows_no_error`
  (`tests/unit/components/NewUserModal.test.tsx`)
