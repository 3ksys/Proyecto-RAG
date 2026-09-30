# Delta for api-endpoints

Base: `openspec/specs/api-endpoints/spec.md`. Carril **Chico**: sin migración, sin capability nueva,
sin cambio de autorización.

- **ADDED** `put-carpetas-rechaza-una-carpeta-de-drive-ya-vinculada`, inmediatamente después de
  `put-carpetas-vincula-o-cambia-el-link-de-drive`. El 409 por `ux_collections_drive_folder`
  (RISK-004) ya existía en el código pero ningún requirement lo nombraba, y viajaba como
  `HTTPException(409)`: el handler genérico le forzaba `type="about:blank"` y le enmascaraba el
  `detail` a `"Conflict."`, así que el cliente no podía distinguirlo y el modal decía "Intentá de
  nuevo", que nunca funciona.

**Sin cambios, a propósito:** `put-carpetas-vincula-o-cambia-el-link-de-drive`. Se agrega un
requirement aparte en vez de un `MODIFIED` porque el contrato nuevo es un caso de rechazo con
superficie propia (`type`, miembros de extensión, texto de la UI), y copiar entero el requirement
base —nueve escenarios— para sumarle uno haría irrevisable el delta.

**Deuda declarada:** no existe una acción para desvincular una carpeta. El mensaje por eso no la
sugiere; agregarla es otro cambio.

## ADDED Requirements

### Requirement: put-carpetas-rechaza-una-carpeta-de-drive-ya-vinculada

Cuando `PUT /areas/{area_id}/folders/{sensitivity}/link` resuelve un link a una carpeta de Drive que
**ya está vinculada a otra carpeta** de la misma organización (índice único
`ux_collections_drive_folder`, RISK-004), el endpoint MUST responder **409** en formato
`application/problem+json` con `type` igual a
`https://mobeats.io/problems/drive-folder-already-linked` y un `detail` fijo, y la carpeta destino
MUST quedar exactamente como estaba.

El problem MUST llevar, como **miembros de extensión** de RFC 7807 §3.2, `linked_area_name` (el
nombre del Área) y `linked_sensitivity` (`publico_interno` | `restringido` | `confidencial`) de la
carpeta donde **ya** está vinculada — no los de la carpeta destino. `ProblemDetail` sólo trae
`code`, que es un conjunto cerrado y no puede llevar un nombre; por eso son miembros propios, igual
que los de `DuplicateSourceNameProblem`. La búsqueda MUST correr en una transacción nueva, posterior
al rollback, bajo el mismo GUC de tenant. Si esa búsqueda no encuentra la otra carpeta (una carrera:
se desvinculó o se re-vinculó entre la violación y la búsqueda), los dos miembros MUST ir
**ausentes**, no en `null`, y el 409 conserva `type` y `detail`.

Nombrar el Área **no es una fuga nueva**: la ruta exige `require_org(vincular_carpetas_drive)`, un
permiso de administración de la organización, y ese llamante ya ve todas las Áreas y sus carpetas
por `GET /areas` y `GET /areas/{area_id}`. El problem MUST NOT llevar ids, identificadores de Drive
ni el nombre de la restricción.

La UI MUST mapear este 409 **por `type`**, nunca por `detail` ni por `status`, a un texto que diga la
causa y nombre dónde está vinculada: *"Esa carpeta de Drive ya está vinculada a {Área} —
{Público interno | Restringido | Confidencial}. Una carpeta de Drive solo puede estar vinculada una
vez: usá otra carpeta."* Sin los miembros (o con una sensibilidad desconocida), la versión sin
nombre: *"…ya está vinculada a otra carpeta de la organización…"*. El texto MUST NOT sugerir
reintentar ni desvincular. Cualquier otro error conserva el texto genérico actual.

#### Scenario: el 409 nombra el Área y la sensibilidad donde ya está vinculada

- **GIVEN** la carpeta de Drive `X` vinculada a `Ventas` / Confidencial
- **WHEN** `PUT /areas/{compras}/folders/R/link` con un link que resuelve a `X`
- **THEN** HTTP 409 con `type` `https://mobeats.io/problems/drive-folder-already-linked`
- **AND** `linked_area_name: "Ventas"` y `linked_sensitivity: "confidencial"` — Áreas y
  sensibilidades distintas a propósito, para que devolver las del destino falle
- _Verificación pytest:_ `test_duplicate_drive_folder_conflict_names_the_area_and_sensitivity_where_it_is_linked`
  (`test_areas_write_surface.py`, Postgres real como `mobeats_app` bajo RLS)

#### Scenario: el rechazo deja la carpeta destino como estaba

- **GIVEN** la carpeta de Drive ya vinculada a la carpeta `C` de un Área
- **WHEN** se intenta vincularla a la carpeta `R` de la misma Área
- **THEN** HTTP 409 y la carpeta `R` sigue sin vincular y sin identidad de Drive
- _Verificación pytest:_ `test_linking_a_drive_folder_already_linked_elsewhere_is_a_conflict_not_a_500`
  (`test_areas_write_surface.py`)

#### Scenario: el handler dedicado fija la forma del problem

- **GIVEN** un `DriveFolderAlreadyLinkedError` con Área y sensibilidad
- **WHEN** llega a los handlers registrados por `register_exception_handlers`
- **THEN** 409 con el `type` propio, el `detail` fijo, y exactamente los miembros RFC 7807 más
  `linked_area_name` y `linked_sensitivity`
- _Verificación pytest:_ `test_drive_folder_already_linked_error_maps_to_409_naming_the_area_and_sensitivity`
  (`test_rfc7807_handlers.py`)

#### Scenario: sin la otra carpeta, los miembros van ausentes

- **GIVEN** un `DriveFolderAlreadyLinkedError` sin Área ni sensibilidad (la carrera)
- **WHEN** llega a los handlers
- **THEN** 409 con el mismo `type` y `detail`, y sin `linked_area_name` ni `linked_sensitivity`
- _Verificación pytest:_ `test_drive_folder_already_linked_error_without_a_place_omits_the_extension_members`
  (`test_rfc7807_handlers.py`)

#### Scenario: el modal muestra dónde está vinculada, no "Intentá de nuevo"

- **GIVEN** el detalle de un Área y el 409 con `type` propio, `Ventas` y `confidencial`
- **WHEN** el Admin envía el modal "Vincular carpeta"
- **THEN** la alerta dice "Esa carpeta de Drive ya está vinculada a Ventas — Confidencial. Una
  carpeta de Drive solo puede estar vinculada una vez: usá otra carpeta." y no dice "Intentá de nuevo"
- _Verificación vitest:_ `test_area_detail_link_folder_duplicate_names_where_the_drive_folder_is_linked`
  (`AreaDetail.test.tsx`)

#### Scenario: el mapeo es por type, no por detail ni por status

- **GIVEN** un error con el `detail` exacto pero sin el `type`, y un 409 con `type: about:blank`
- **WHEN** se arma el texto
- **THEN** los dos caen en el texto genérico
- _Verificación vitest:_ `test_folder_link_error_maps_by_type_not_by_detail` (`folderLinkErrors.test.ts`)
- _Verificación vitest:_ `test_folder_link_error_maps_by_type_not_by_status` (`folderLinkErrors.test.ts`)

#### Scenario: sin la otra carpeta, la UI dice la causa sin nombrarla

- **GIVEN** el 409 con `type` propio y sin miembros de extensión
- **WHEN** se arma el texto
- **THEN** "Esa carpeta de Drive ya está vinculada a otra carpeta de la organización. …"
- _Verificación vitest:_ `test_folder_link_error_without_the_place_says_the_cause_without_naming_it`
  (`folderLinkErrors.test.ts`)
