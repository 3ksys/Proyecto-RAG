# Delta: api-endpoints

> **Change:** `inventario-documentos-por-cliente` (diseño D16). Ruta nueva
> `GET /sources/{source_id}/download` con una **sexta** factory de autorización,
> `require_content_reader()`. El contrato de la ruta lo norma `source-download`; acá se ajusta el
> inventario de factories y se declara que la ruta NO pertenece a la superficie de Gestión de fuentes
> (`la-superficie-de-fuentes-y-de-bitacora-exige-el-sujeto-admin`, cuyo guard reconoce el prefijo
> `/collections/{collection_id}/sources` y no alcanza a `/sources/...`).

## MODIFIED Requirements

### Requirement: require-org-para-endpoints-de-alcance-organizacion

MUST existir `require_org(permission: str)`, que autoriza contra el grant de alcance `org` del
llamante y MUST NOT resolver ni exigir un identificador de colección.

Todo endpoint protegido MUST llevar una decisión de autorización de una de las **seis** factories
—`require()`, `require_org()`, `require_admin_subject()`, `require_scope()`,
`require_admin_subject_many()` y `require_content_reader()`—, salvo las rutas razonadas en
`_NO_AUTHORIZATION_DECISION`. Ninguna es obligatoria por sí sola; lo prohibido es un endpoint
protegido que no use **ninguna**. El guardián MUST reconocer las seis, cada una por su propio prefijo
de nombre, de modo que `require_admin_subject_many` no se confunda con `require_admin_subject`. El piso
de sanidad del guardián de colección obligatoria (rutas con `require()` o `require_admin_subject()`)
MUST bajar a `>= 7`, porque la bitácora deja `require_admin_subject()`. `require_content_reader()` no
exige `collection_id` (la colección sale de la fila autorizada), así que sus rutas MUST NOT contar
para ese guardián.

(Previously, `inventario-documentos-por-cliente`: eran **cinco** factories, sin
`require_content_reader()`.)

(Previously: *"Todo endpoint protegido de este cambio MUST usar `require()` **o** `require_org()`; el
guardián existente se generaliza a ese invariante y su piso de sanidad (`>= 4`) sube"*. El vocabulario
real ya eran cuatro factories (`_is_protected`) y el piso era `>= 8`; este cambio agrega la quinta.)

> Este requirement sobrevive casi intacto y es **el precedente que `general-query-scope` cita**:
> `require_org()` ya es la forma de autorizar un endpoint sin colección en scope. El retiro del
> enum solo cambia el sujeto del ejemplo.

#### Scenario: require_org autoriza sin mirar el identificador de colección

- **GIVEN** un usuario cuyo sujeto es Admin y tiene concedido el permiso de administración que la operación exige
- **WHEN** se invoca `require_org(...)`
- **THEN** retorna la identidad sin exigir un identificador de colección en ningún lado de la request
- _Verificación pytest:_ `test_require_org_authorizes_without_project_id` — test EXISTENTE, **a reapuntar** (conservar el nombre es aceptable solo si se renombra junto con la columna; si el nombre se conserva, MUST actualizarse su cuerpo)

#### Scenario: el guardián acepta require_org como decisión de autorización válida

- **GIVEN** un endpoint protegido que usa `require_org()` en vez de `require()`
- **WHEN** corre el guardián generalizado
- **THEN** no lo marca como bypass, y sigue exigiendo scope resuelto en los que usan `require()`
- _Verificación pytest:_ `test_guard_accepts_require_org_as_valid_authorization_decision` — test EXISTENTE, sin cambios

#### Scenario: el guardián reconoce la quinta factory

- **GIVEN** la app de producción con la bitácora gateada por `require_admin_subject_many()`
- **WHEN** corre el guardián de "toda ruta lleva una decisión de autorización"
- **THEN** pasa; y sin la quinta factory en el reconocimiento, la reporta
- _Verificación pytest:_ `test_every_route_carries_an_authorization_decision` — test EXISTENTE, cambia (es la primera señal RED del cambio)

#### Scenario: el guardián reconoce la sexta factory

- **GIVEN** la app de producción con `GET /sources/{source_id}/download` gateada por `require_content_reader()`
- **WHEN** corre el guardián de "toda ruta lleva una decisión de autorización"
- **THEN** pasa; y sin `require_content_reader` en el reconocimiento, reporta esa ruta
- _Verificación pytest:_ `test_every_route_carries_an_authorization_decision` — test EXISTENTE, **cambia** (reconoce la sexta factory)

#### Scenario: el piso del guardián de colección obligatoria es siete

- **GIVEN** la app de producción
- **WHEN** corre el guardián de `collection_id` obligatorio
- **THEN** encuentra al menos siete rutas con `require()` o `require_admin_subject()`, y ninguna sin `collection_id` requerido
- _Verificación pytest:_ `test_no_protected_endpoint_allows_optional_project_id` — test EXISTENTE, cambia (`>= 8` → `>= 7`)

## ADDED Requirements

### Requirement: get-sources-download-esta-fuera-de-la-superficie-de-gestion-de-fuentes

`GET /sources/{source_id}/download` MUST autorizar con `require_content_reader()` y MUST NOT exigir el
sujeto Admin: la descarga es lectura de contenido para cualquier usuario autorizado a ver la fuente
(decisión de producto 5), no gestión de fuentes. Su contrato completo (autorización, 404 único,
cabeceras, auditoría, límite de tasa) es `source-download`. La ruta MUST NOT registrarse bajo
`/collections/{collection_id}/sources`: hacerlo la metería en el guard del sujeto Admin y además
distinguiría 403 (colección no concedida) de 404 (fuente inexistente), lo que reintroduce el oráculo
que `source-download §toda-denegacion-es-el-mismo-404` prohíbe.

#### Scenario: un Miembro con grant descarga; el guard del sujeto Admin no ve la ruta

- **GIVEN** un sujeto Área+Nivel con la colección de la fuente en su conjunto resuelto y sin ser Admin
- **WHEN** pide `GET /sources/{source_id}/download`, y por separado corre el guard de la superficie de fuentes
- **THEN** la descarga responde 200, y el guard no incluye la ruta entre las que exigen el sujeto Admin
- _Verificación pytest (integración):_ `test_a_member_with_the_grant_downloads_outside_the_admin_sources_surface` — **a crear**

#### Scenario: la ruta usa require_content_reader

- **GIVEN** la app de producción
- **WHEN** se inspecciona la dependencia de autorización de `GET /sources/{source_id}/download`
- **THEN** es `require_content_reader()` y no `require()`, `require_admin_subject()` ni `require_scope()`
- _Verificación pytest (unit):_ `test_source_download_route_is_gated_by_require_content_reader` — **a crear**
