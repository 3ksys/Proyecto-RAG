# Spec: api-endpoints

> **Producido al archivar.** Esta spec es el resultado del merge de los deltas de tres cambios,
> aplicados en este orden (no negociable):
>
> ```
> bloque-3-api-ingesta  →  web-source-upload-and-delete  →  sources-debt-paydown
> ```
>
> Los tres deltas son **puramente aditivos** (`ADDED`) para esta capability: no hay bloques
> `MODIFIED` ni `REMOVED`, por lo que no hubo ninguna resolución destructiva. El texto de cada
> requirement se transcribe **verbatim** desde su delta de origen, incluidos los blockquotes de
> reconciliación y todas las líneas `_Verificación pytest:_`.
>
> **Cuarto change, agregado al archivar 2026-08-22 — este ya NO es puramente aditivo:**
> `query-project-existence-check` aportó un bloque `MODIFIED` sobre `post-query` (fix W8 — 403 para
> `project_id` fantasma, ANTES de invocar retrieval/generación). El delta llegó completo y sin
> degradación: los 8 scenarios pre-existentes se conservan + 1 nuevo (9 total). Ver fila 3 del mapa
> de abajo y la sección `RESTAURADO AL ARCHIVAR` para el detalle de esta única excepción a "nada
> restaurado".
>
> Los deltas de `bloque-3-api-ingesta` están redactados en español; los de agosto
> (`web-source-upload-and-delete`, `sources-debt-paydown`) en inglés. Se preserva el idioma
> original de cada uno — no se traduce nada al mergear.
>
> **Convención de encabezados:** una spec principal no es un delta, así que la distinción
> `ADDED` / `MODIFIED` deja de tener sentido una vez mergeado — todo requirement que sobrevive es
> simplemente un requirement. Los encabezados `## ADDED Requirements` de los deltas se renombran por
> lo tanto a un único **`## Requirements`**, y no se arrastra ningún `## MODIFIED Requirements`. El
> origen de cada requirement queda registrado en el mapa de procedencia de abajo.
>
> **Modificado por `areas-niveles-proyectos-mvp1`** (carril Grande, archivado el 2026-09-07). **Renombro 1**: `post-users-crea-usuario-pending-con-rol` -> `post-users-crea-usuario-pending-con-area-y-nivel-o-admin`. **Modifico 6**: `post-query`, `delete-source-action-delete-tier`, `require-org-para-endpoints-de-alcance-organizacion`, `get-users-gestion-de-org-admin`, `get-users-directory-solo-autenticado-sin-datos-sensibles`, `post-users-crea-usuario-pending-con-area-y-nivel-o-admin`. **Agrego 15**: `patch-users-asigna-el-sujeto-de-un-usuario-existente`, `get-areas-catalogo-asignable-con-niveles-y-subareas`, `post-areas-crea-area-con-tres-carpetas-y-tres-niveles`, `patch-areas-edita-el-nombre`, `patch-level-alias-edita-unicamente-el-alias`, `delete-areas-rechaza-si-el-area-esta-en-uso`, `subareas-crud-sin-impacto-de-acceso`, `put-carpetas-vincula-o-cambia-el-link-de-drive`, `put-content-access-otorga-o-revoca-una-celda-de-un-nivel`, `put-content-access-del-admin-otorga-o-revoca-una-celda`, `put-platform-permissions-de-un-nivel`, `put-admin-permissions-globales-al-rol`, `get-configuracion-de-un-nivel`, `get-detalle-de-area`, `get-permisos-de-administracion`.
> Delta de origen: `openspec/changes/archive/2026-09-07-areas-niveles-proyectos-mvp1/specs/api-endpoints/spec.md`. Evidencia completa,
> alcance del review y trabajo abierto en `sdd/areas-niveles-proyectos-mvp1/archive-report` (Engram).
>
> **Modificado por `areas-eliminar-y-ordenar`** (carril Medio, archivado el 2026-09-26). **Modifico 1**: `delete-areas-rechaza-si-el-area-esta-en-uso`.
> Delta de origen: `openspec/changes/archive/2026-09-26-areas-eliminar-y-ordenar/specs/api-endpoints/spec.md`. Evidencia y deudas
> declaradas en `sdd/areas-eliminar-y-ordenar/archive-report` (Engram).
>
> **Modificado por `usuarios-invitacion-y-borrado`** (carril Grande, UAT-54779 parte U-02b y P-11, archivado el 2026-10-23). **Agregó 5**: `los-errores-de-gestion-de-usuarios-llevan-un-code-cerrado`, `delete-users-elimina-solo-un-usuario-pending`, `put-users-deactivation-desactiva-y-reactiva`, `post-users-invitation-reenvia-la-invitacion-de-un-pending`, `las-acciones-de-ciclo-de-vida-se-auditan-solo-con-ids`. **Modificó 2**: `get-users-gestion-de-org-admin` (estado de invitación por usuario e `invitations_enabled`), `post-users-crea-usuario-pending-con-area-y-nivel-o-admin` (dominio del email antes del duplicado e `invitation.status` en el 201).
> Delta de origen: `openspec/changes/archive/2026-10-23-usuarios-invitacion-y-borrado/specs/api-endpoints/spec.md`. Evidencia, review (4R, espejo `openspec/changes/archive/2026-10-23-usuarios-invitacion-y-borrado/reviews/ledger.md`, sin receipt nativo) y trabajo abierto en `sdd/usuarios-invitacion-y-borrado/archive-report` (Engram).
> Bloques copiados enteros del delta; sin ajustes de archivado (las marcas "a crear" se conservan como en el delta: los tests existen y el verify los corrió).
>
> **Modificado por `reintentar-fuentes-fallidas`** (carril Medio, archivado el 2026-11-17). **Agregó 1**: `post-retry-reencola-una-fuente-fallida-reintentable`. **Modificó 1**: `la-superficie-de-fuentes-y-de-bitacora-exige-el-sujeto-admin` (la tabla y el guard suman `POST /collections/{collection_id}/sources/{source_id}/retry`: siete rutas).
> Delta de origen: `openspec/changes/archive/2026-11-17-reintentar-fuentes-fallidas/specs/api-endpoints/spec.md`. Evidencia (suite completa en CI, pipelines 12804 y 12806) en `sdd/reintentar-fuentes-fallidas/archive-report` (Engram).
> Bloques copiados enteros del delta; ajuste de archivado: las marcas "a crear" se reemplazaron por la ubicación del test, que existe.
>
> **Modificado por `edit-user-display-name`** (carril Medio, OpenProject #55744, archivado el 2026-12-02). **Agregó 1**: `put-users-display-name-edita-el-nombre-de-un-usuario` (entre `post-users-invitation-reenvia-la-invitacion-de-un-pending` y `las-acciones-de-ciclo-de-vida-se-auditan-solo-con-ids`). **Modificó 2**: `post-users-crea-usuario-pending-con-area-y-nivel-o-admin` (tope de 200 caracteres para el `display_name` derivado, +1 escenario) y `las-acciones-de-ciclo-de-vida-se-auditan-solo-con-ids` (acción `renamed`, +2 escenarios).
> Delta de origen: `openspec/changes/archive/2026-12-02-edit-user-display-name/specs/api-endpoints/spec.md`. Evidencia en `sdd/edit-user-display-name/apply-progress` (Engram) y `sdd/edit-user-display-name/archive-report`.
> Bloques copiados enteros del delta; ajuste de archivado: las marcas "a crear" de los escenarios nuevos se quitaron (la ubicación del test ya estaba citada y el test existe); las marcas "a crear" previas de `post-users-crea-usuario-pending-con-area-y-nivel-o-admin` se conservan como estaban.

---

## Procedencia

| Cambio | Rol en la cadena | Trazabilidad | Requirements aportados |
|---|---|---|---|
| `bloque-3-api-ingesta` | base | §What Changes §2; §Decisiones G6 | 6 (`ADDED`) |
| `web-source-upload-and-delete` | 2.º | PRD §4.1, §4.2 step 2, §11.3 | 5 (`ADDED`) |
| `sources-debt-paydown` | 3.º | `design.md` — D7, D8 | 1 (`ADDED`) |
| | | **Total** | **12 requirements** |

### Mapa requirement → origen

| # | Requirement | Aportado por | Origen (`file:line`) |
|---|---|---|---|
| 1 | `dependency-require-action` | `bloque-3-api-ingesta` | `openspec/changes/bloque-3-api-ingesta/specs/api-endpoints/spec.md:32` |
| 2 | `post-collections-sources` (renombrado desde `post-projects-sources` por `adr-040-rename-restante`) | `bloque-3-api-ingesta` | `.../bloque-3-api-ingesta/specs/api-endpoints/spec.md:68` |
| 3 | `post-query` | `bloque-3-api-ingesta` → `MODIFIED` por `query-project-existence-check` | `.../bloque-3-api-ingesta/specs/api-endpoints/spec.md:106` → `openspec/changes/query-project-existence-check/specs/api-endpoints/spec.md:25` (403 para `project_id` fantasma; 8 scenarios base conservados + 1 nuevo, 9 total) |
| 4 | `post-documents-generate` | `bloque-3-api-ingesta` | `.../bloque-3-api-ingesta/specs/api-endpoints/spec.md:130` |
| 5 | `post-validate-test-case` | `bloque-3-api-ingesta` | `.../bloque-3-api-ingesta/specs/api-endpoints/spec.md:152` |
| 6 | `coleccion-invisible-retorna-403` (renombrado desde `proyecto-invisible-retorna-403` por `adr-040-rename-restante`) | `bloque-3-api-ingesta` | `.../bloque-3-api-ingesta/specs/api-endpoints/spec.md:176` |
| 7 | `multipart-upload-manual-source` | `web-source-upload-and-delete` | `.../web-source-upload-and-delete/specs/api-endpoints/spec.md:13` |
| 8 | `uploaded-filename-sanitization` | `web-source-upload-and-delete` | `.../web-source-upload-and-delete/specs/api-endpoints/spec.md:61` |
| 9 | `delete-source-action-delete-tier` | `web-source-upload-and-delete` | `.../web-source-upload-and-delete/specs/api-endpoints/spec.md:79` |
| 10 | `supported-formats-endpoint` | `web-source-upload-and-delete` | `.../web-source-upload-and-delete/specs/api-endpoints/spec.md:115` |
| 11 | `list-sources-response-exposes-id` | `web-source-upload-and-delete` | `.../web-source-upload-and-delete/specs/api-endpoints/spec.md:133` |
| 12 | `list-sources-response-exposes-failure-code` | `sources-debt-paydown` | `.../sources-debt-paydown/specs/api-endpoints/spec.md:12` |

### Metadatos heredados de `bloque-3-api-ingesta`

> Esta tabla registra el estado al cierre de su ciclo (`bloque-3-api-ingesta`). El contrato vigente vive en los requirements de abajo.

| Campo | Valor |
|-------|-------|
| Capability | `api-endpoints` |
| Change | `bloque-3-api-ingesta` |
| Tarea roadmap | B3.2 |
| Trazabilidad proposal | §What Changes §2 "Endpoints (contrato, sin lógica pesada)"; §Decisiones G6 (dependency de autorización parametrizada por acción) |
| Decisiones resueltas | G6: dependency `require(Action)` combina `get_current_claims` + `RbacService.authorize`; fail-closed (cualquier fallo → 401/403); matriz acción↔endpoint: `POST /sources`=WRITE, `POST /query`=READ, `POST /documents/generate`=WRITE, `POST /validate/test-case`=WRITE; `project_id` del path/body según endpoint |
| ADR relacionados | ADR-001 (FastAPI), ADR-002 (defensa en profundidad) |
| Archivos afectados | `apps/backend/src/mobeats_kb/api/routers/` (nuevo), `apps/backend/src/mobeats_kb/api/schemas/` (nuevo) |
| Depende de | B3.0 (gate GUC), B3.1 (RFC 7807), B2 (RbacService, get_current_claims) |
| Habilita | B3.4 (sources encola job), B5 (lógica RAG/generación cableada), B6 (frontend consume la API) |
| Modo testing | **Strict TDD — pytest** — `uv run pytest apps/backend/tests/unit/test_rbac_endpoints.py apps/backend/tests/integration/test_api_endpoints.py -v --tb=short` |

### Metadatos heredados de `web-source-upload-and-delete`

| Field | Value |
|---|---|
| Capability | `api-endpoints` |
| Base spec | `openspec/changes/bloque-3-api-ingesta/specs/api-endpoints/spec.md` |
| Change | `web-source-upload-and-delete` |
| Design ref | `design.md` (revision 2) — D3, D4, D5, D6, D7, D10, D12, D13 |
| PRD traceability | §4.1, §4.2 step 2, §11.3 |

### Metadatos heredados de `sources-debt-paydown`

| Field | Value |
|---|---|
| Capability | `api-endpoints` |
| Base spec | `openspec/changes/web-source-upload-and-delete/specs/api-endpoints/spec.md` |
| Change | `sources-debt-paydown` |
| Design ref | `design.md` — D7, D8 |

---

## Nota de testing (Strict TDD) — heredada de `bloque-3-api-ingesta`

Tests en dos capas:
- **Unit tests** (`test_rbac_endpoints.py`): verifican la lógica de `require(permission)` con mocks de `RbacService` y `Claims` — sin HTTP, solo la dependency.
- **Integration tests** (`test_api_endpoints.py`): TestClient con JWT real (fixture de B2) + app completa; verifican que los 4 endpoints responden el contrato correcto y que RBAC opera en el path HTTP real.

El test MUST escribirse ANTES de crear el router. El test de `POST /projects/{id}/sources` sin auth MUST fallar (RED) porque el endpoint no existe aún; luego el router lo hace pasar (GREEN).

Runner: `uv run pytest apps/backend/tests/ -k "endpoint" -v --tb=short`

---

## Requirements

### Requirement: dependency-require-action

MUST existir una dependency de autorización parametrizada `require(permission: str | None = None)` (`api/dependencies/rbac.py::require`) que:
1. Extrae los `Claims` via `Depends(get_current_claims)`.
2. Extrae `project_id` del path o body de la request.
3. Resuelve la autorización contra el `AccessProfile` del sujeto: pertenencia de la colección al conjunto resuelto y, cuando se pasó un permiso nombrado, tenencia de ese permiso. **Nunca** lee `claims.roles` — lo prohíbe un guard AST (`tests/unit/test_claims_are_not_an_authorization_input.py:95`).
4. Si autorizado: retorna los `Claims` al handler.
5. Si no autenticado: propaga `AuthError` → 401.
6. Si no autorizado: propaga `ForbiddenError` → 403.

**`project_id is None` MUST lanzar `ForbiddenError` incondicionalmente (Previamente: un
`project_id` ausente hacía que `require()` devolviera los claims sin autorizar — fail-open
alcanzable en teoría, cerrado hoy solo por el guardián de endpoints). Esta rama era inalcanzable
antes de este cambio, así que cerrarla no altera el comportamiento de ningún endpoint existente.**

La dependency MUST ser fail-closed: cualquier excepción interna también resulta en 401 (nunca 200
por defecto).

> **Nota del archivado de `admin-acceso-completo-y-shell` (2026-09-23).** Los escenarios de abajo
> usan `gestionar_fuentes_propias` sólo como **ejemplo** de permiso nombrado y verifican la
> dependency en aislamiento. Hoy `require()` **no tiene llamadores de producción** —la superficie
> de fuentes pasó a `require_admin_subject()` y la de bitácora a su variante de conjunto,
> `require_admin_subject_many()` (`la-superficie-de-fuentes-y-de-bitacora-exige-el-sujeto-admin`)— y esa clave está **reservada
> sin efecto** (`level-access-grants §cinco-permisos-de-plataforma-por-area-mas-nivel`).

#### Scenario: dependency `require("permiso")` con el permiso concedido retorna claims

- **GIVEN** un sujeto con `gestionar_fuentes_propias` concedido y `proj-1` en su conjunto resuelto
- **WHEN** se invoca `require("gestionar_fuentes_propias")` con esos claims
- **THEN** la dependency retorna los `Claims` sin lanzar excepción
- _Verificación pytest:_ `test_require_write_with_sufficient_role_returns_claims`

#### Scenario: dependency `require("permiso")` sin ese permiso lanza ForbiddenError

- **GIVEN** un sujeto cuyo conjunto resuelto contiene `proj-1` pero **sin** el permiso nombrado que la operación exige
- **WHEN** se invoca `require("gestionar_fuentes_propias")` para `proj-1`
- **THEN** se lanza `ForbiddenError`
- _Verificación pytest:_ `test_require_passes_the_named_permission_through`
  (`tests/unit/test_require_dependency.py`) para la mitad de la dependency — que `require(P)`
  entrega `P` a `RbacService.authorize` y no lo descarta — y
  `test_collection_in_set_without_permission_is_forbidden`
  (`tests/unit/test_rbac_service.py`) para la decisión en sí, contra el servicio real.
  (Previously: citaba `test_require_write_viewer_role_raises_403`, renombrado a
  `test_require_renders_a_service_refusal_as_problem_json_403` porque **no verificaba este
  escenario**: el 403 lo producía un `MagicMock(spec=RbacService)` con `side_effect` puesto por
  el propio test, así que quedaba verde con el gate, sin el gate y con cualquier otro. Lo que
  ese test sí prueba — el renderizado RFC 7807 de una negativa — conserva su nombre nuevo.)

#### Scenario: dependency require sin Claims lanza AuthError

- **GIVEN** una request sin header `Authorization`
- **WHEN** `get_current_claims` no puede extraer un token
- **THEN** se lanza `AuthError`
- _Verificación pytest:_ `test_require_no_auth_header_returns_401`

#### Scenario: require con project_id ausente rechaza incondicionalmente

- **GIVEN** un `project_id` que resuelve a `None` (path ausente y sin campo requerido en el body)
- **WHEN** se invoca `require()` **sin permiso nombrado**
- **THEN** se lanza `ForbiddenError`, nunca los claims sin autorizar
- _Verificación pytest:_ `test_require_with_collection_id_none_raises_forbidden_unconditionally`

---

### Requirement: post-collections-sources

(Renamed from `post-projects-sources` — ADR-040 rename-restante, task 3.5. Reason and migration:
see `openspec/changes/adr-040-rename-restante/specs/api-endpoints/spec.md`.)

`POST /collections/{collection_id}/sources` MUST validar el payload (nombre, `config`), autorizar con
el control de **sujeto Admin** (`la-superficie-de-fuentes-y-de-bitacora-exige-el-sujeto-admin`),
persistir la `Source`, encolar el job de ingesta, y retornar HTTP 201 con
`{"source_id": "...", "job_id": "...", "status": "queued"}`. El endpoint es el **entregable central
de B3**.
(Previously: autorizaba con `require("gestionar_fuentes_propias")` (`api/routers/sources.py:148`),
un permiso de plataforma que el Admin nunca ejerce; previamente `Action.WRITE`.)

> **Reconciliado con design §2.1 (B3.2):** el código devuelve **201** (no 202) con `{source_id, job_id, status}` (no `status_url`). El planning original decía 202/status_url; la decisión-gate G materializada en el design fija 201/status. La persistencia real de la `Source` y el encolado real se cablean en Fase 6 (cola) y Fase 9/10 (tabla); en B3.2 el endpoint fija el contrato con `QueuePort` (stub) inyectado.

#### Scenario: POST /collections/{id}/sources con payload válido retorna 201

- **GIVEN** un JWT válido del **sujeto Admin** con `proj-1` en su conjunto resuelto
- **AND** body `{"name": "Test Doc", "config": {...}}`
- **WHEN** se hace `POST /collections/proj-1/sources`
- **THEN** la response es HTTP 201
- **AND** el body contiene `source_id` (UUID), `job_id` (str), `status` (str)
- _Verificación pytest:_ `test_post_sources_admin_returns_201` (`tests/integration/test_api_endpoints.py`) —
  **renombrado** desde `test_post_sources_analyst_returns_201`, que con este cambio cambia de conducta:
  su sujeto no es Admin y pasa a recibir 403. Assert `status_code == 201`; assert `"source_id" in body`.

#### Scenario: POST /collections/{id}/sources sin auth retorna 401

- **GIVEN** una request sin header `Authorization`
- **WHEN** se hace `POST /collections/proj-1/sources`
- **THEN** la response es HTTP 401 en formato `application/problem+json`
- _Verificación pytest:_ `test_post_sources_no_auth_returns_401`

#### Scenario: POST /collections/{id}/sources con un sujeto que no es Admin retorna 403

- **GIVEN** un JWT de un sujeto Área+Nivel con `proj-1` en su conjunto resuelto y
  `gestionar_fuentes_propias` concedido
- **WHEN** se hace `POST /collections/proj-1/sources`
- **THEN** la response es HTTP 403 en formato `application/problem+json`
- _Verificación pytest:_ `test_post_sources_viewer_returns_403` — **EXISTENTE**; sigue en 403, y
  MUST declarar un sujeto **con** el permiso concedido, o no distingue el gate nuevo del viejo
  (Previously: el GIVEN era *"un JWT con rol `viewer` en `proj-1`"*.)

#### Scenario: POST /collections/{id}/sources con config inválida retorna 422

- **GIVEN** un JWT del sujeto Admin y body con `config` inválido para el `source_type` (ver spec `source-config-schema`)
- **WHEN** se hace el POST
- **THEN** la response es HTTP 422 en formato `application/problem+json`
- _Verificación pytest:_ `test_post_sources_invalid_config_returns_422` — **EXISTENTE**; MUST usar
  el sujeto Admin, o el 403 llega antes que la validación
  (Previously: el GIVEN era *"un JWT con rol `analyst`"*.)

---

### Requirement: post-query

`POST /query` MUST validar el payload (`question`, el **alcance declarado** —`scope_kind:
"general" | "selection"` y, para una selección, `entries: [{area_id, sensitivities}]` con
`sensitivities` nulo para un área completa (`query-scope-selection
§el-alcance-es-general-o-una-seleccion-de-entradas-por-area`)—, `top_k`, y `conversation_id`
**opcional**), autorizar con `require_scope()` **sin permiso nombrado**, y retornar HTTP 200 con
`QueryResponse`. `scope_kind: "area"` MUST responder 403: un cliente viejo falla de forma visible en
el primer turno hasta recargar (`design.md` D2, costo declarado).

**El eje de autorización de este endpoint deja de ser un identificador de colección escalar.** El
payload MUST NOT transportar `project_id`, y el endpoint MUST NOT tomar ninguna decisión de
autorización ni de filtrado de retrieval a partir de un identificador de colección del body. El
conjunto de colecciones sobre el que se recupera lo devuelve `require_scope()` en el
`AuthorizedScope` para una consulta nueva, o la re-autorización del alcance persistido para una
repregunta; el handler MUST NOT rearmarlo por su cuenta. La secuencia normativa completa es de
`query-answering`, requirement `router-composition-root-set-tenant-guc-antes-de-retrieval`; este
requirement fija el **contrato HTTP**, no el orden interno.

**Entrada.** `conversation_id` MUST ser opcional y, cuando viene, MUST ser un UUID válido; un valor
mal formado MUST responder 422 en `application/problem+json`. Ausente ⇒ la conversación **nace con
esta pregunta** y con el alcance declarado, y el endpoint devuelve su id (D2: **no hay
`POST /conversations`**, para no elegir entre un endpoint de escritura que dejaría a un sujeto de
sólo lectura sin conversaciones y un segundo endpoint READ-que-escribe, y para no producir
conversaciones fantasma sin turnos). Presente ⇒ el turno se agrega a esa conversación con su alcance
**persistido**, y un alcance de forma legal en el body MUST ignorarse (uno de forma ilegal sigue
siendo 403)
(`query-scope-selection §la-seleccion-persistida-manda-en-cada-repregunta`). Un `conversation_id`
invisible bajo RLS —de otro dueño o inexistente— MUST responder **404, no 403** (ver
`conversacion-invisible-por-rls-responde-404-no-403` en `conversation-endpoints`).

**Una selección inicial con cualquier entrada fuera del mapa de acceso resuelto MUST responder 403**,
entera, en `application/problem+json`, **ANTES de invocar retrieval o generación**
(`query-scope-selection §la-seleccion-inicial-se-autoriza-entera-o-se-rechaza-con-403`). Esto cubre
en un solo mecanismo los dos casos que antes eran distintos: el área **ajena** (existe, pero el
sujeto no tiene grants) y el área **fantasma** (no es fila de `areas`). Los dos son 403 y son
indistinguibles desde afuera, preservando la propiedad de **no-oráculo** que las cláusulas retiradas
ya argumentaban: una respuesta distinguible convertiría al endpoint en un oráculo de existencia sobre
áreas y colecciones.

**Quién lo rechaza, y en qué punto.** Para una consulta nueva lo rechaza `require_scope()` en el
**paso 1** de la secuencia. Por ser una dependencia de FastAPI corre **antes de que el handler abra
la sesión y la transacción** — o sea **más temprano** que el chequeo retirado, que corría dentro de
`session.begin()`. La clase de defecto se cierra **por derivación, no por chequeo posterior**:
`AccessProfile` se resuelve contra la base en cada request, así que un id que no es fila **no puede
entrar** al conjunto autorizado. El `SELECT 1` existía porque el eje viejo venía de
`claims.project_ids` —un valor del **token**, que puede nombrar una fila borrada—; con el conjunto
derivado no queda un valor de token que verificar. Para una repregunta, el alcance persistido se
re-autoriza después de resolver la conversación y antes del retrieval; sin ninguna parte disponible
responde **403 con el `type` propio de revocación de alcance**
(`query-scope-selection §revocacion-entre-turnos-degrada-y-avisa`), distinguible del 403 genérico.

**La guarda de costo se preserva, no sólo se reemplaza.** El control retirado no era sólo de
autorización: verificaba que un alcance inalcanzable **no cuesta ni una búsqueda ni un token de
generación**. Esa propiedad MUST seguir verificada, en la consulta nueva y en la repregunta, y tiene
escenario propio abajo, con el test **reapuntado y no borrado**.

**`ausente` y `vacío` MUST NOT colapsarse.** Un área concedida cuyo conjunto resuelto de colecciones
es vacío es un alcance **legítimo**: responde 200 con 0 chunks, nunca 403 (ver
`general-query-scope`). Sólo el área **ausente del mapa resuelto** es 403.

**Salida.** `QueryResponse` MUST agregar `conversation_id` y `message_id`, los dos UUID en formato
string generados por el servidor, y `scope_notice: {unavailable_folder_count,
unavailable_area_count} | null`, no persistido. MUST seguir emitiendo
`answer`, `sources`, `status`, `usage` y **los dos** campos de confianza: `confidence` **y**
`retrieval_agreement`. `confidence` está deprecado pero **no se puede dejar de emitir** —
`api/schemas/query.py` documenta la cadena de fallo exacta (el campo ausente llega como `undefined` a
una pestaña ya abierta, la guarda `confidence !== null` es verdadera y `confidence.toFixed(2)`
revienta) y `apps/frontend/tests/unit/ChatPanel.test.tsx` la fija.

**El endpoint MUST seguir siendo de lectura de contenido aunque escriba (D3), y eso es una decisión
declarada, no una omisión.** La fila que se escribe es el turno propio de quien pregunta: un efecto
colateral de una acción que ya está autorizado a ejecutar. Exigir un **permiso nombrado de
escritura** le negaría a un sujeto que sólo puede leer la posibilidad de consultar, una regresión real
de producto fijada por escenario en `query-answering`. La frontera real de la escritura la impone RLS
por `owner_user_id`, no el código de aplicación. `require_scope()` MUST NOT recibir un permiso
nombrado. MUST evaluarse como decisión por la lente de review.

(Previously: el payload declaraba `scope_kind` y, cuando `scope_kind = 'area'`, `area_id` —un único
área—; ese scope se autorizaba en el paso 1 también con `conversation_id`; y la respuesta no traía
aviso de degradación. Antes: el payload incluía `project_id` y el endpoint autorizaba con
`require(Action.READ)`; un `project_id` fuera de `claims.project_ids` respondía 403 por
`coleccion-invisible-retorna-403`, y un `project_id` presente en `claims.project_ids` **pero ausente
como fila real en `projects`** respondía 403 por un `SELECT 1 FROM projects` que se retiró.)

> **Reconciliado con design §2.1 (B3.2) — nota histórica, se conserva:** campo `question` (no
> `query_text`); respuesta con `status: "not_implemented_until_b5"` (no `job_id: null`). El status
> explícito le dio a B6 una forma estable contra la cual desarrollar.
>
> **Reconciliación con el árbol vigente:** la forma stub de B3 ya **no** es lo que el endpoint
> responde — `query-answering` la reemplazó por completo (`stub-not-implemented-reemplazado`,
> `contrato-completo-post-query-json-schema`) y el handler real devuelve `status: "ok"`.
> `not_implemented_until_b5` sobrevive únicamente como **default del modelo Pydantic**, nunca como
> respuesta del endpoint.

(Previamente: la columna se llamaba `owner_sub` y el GUC `app.current_user_sub`. El reset total de
datos de D1 hace el rename gratuito ahora: sin backfill y sin migracion de datos previos. La
conducta que este requirement fija no cambia; cambia el nombre de la columna y del GUC que nombra.)

#### Scenario: POST /query con un sujeto de sólo lectura retorna 200 con el contrato ampliado

- **GIVEN** un JWT de un sujeto con acceso de contenido y sin ningún permiso de escritura
- **AND** un body con `question` y la selección `[A:toda]` con `A` concedida, sin `conversation_id`
- **WHEN** se hace `POST /query`
- **THEN** la response es HTTP 200 con `status: "ok"`
- **AND** el body contiene `answer`, `sources`, `confidence`, `retrieval_agreement`,
  `conversation_id`, `message_id` y `scope_notice: null`
- **AND** `conversation_id` y `message_id` son UUID en formato string
- _Verificación pytest:_ `test_post_query_returns_200_with_conversation_and_message_ids` — test
  EXISTENTE, **cuerpo modificado** (el body declara una selección); el nombre se conserva porque la
  propiedad que asevera no cambió

#### Scenario: POST /query sin auth retorna 401

- **GIVEN** una request sin token
- **WHEN** se hace `POST /query`
- **THEN** la response es HTTP 401 problem+json
- _Verificación pytest (existente, sin renombrar):_ `test_post_query_no_auth_returns_401`

#### Scenario: POST /query sin conversation_id crea la conversación y devuelve su id

- **GIVEN** un JWT válido y ninguna conversación previa del solicitante
- **WHEN** se hace `POST /query` declarando un alcance autorizado y sin `conversation_id`
- **THEN** HTTP 200 con `conversation_id` y `message_id`
- **AND** el listado de conversaciones del solicitante devuelve exactamente una conversación, con ese
  `id`, `message_count == 1`, el título derivado de la pregunta y el alcance declarado
- _Verificación pytest:_ `test_post_query_without_conversation_id_creates_one_and_returns_ids` — test
  EXISTENTE, **cuerpo modificado** (el body declara el alcance)

#### Scenario: POST /query con conversation_id agrega el turno a la misma conversación

- **GIVEN** una conversación propia creada por un `POST /query` anterior
- **WHEN** se hace un segundo `POST /query` con ese `conversation_id` y sin alcance en el body
- **THEN** HTTP 200 y el `conversation_id` devuelto es el mismo
- **AND** el `message_id` devuelto es distinto del anterior
- **AND** el detalle de la conversación devuelve dos turnos con `turn_index` 0 y 1
- _Verificación pytest:_ `test_post_query_with_conversation_id_appends_turn_to_same_conversation` —
  test EXISTENTE, **cuerpo modificado** (la repregunta no envía alcance)

#### Scenario: POST /query con conversation_id de otro dueño retorna 404 y no escribe nada

- **GIVEN** dos personas de la misma organización y una conversación del dueño B
- **WHEN** el dueño A hace `POST /query` con el `conversation_id` de B
- **THEN** HTTP 404 en formato `application/problem+json`
- **AND** no se creó ninguna conversación nueva para A
- **AND** la conversación de B no ganó ningún turno
- _Verificación pytest:_ `test_post_query_with_foreign_conversation_id_returns_404_and_writes_nothing`
  — test EXISTENTE, **cuerpo modificado** (el body declara el alcance)

#### Scenario: POST /query con conversation_id mal formado retorna 422

- **GIVEN** un JWT válido
- **WHEN** se hace `POST /query` con `conversation_id` que no es un UUID
- **THEN** HTTP 422 en formato `application/problem+json`
- _Verificación pytest:_ `test_post_query_with_malformed_conversation_id_returns_422` — test
  EXISTENTE, **cuerpo modificado** (el body declara el alcance)

#### Scenario: un sujeto de sólo lectura conserva la consulta y por lo tanto puede tener conversaciones

- **GIVEN** un JWT de un sujeto sin ningún permiso nombrado de escritura y con acceso de contenido
- **WHEN** se hace `POST /query` sin `conversation_id`
- **THEN** HTTP 200 — D3: el endpoint escribe su propio turno pero MUST NOT exigir un permiso
  nombrado de escritura
- **AND** la conversación creada le pertenece y aparece en su listado
- _Verificación pytest:_ `test_post_query_with_viewer_role_persists_its_own_turn` — test EXISTENTE,
  **cuerpo modificado**; el nombre se conserva deliberadamente (ver `Destino de cada test citado`)

#### Scenario: la respuesta conserva los dos campos de confianza junto a los ids nuevos

- **GIVEN** un pipeline RAG que produce `confidence = 0.78`
- **WHEN** se hace `POST /query`
- **THEN** el body trae `confidence == 0.78` y `retrieval_agreement == 0.78`
- **AND** además `conversation_id` y `message_id`
- _Verificación pytest:_ `test_post_query_keeps_confidence_and_retrieval_agreement_with_conversation_ids`
  — test EXISTENTE, **cuerpo modificado** (el body declara el alcance)

#### Scenario: POST /query con un area_id fantasma responde 403 y no escribe nada

Reemplaza a `POST /query con project_id fantasma en projects responde 403 y no escribe nada`. Lo que
fija es que **un alcance inalcanzable se rechaza con 403 y no deja rastro escrito**. Es un escenario
**distinto** del de `query-answering` (`test_phantom_area_id_rejected_before_retrieval_and_llm`), que
verifica la guarda de **costo** con un LLM que revienta; éste verifica el **contrato HTTP** y la
ausencia de escrituras.

- **GIVEN** un JWT válido y un `area_id` que **no es fila** de `areas`
- **WHEN** `POST /query` sin `conversation_id` con `[ese area_id:toda]`
- **THEN** HTTP 403 en `application/problem+json`
- **AND** no se creó ninguna fila en `conversations`, en sus entradas ni en `conversation_messages`
- **AND** repetido con un `area_id` que **sí es fila** pero sobre la que el sujeto no tiene grants, la
  respuesta es **idéntica** — mismo status y mismo cuerpo, sin campo que distinga los dos casos
- _Verificación pytest:_ `test_post_query_with_phantom_area_id_returns_403_and_writes_nothing` —
  test EXISTENTE (`tests/integration/test_query_persists_turn.py:937`), **cuerpo modificado**

#### Scenario: un área concedida y existente responde 200 y SÍ escribe el turno

Control positivo del anterior, y la parte que una implementación degenerada rompe. Sin él, un handler
que responda 403 a **todo** alcance de área satisface el escenario del fantasma y su cláusula de
"no escribió nada" — el negativo pasa solo. Este escenario obliga a que el 403 discrimine.

- **GIVEN** un JWT de un sujeto con el área `A` concedida y `A` existente como fila, con al menos una
  colección clasificada
- **WHEN** `POST /query` sin `conversation_id` con `[A:toda]`
- **THEN** HTTP 200 con `conversation_id` y `message_id`
- **AND** quedó exactamente una fila nueva en `conversations`, una entrada de selección y una fila en
  `conversation_messages`
- _Verificación pytest:_ `test_post_query_with_a_granted_existing_area_returns_200_and_writes_the_turn`
  — test EXISTENTE, **cuerpo modificado**

#### Scenario: una repregunta con un área ajena en el body no responde 403

Contraparte de la regla de la repregunta: sin él, un handler que siga autorizando el body en el paso
1 pasa todos los escenarios de arriba, que no envían `conversation_id`.

- **GIVEN** una conversación propia con `[A:toda]` y un área `X` sin grants del sujeto
- **WHEN** `POST /query` con ese `conversation_id` y un body que declara `[X:toda]`
- **THEN** HTTP 200 contestada con el alcance persistido `[A:toda]`
- _Verificación pytest (integración, requiere Docker y `KB_REQUIRE_INTEGRATION=1`):_
  `test_post_query_follow_up_with_a_foreign_area_in_the_body_is_not_403`

#### Scenario: el payload MUST NOT aceptar project_id como eje de autorización

Sin este escenario, una implementación que **siga aceptando** `project_id` y lo use para filtrar
—además del alcance— pasaría todos los escenarios de arriba: el eje viejo seguiría vivo y nadie lo
vería, que es exactamente la forma del defecto que este cambio existe para cerrar.

- **GIVEN** un JWT de un sujeto con el área `A` concedida
- **WHEN** `POST /query` con un alcance válido **y además** un `project_id` de una colección que el
  sujeto NO puede leer
- **THEN** el `project_id` no tiene ningún efecto sobre la autorización ni sobre el conjunto
  recuperado — la respuesta es la misma que sin ese campo
- **AND** en ninguna respuesta el `project_id` enviado aparece reflejado
- _Verificación pytest:_ `test_post_query_ignores_a_project_id_in_the_body`

### Requirement: post-documents-generate

`POST /documents/generate` MUST validar el payload, autorizar exigiendo el **sujeto Admin** sobre la coleccion del `project_id` (`require_admin_subject()`), encolar el job de generacion, y retornar HTTP 202 con `{"job_id": "...", "status_url": "/jobs/{job_id}"}`. La generacion real de DOCX/PDF es B5.
(Previously: exigia `Action.WRITE` por el eje de roles — pasaban `org_admin`/`project_manager`/`analyst`/`qa` y rechazaba a `viewer`. Ese eje se retiró **entero** del contrato de identidad: ya no existen ni el enum `Role` ni `Action`.)

> **Decisión registrada (2026-09-08)**: ninguno de los 11 `permission_key` del requerimiento nombra
> la generación de documentos. El producto CONFIRMÓ que el Admin es quien hace esta tarea, así que
> el gate por sujeto Admin deja de ser un hueco pendiente de decisión y pasa a ser **el contrato**.
> Ser Admin NO saltea la puerta de pertenencia: la colección debe estar igual en el conjunto
> resuelto. Costo de revertirlo: un 12.º `permission_key` pondría rojo a
> `test_level_exposes_exactly_five_platform_permissions` y exigiría un delta en
> `level-access-grants`. Ver `RbacService.authorize_admin_subject`.

#### Scenario: POST /documents/generate con el sujeto Admin retorna 202 con job_id

- **GIVEN** un JWT cuyo sujeto resuelto es **Admin**
- **AND** la colección `proj-1` está en su conjunto resuelto
- **AND** body `{"project_id": "proj-1", "template": "report", "parameters": {}}`
- **WHEN** se hace `POST /documents/generate`
- **THEN** la response es HTTP 202
- **AND** el body contiene `job_id` y `status_url`
- _Verificación pytest:_ `test_post_documents_generate_admin_subject_returns_202`

#### Scenario: POST /documents/generate con un Miembro con capacidad de escritura retorna 403

Este es el negativo **discriminante**, y la elección del sujeto es normativa, no un detalle de
redacción: MUST ser un sujeto que **pasaba el gate viejo y no pasa el nuevo**. Un `viewer` NO sirve
—lo rechazan los dos modelos, así que su 403 no distingue uno del otro— y un test escrito así
queda verde bajo cualquiera de ellos.

- **GIVEN** un JWT cuyo sujeto resuelto es un **Miembro (no Admin) con los 5 permisos de plataforma**
- **AND** la colección `proj-1` está en su conjunto resuelto
- **WHEN** se hace `POST /documents/generate`
- **THEN** la response es HTTP 403 problem+json
- **AND** ni `detail` ni `title` nombran el sujeto, el rol ni el permiso
- _Verificación pytest:_ `test_post_documents_generate_member_with_write_capability_returns_403`

---

### Requirement: post-validate-test-case

`POST /validate/test-case` MUST validar el payload, autorizar exigiendo el **sujeto Admin** sobre la colección del `project_id` (`require_admin_subject()`), y retornar HTTP 200 con el contrato del pipeline real (`{"is_valid": bool, "issues": [...], "status": "ok"}`, más `suggestions` y `confidence` opcionales).
(Previously: exigía `Action.WRITE` por el eje de roles, retirado entero del contrato de identidad.)

> **Decisión registrada (2026-09-08)**: misma que `post-documents-generate` — ningún
> `permission_key` nombra la validación de casos de prueba, y el producto CONFIRMÓ que es tarea
> del Admin. Ver `RbacService.authorize_admin_subject`.

> **Reconciliado con design §2.1 (B3.2):** el campo es `is_valid` (no `valid`).
> **Deriva corregida (2026-09-08):** este requirement seguía exigiendo `is_valid: null` con
> `status: "not_implemented_until_b5"`, que era el contrato de B3 y quedó vencido cuando F6
> conectó el pipeline real. `test-case-validation §validate-endpoint-reemplaza-stub` ya exigía
> `status: "ok"` (*"NOT `not_implemented_until_b5`"*), así que los dos specs se contradecían y el
> verificador citado acá aserta `status == "ok"`. Manda el pipeline real.

#### Scenario: POST /validate/test-case con el sujeto Admin retorna 200 con contrato

- **GIVEN** un JWT cuyo sujeto resuelto es **Admin**
- **AND** la colección `proj-1` está en su conjunto resuelto
- **AND** body `{"project_id": "proj-1", "test_case": {"steps": []}}`
- **WHEN** se hace `POST /validate/test-case`
- **THEN** la response es HTTP 200
- **AND** el body tiene `is_valid`, `issues` como lista, y `status: "ok"`
- _Verificación pytest:_ `test_post_validate_test_case_admin_subject_returns_200_contract`

#### Scenario: POST /validate/test-case con un Miembro con capacidad de escritura retorna 403

Mismo negativo discriminante que `post-documents-generate`, y por la misma razón: un `viewer` es
rechazado por los dos modelos y por lo tanto no prueba el gate.

- **GIVEN** un JWT cuyo sujeto resuelto es un **Miembro (no Admin) con los 5 permisos de plataforma**
- **AND** la colección está en su conjunto resuelto
- **WHEN** se hace `POST /validate/test-case`
- **THEN** la response es HTTP 403 problem+json
- _Verificación pytest:_ `test_validate_endpoint_returns_403_for_member_with_write_capability`

#### Scenario: POST /validate/test-case sin auth retorna 401

- **GIVEN** una request sin token
- **WHEN** se hace `POST /validate/test-case`
- **THEN** la response es HTTP 401 problem+json
- _Verificación pytest:_ `test_post_validate_no_auth_returns_401`

---

### Requirement: coleccion-invisible-retorna-403

(Renamed from `proyecto-invisible-retorna-403` — ADR-040 rename-restante, task 3.5. Este ID ya
hablaba de "colección" en su cuerpo mientras el ID seguía en español "proyecto"; ver Reason en
`openspec/changes/adr-040-rename-restante/specs/api-endpoints/spec.md`.)

Un `collection_id` que no corresponde a ninguna colección de la que el usuario sea miembro MUST retornar HTTP 403 en formato problem+json. **Decisión de seguridad confirmada en B3.2 (no existence oracle):** se unifica en 403 — NO se distingue "la colección no existe" de "existe pero no sos miembro". Devolver 404 para uno y 403 para otro filtraría la existencia de colecciones de otra org. El `RbacService.authorize` ya lanza `ForbiddenError` (→ 403) ante un `collection_id` ausente del conjunto resuelto del sujeto, sin consultar si la colección existe.

#### Scenario: POST /collections/{id}/sources con collection_id no visible retorna 403

- **GIVEN** el sujeto Admin, con `proj-1` en su conjunto resuelto y `proj-2` fuera de él
- **AND** `proj-2` existe pero pertenece a otra org
- **WHEN** se hace `POST /collections/proj-2/sources`
- **THEN** la response es HTTP 403 en formato problem+json (sin revelar si `proj-2` existe)
- _Verificación pytest:_ `test_post_sources_invisible_project_returns_403` (nombre sin cambio —
  decisión de renombrarlo opcionalmente diferida a PR4, tasks.md Fase 5)
  (Previously: GIVEN *"un JWT con rol `analyst` en `proj-1`"*. Ajuste del archivado de
  `admin-acceso-completo-y-shell`: con un llamante que no es el Admin el 403 lo produce el control
  de sujeto y el test quedaba verde sin el chequeo de pertenencia; con el Admin, el único origen
  posible del 403 es la pertenencia al conjunto resuelto —ser Admin no la saltea—.)

---

### Requirement: multipart-upload-manual-source

`POST /collections/{collection_id}/sources/upload` MUST accept a `multipart/form-data` body (`name`, `content_type`, `file`) for the `manual` source type, authorizing with the **Admin subject** check (`la-superficie-de-fuentes-y-de-bitacora-exige-el-sujeto-admin`). The Admin subject is the **only** caller that can upload a document by hand. Body size MUST be capped at `upload_max_bytes` (env-configurable, default 26,214,400 bytes), enforced by bounded reading of the request body — a declared `Content-Length` MUST NOT be trusted as authority over the bytes actually consumed. On success it MUST store the file, create the source (`status: "queued"`), enqueue ingestion, and return HTTP 201 `{source_id, job_id, status}`. `content_type` MUST be validated against the parser registry, never a hardcoded list.
(Previously: authorized with `require("gestionar_fuentes_propias")` (`api/routers/sources.py:702`), a platform permission the Admin subject never exercises, so nobody but a Member could upload; previously `Action.WRITE`.)

#### Scenario: supported file type uploads and enqueues successfully

- GIVEN a request from the **Admin subject** with the collection in its resolved set, with a PDF/DOCX/TXT part and a matching `content_type`
- WHEN `POST .../sources/upload` is called
- THEN the response is 201 with `source_id`, `job_id`, `status: "queued"`
- _Verificación pytest:_ `test_the_admin_subject_reaches_every_sources_and_drive_sync_route` (see the ADDED requirement)

#### Scenario: oversize body is rejected without buffering it whole

- GIVEN a body larger than `upload_max_bytes`, sent with a `Content-Length` that under-reports the true size
- WHEN the upload is submitted
- THEN the response is 413 before the full body is read or spooled to disk

#### Scenario: unsupported content_type is rejected against the registry

- GIVEN a `content_type` not present in the parser registry (e.g. `audio/mpeg`)
- WHEN the upload is submitted
- THEN the response is 415

#### Scenario: no auth returns 401, a caller that is not the Admin subject returns 403

- GIVEN a request without a token, or from an Área+Nivel subject holding `gestionar_fuentes_propias`
- WHEN the upload is submitted
- THEN the response is 401 (no token) or 403 (not the Admin subject)
- (Previously: *"or with a `viewer` role … 403 (viewer)"*.)

#### Scenario: storage failure leaves no partial source

- GIVEN the storage backend raises during upload
- WHEN the upload is submitted
- THEN no source row is created for that attempt

#### Scenario: enqueue failure after commit marks the source failed

- GIVEN storage succeeded and the source row committed, but enqueue then raises
- WHEN the upload completes
- THEN the source is marked `failed` and the response is 500

#### Scenario: the 4 JSON source types and JSON manual remain unaffected

- GIVEN `POST /collections/{collection_id}/sources` with a JSON body for `google_drive`, `openproject`, `transcript`, `video`, or `manual`
- WHEN the request is submitted exactly as before this change, by the Admin subject
- THEN behavior is unchanged, including that a JSON `manual` source still predictably ends `failed` (knowingly retained, not addressed by this change)

#### Scenario: a name conflict is detected before any file byte is read

- GIVEN an existing `manual` source "Informe.pdf"
- WHEN a file "informe.pdf" is uploaded without a resolution confirmation
- THEN the response is 409 and no byte of the file was read or written to S3
- _Verificación pytest:_ `test_upload_source_duplicate_conflict_detected_before_reading_bytes`

#### Scenario: confirming overwrite uploads the new bytes reusing the existing source_id

- GIVEN a conflicting `manual` source with `source_id = S`
- WHEN overwrite is confirmed with a new file
- THEN the bytes are uploaded, `ingest_source` is enqueued with `source_id = S`, and no new row is inserted
- _Verificación pytest:_ `test_upload_source_overwrite_confirmation_reuses_existing_source_id`

#### Scenario: confirming suffix uploads the file under the transformed name

- GIVEN a conflict with a suffix confirmation
- WHEN the upload is resubmitted
- THEN the file is uploaded and the source is created with the suffixed name
- _Verificación pytest:_ `test_upload_source_suffix_confirmation_creates_with_transformed_name`

> **Los verificadores de este bloque que hoy usan un sujeto Miembro con permisos de plataforma
> MUST pasar al sujeto Admin** (`tests/integration/test_upload_source_endpoint.py`): con el gate
> nuevo, un Miembro recibe 403 antes de llegar a la conducta que el test afirma, y el test pasaría a
> probar el gate en vez de su propio contrato.

---

### Requirement: uploaded-filename-sanitization

An uploaded file's name MUST be sanitized (Unicode NFD-normalized, diacritics stripped, unsafe characters replaced, path segments removed) before it is used anywhere. The sanitized name — never the raw browser-supplied name — MUST be the one embedded in the stored object's key AND the one that later appears in each resulting chunk's citation `source_url`.

#### Scenario: a real-world filename with diacritics, spaces, and parentheses is sanitized consistently

- GIVEN an uploaded file named `"3ksys - Moova - Documento BRD Técnico (BRD-DEV-006).pdf"`
- WHEN the source is created and later ingested
- THEN the sanitized name (no diacritics, no unsafe characters) appears both in the object's storage key and in the `source_url` of every resulting chunk citation

#### Scenario: a path-traversal filename is neutralized

- GIVEN an uploaded file whose declared name contains `../` or a directory separator
- WHEN the source is created
- THEN only the sanitized basename is used — no path segment escapes the source's own key prefix

---

### Requirement: delete-source-action-delete-tier

`DELETE /collections/{collection_id}/sources/{source_id}` MUST exigir el **sujeto Admin**
(`require_admin_subject()`), y MUST rechazar con 403 a todo llamante que no lo sea — incluido
un sujeto Área+Nivel que tenga concedidos **todos** los permisos nombrados de plataforma. En
éxito hace soft-delete de la fila de la fuente y de sus chunks, purga los documentos de
OpenSearch y el objeto raw de S3 de esa fuente, y devuelve 204. Repetir la llamada sobre una
fuente ya borrada MUST devolver 204 también y MUST re-ejecutar ambas purgas (camino idempotente
de recuperación). Un id de fuente no visible para el llamante MUST devolver 404. Una falla de
purga posterior al commit de base MUST aflorar como error no-2xx, nunca como un 204 silencioso.
(Previously: el cuerpo de este requirement exigía *"un permiso nombrado de borrado de fuentes"*,
contradiciendo a su propia nota de abajo y al código — `api/routers/sources.py` (`delete_source`) usa
`require_admin_subject()`. Se resolvió 2026-09-08 a favor de la nota y del código.)
(Previously: exigía `Action.DELETE`, *"held only by `org_admin` and `project_manager`"*, y
rechazaba explícitamente a los roles con solo `Action.WRITE` — `analyst`, `qa`.)

> **Nombre del requirement desactualizado — deuda declarada (2026-09-08).** La clave
> `delete-source-action-delete-tier` nombra un eje (`Action.DELETE`) que ya no existe. NO se
> renombra en este lote —que es sólo markdown— porque la clave está citada desde ocho lugares
> vivos fuera de él: `api/routers/sources.py` (docstring de `delete_source`),
> `application/services/rbac.py` (`RbacService.authorize_admin_subject`),
> `tests/integration/test_delete_source_endpoint.py:13,376`,
> `tests/unit/test_destructive_route_authorization.py` (fila de `DESTRUCTIVE_ROUTE_INVENTORY`), `lib/api/useDeleteSource.ts:36`,
> `tests/unit/lib/api/useDeleteSource.test.ts:11`, `conversation-endpoints §radio-de-destruccion-acotado-y-declarado-en-toda-ruta-destructiva` y
> `sources-management §delete-affordance-gated-by-delete-tier`. Renombrar aquí fabricaría ocho referencias colgadas.

> **Decisión registrada (2026-09-08)**: **ninguno** de los 11 permisos del requerimiento autoriza
> borrar una fuente ajena, y el producto CONFIRMÓ que el borrado lo hace el Admin. El borrado MUST
> exigir el **sujeto Admin** (`require_admin_subject()`) y MUST NOT ser concedible a un sujeto
> Área+Nivel. Costo de revertirlo: un 12.º `permission_key` pondría rojo a
> `test_level_exposes_exactly_five_platform_permissions` y exigiría un delta en
> `level-access-grants`.
>
> Esto reemplaza al *"supuesto explícito y hueco declarado"* anterior, cuyas dos condiciones están
> vencidas: decía *"hasta que exista requirement"* (el producto ya decidió) y *"Bloquea a
> `sdd-tasks`"* (el ciclo `areas-niveles-proyectos-mvp1` está archivado). Su puntero a
> `Hueco abierto` **en el delta de `rbac-authorization`** apuntaba a una sección que no existe en
> `openspec/specs/rbac-authorization/spec.md`: ese texto vive en el delta archivado,
> `openspec/changes/archive/areas-niveles-proyectos-mvp1/specs/rbac-authorization/spec.md`.

#### Scenario: delete succeeds and purges every trace of the raw object

- GIVEN an existing source owned by the caller's collection
- WHEN the **Admin subject** (`require_admin_subject()`) calls DELETE on it
- THEN the response is 204, the source's chunks are soft-deleted, its OpenSearch documents are gone, and zero raw S3 objects remain for that source

#### Scenario: repeat delete is idempotent and re-runs both purges

- GIVEN a source already soft-deleted
- WHEN DELETE is called again on the same id
- THEN the response is 204 again, the original `deleted_at` is preserved, and both purge operations run again

#### Scenario: unknown or foreign source returns 404

- GIVEN a source id that does not exist or belongs to another collection
- WHEN DELETE is called
- THEN the response is 404

#### Scenario: a caller who is not the Admin subject is refused

- GIVEN an Área+Nivel caller who holds every named platform permission but is **not** the Admin subject
- WHEN DELETE is called
- THEN the response is 403
- _Nota:_ reemplaza al escenario `a WRITE-only role is refused`, que probaba que un tier intermedio no alcanzaba. La propiedad —tener otras capacidades no concede ésta— se preserva y ahora es más fuerte, porque el gate ya no vive en el eje de permisos nombrados sino en la forma del sujeto. (Previously: este escenario pedía *"un llamante que tenga todos los demás permisos nombrados pero no el de borrado"*, que era irrealizable — no existe tal permiso, y crearlo pondría rojo a `test_level_exposes_exactly_five_platform_permissions`.)

#### Scenario: a purge failure after commit surfaces as an error, not a silent success

- GIVEN the database soft-delete already committed, but the OpenSearch purge then raises
- WHEN the DELETE completes
- THEN the response is a 500-class error, not 204

### Requirement: markdown-uploads-accepted

Once `text/markdown` is registered in the parser registry, `POST /collections/{collection_id}/sources/upload` MUST accept it like any other registered content type (previously returned 415), and `GET /collections/{collection_id}/sources/formats` MUST list it with its label and extension — with zero code changes to either endpoint, per the existing registry-driven requirements.

#### Scenario: a markdown upload is now accepted instead of rejected

- GIVEN a request from the Admin subject with a `.md` file and `content_type: text/markdown`
- WHEN `POST .../sources/upload` is called
- THEN the response is 201 with `source_id`, `job_id`, `status: "queued"` (previously 415)
- (Previously: the GIVEN was *"an analyst-authorized request"*.)

#### Scenario: /formats lists the new entry

- GIVEN the Admin subject with the collection in its resolved set
- WHEN `GET .../sources/formats` is called
- THEN the response includes an entry for `text/markdown`, with a label and extensions
- (Previously: the GIVEN was *"a caller whose resolved set contains the collection (plain `require()`, no named permission)"*.)

---

### Requirement: supported-formats-endpoint

`GET /collections/{collection_id}/sources/formats` MUST authorize with the **Admin subject** check (`la-superficie-de-fuentes-y-de-bitacora-exige-el-sujeto-admin`) and return `200 {formats: [{content_type, label, extensions}], max_bytes}`. The `formats` list MUST be derived from the parser registry — it MUST NOT be hardcoded in this endpoint or duplicated from any other list, so adding a supported format elsewhere requires no change here.
(Previously: authorized with plain `require()` — collection membership and no named permission. The endpoint reveals no collection content, but its only consumer is the upload flow, which is Admin-only now, and one uniform rule for the whole surface is what makes the structural guard of the ADDED requirement possible. Earlier: `Action.READ`.)

#### Scenario: an Admin read returns the current registry-backed list

- GIVEN the Admin subject with the collection in its resolved set
- WHEN `GET .../sources/formats` is called
- THEN the response is 200 with one entry per currently supported registry format, plus `max_bytes`

#### Scenario: unauthenticated request is rejected

- GIVEN a request without a token
- WHEN `GET .../sources/formats` is called
- THEN the response is 401

#### Scenario: a caller that is not the Admin subject is rejected

- GIVEN an Área+Nivel subject with the collection in its resolved set
- WHEN `GET .../sources/formats` is called
- THEN the response is 403
- _Verificación pytest:_ `test_a_member_is_refused_on_every_sources_and_drive_sync_route`

---

### Requirement: list-sources-response-exposes-id

The response items of `GET /collections/{collection_id}/sources` MUST include the source's unique identifier, so a specific row can be targeted for deletion.

#### Scenario: list item contains the source id

- GIVEN at least one source exists for the project
- WHEN `GET /collections/{collection_id}/sources` is called
- THEN each item in the response includes an `id` matching the source's actual identifier

---

### Requirement: list-sources-response-exposes-failure-code

The response items of `GET /collections/{collection_id}/sources` MUST include a failure classification for sources in status `failed`, drawn from a closed, predefined set of codes. A failure that does not match any known class MUST be reported under a generic fallback code within that same closed set — never as free text. The raw diagnostic string stored server-side, and any credential or configuration value stored alongside it, MUST NEVER appear anywhere in the response.

#### Scenario: a recognized failure exposes its mapped code

- GIVEN a source in status `failed` whose stored diagnostic matches a known failure class
- WHEN `GET /collections/{collection_id}/sources` is called
- THEN the corresponding item carries the mapped code from the closed set

#### Scenario: an unrecognized failure exposes the generic fallback code, never the raw text

- GIVEN a source in status `failed` whose stored diagnostic matches no known class
- WHEN the list is requested
- THEN the item carries the generic fallback code, and the response body does not contain the raw diagnostic text

#### Scenario: a non-failed source carries no failure code

- GIVEN a source not in status `failed`
- WHEN the list is requested
- THEN the item's failure classification is absent or null

#### Scenario: a stored credential never reaches the response

- GIVEN a source whose stored configuration includes a credential alongside its diagnostic
- WHEN the list is requested
- THEN the credential value does not appear anywhere in the response body

---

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

### Requirement: get-users-gestion-de-org-admin

`GET /users` MUST autorizar con `require_org(...)` contra el permiso de administración de gestión
de usuarios, y devolver, por usuario: fila completa (email, `status`, `display_name`) más su
**sujeto** —Área, Sub-área y Nivel, o la marca de administrador— y su estado. MUST NOT devolver un
campo `role` con un valor del enum retirado.

Cada usuario MUST llevar además `invitation`: para un `pending`, un objeto con `last_sent_at`
(instante del último envío o `null`), `sends_last_24h` (envíos dentro de las últimas 24 h, contados al
responder) y `last_error` (código cerrado o `null`); para cualquier otro estado, `null`. La respuesta
MUST llevar `invitations_enabled`, el valor efectivo del flag de envío, para que la UI decida qué
acciones ofrecer.
(Previously: devolvía `role` y `status` por usuario, y el escenario positivo usaba un token de rol
`org_admin`. Luego: no exponía estado de invitación ni el flag de envío.)

#### Scenario: sin el permiso de gestión de usuarios, la respuesta es 403

- **GIVEN** un token de un usuario cuyo sujeto no tiene concedida la gestión de usuarios
- **WHEN** `GET /users`
- **THEN** HTTP 403
- _Verificación pytest:_ `test_get_users_management_without_permission_returns_403` — test EXISTENTE, renombrado (el nombre viejo, `test_get_users_management_viewer_returns_403`, nombraba un rol retirado)

#### Scenario: con el permiso, lista usuarios con su sujeto y estado

- **GIVEN** un token de un administrador con la gestión de usuarios concedida
- **WHEN** `GET /users`
- **THEN** HTTP 200 y cada item incluye su Área/Sub-área/Nivel o la marca de administrador, más `status`
- **AND** ningún item contiene un campo `role` con un valor del enum retirado
- _Verificación pytest:_ `test_get_users_management_returns_subject_and_status` (`test_users_router.py:243`) — test EXISTENTE, reapuntado desde `test_get_users_management_admin_returns_role_and_status`

#### Scenario: el estado de invitación viaja solo para los pending

- **GIVEN** un `pending` con un envío fallido hace una hora y otro de hace 25 h, y un `active`
- **WHEN** `GET /users`
- **THEN** el `pending` lleva `invitation` con `sends_last_24h=1` y su `last_error`; el `active` lleva `invitation: null`
- _Verificación pytest (integración):_ `test_get_users_exposes_invitation_state_only_for_pending_users` — a crear

#### Scenario: la respuesta informa si el envío está habilitado

- **GIVEN** el flag de invitaciones apagado y, por separado, prendido
- **WHEN** `GET /users`
- **THEN** `invitations_enabled` es `false` y `true` respectivamente
- _Verificación pytest (unit):_ `test_get_users_reports_invitations_enabled_from_the_flag` — a crear

### Requirement: get-users-directory-solo-autenticado-sin-datos-sensibles

`GET /users/directory` MUST autorizar solo con la identidad autenticada (sin `require()` ni
`require_org()`) y devolver `{id, display_name, email}` de usuarios `status='active'` — y **nada
más**: NUNCA `role`, `status` ni `idp_subject`.

**El directorio MUST filtrarse server-side por Área y Nivel del llamante** cuando se lo usa para
elegir destinatario de una compartición (UC-R3, `conversation-sharing-area-level`): el listado
completo de usuarios de otras áreas y niveles MUST NOT viajar al navegador.
(Previously: no decía nada sobre filtrar por Área+Nivel; el escenario positivo usaba un token de
rol `viewer`.)

#### Scenario: cualquier usuario autenticado puede leer el directorio

- **GIVEN** un token de un Miembro de área sin permisos de plataforma concedidos
- **WHEN** `GET /users/directory`
- **THEN** HTTP 200
- _Verificación pytest:_ `test_get_users_directory_any_authenticated_user_returns_200` — test EXISTENTE, renombrado (el nombre viejo, `test_get_users_directory_viewer_returns_200`, nombraba un rol retirado)

#### Scenario: el directorio no expone role, status ni idp_subject

- **GIVEN** un token válido cualquiera
- **WHEN** `GET /users/directory`
- **THEN** ningún item del body contiene las claves `role`, `status` ni `idp_subject`
  (aserción sobre claves ausentes, no solo sobre las presentes)
- _Verificación pytest:_ `test_get_users_directory_payload_omits_role_status_idp_subject` — test EXISTENTE, sin cambios

#### Scenario: como buscador de destinatarios, filtra por Área y Nivel en el servidor

- **GIVEN** una organización con usuarios en varias áreas y niveles
- **AND** un llamante de `Tecnología` Nivel 1
- **WHEN** se consulta el directorio en modo buscador de destinatarios
- **THEN** el payload contiene solo usuarios de `Tecnología` Nivel 1
- _Verificación pytest:_ `test_share_recipient_search_filters_server_side` (compartido con `conversation-sharing-area-level`)

### Requirement: post-users-crea-usuario-pending-con-area-y-nivel-o-admin

`POST /users` MUST autorizar contra el permiso de administración de creación de usuarios
(`require_org("crear_editar_desactivar_usuarios")`), y validar el cuerpo así:

- Si el usuario se marca como **administrador**, el cuerpo MUST NOT aceptar Área, Sub-área ni Nivel.
- Si **no** se marca, el sujeto es **opcional**, con esta forma:
  - Área y Nivel son un **par**: MUST venir los dos o ninguno. El par incompleto MUST responder 422
    con un mensaje que nombre el campo que falta.
  - Sub-área es **opcional por sí misma**, pero MUST NOT viajar sola: sin el par, MUST responder 422.

MUST crear la fila con `status='pending'` más el vínculo a su sujeto cuando el cuerpo lo trae. Un
email ya existente MUST responder 409, no 500. El cuerpo MUST NOT aceptar un campo `role` con un
valor del enum retirado.

**Tope del nombre.** El `display_name` de la fila se **deriva** como `first_name` recortado, un
espacio y `last_name` recortado. Ese valor derivado —no cada campo por separado— MUST tener como
máximo **200** caracteres, el mismo tope que `put-users-display-name-edita-el-nombre-de-un-usuario`.
Excederlo MUST responder 422 en `application/problem+json` cuyo detalle nombra `first_name` y
`last_name`, **sin** `code` (es un rechazo de forma, como el de administrador con Área), antes de
tocar la base. El tope no aplica a filas existentes.

**Dominio del email.** Antes de tocar la base, el dominio del email —lo que sigue al último `@`—
MUST pertenecer a `google_workspace_hds`, el mismo setting que exige el login. La comparación MUST
ignorar mayúsculas en los dos lados y MUST ser **exacta**: un subdominio de un dominio permitido MUST
rechazarse (el login exige `hd` en la tupla). Un rechazo MUST responder 422 con `code`
`email_domain_not_allowed` y `allowed_domains` ordenada alfabéticamente
(`los-errores-de-gestion-de-usuarios-llevan-un-code-cerrado`): el mensaje se deriva de esa tupla,
nunca se escribe a mano. Una tupla **vacía** (Keycloak local) MUST NOT restringir, igual que el login.
La regla aplica solo a altas nuevas: MUST NOT tocar filas existentes. Como corre antes del chequeo de
duplicado, un email fuera de dominio MUST recibir el mismo 422 exista o no su fila.

**Invitación.** La respuesta 201 MUST llevar `invitation.status ∈ {sent, failed, disabled}` según
`user-invitations §el-envio-es-best-effort-y-ocurre-despues-del-commit`: el resultado del envío MUST
NOT cambiar el código HTTP.

**Dar el rol en el alta exige lo mismo que darlo después.** Ese gate ya exige el **sujeto Admin**: para
una clave de administración, la resolución concede solo si el llamante es Admin. Crear un
administrador exige entonces **sujeto Admin ∧ clave de creación**: son dos actos, crear una fila (lo
gobierna la clave) y dar el rol (lo gobierna el sujeto Admin, el mismo predicado que
`put-users-admin-cambia-el-tipo-de-sujeto`). Un Admin con la clave de creación destildada MUST NOT
crear a nadie, ni Admin ni Miembro, y puede igual promover a un existente por `PUT`. MUST NOT
agregarse un chequeo inline repetido del sujeto Admin para la rama `is_admin=true`: no cambiaría
ningún comportamiento y ningún mutante podría verificarlo.

**Auditoría del alta de un administrador.** Un alta confirmada con la marca de administrador MUST
emitir exactamente una línea `admin_role_changed` en `INFO` por `mobeats_kb.audit`, después del
commit, con la misma forma que la del cambio de rol, `via=post_users` y el tipo anterior `absent`. El
alta de un Miembro, un 409 y un 422 MUST NOT emitirla.
(Previously: el gate se nombraba solo como *"el permiso de administración de creación de usuarios"*,
sin decir que ya exigía el sujeto Admin, y el alta de un administrador no dejaba ningún rastro. Luego:
no validaba el dominio del email —se podían dar de alta personas que nunca iban a poder entrar— y la
respuesta no informaba ninguna invitación. Luego (`edit-user-display-name`): el `display_name`
derivado no tenía tope de longitud.)

> ### DIVERGENCIA DELIBERADA DEL DOCUMENTO DEL CLIENTE — A VALIDAR CON TEKIIO
>
> **UC-R1 dice textualmente:** *"Si no tilda: se muestran y son **obligatorios**: Área, Sub-área,
> Nivel."* **Este requirement NO lo cumple, y el cambio es a propósito.** Se registra como
> divergencia y no se redacta como si el spec siempre hubiera dicho esto.
>
> **Qué cambió:** los tres campos pasaron de obligatorios a un sujeto opcional (par `(Área, Nivel)`
> completo o ausente; Sub-área opcional pero nunca sola).
>
> **Por qué, tres razones y ninguna es de conveniencia:**
>
> 1. **El auto-aprovisionamiento no obliga a asignar Área**, así que la creación tampoco debería.
>    Un usuario creado sin sujeto queda en el MISMO estado que un auto-aprovisionado —existe, sin
>    acceso, esperando asignación— y ese estado ya es válido en la base
>    (`users_subject_shape CHECK (NOT (is_admin AND level_id IS NOT NULL))`, migración
>    `20260903_0002_b5c6d7e8f9a0`).
> 2. **La rama obligatoria era inalcanzable en todo despliegue.** `subareas` se LEE en dos lugares
>    y no se ESCRIBE en ninguno: cero `INSERT INTO subareas` en `src/`, en `scripts/` y en las 16
>    versiones de Alembic. Con `subarea_id` obligatorio y verificado por `JOIN subareas`, el
>    endpoint respondía **422 para cualquier cuerpo de Miembro**. Cumplir UC-R1 al pie de la letra
>    exige antes el CRUD de sub-áreas (permiso `crear_editar_subareas`, previsto y no implementado).
> 3. **Área y Nivel tienen que ir juntos**, y eso NO sale de UC-R1 sino del modelo: los grants
>    están keyeados por `(área, nivel)` en `level_area_access`, así que "Área sola" no denota
>    ningún acceso posible.
>
> **Qué NO cambió, y es lo que hay que confirmar con el cliente:** la pantalla de alta puede seguir
> mostrando los tres campos y pidiéndolos en la UI. Lo que este requirement fija es que el
> **servidor** los acepta ausentes. Si Tekiio confirma que la obligatoriedad es de producto y no de
> API, el lugar de esa regla es el formulario, no el endpoint.
>
> **Consecuencia de contrato:** ningún cliente se rompe (el cuerpo con los tres campos sigue siendo
> válido); lo que se agrega es un cuerpo que antes era 422.

#### Scenario: crear un Miembro de área devuelve 201 en pending

- **GIVEN** un administrador con el permiso concedido y un email sin fila previa
- **WHEN** `POST /users` con nombre, apellido, email, Área, Sub-área y Nivel, sin la marca de administrador
- **THEN** HTTP 201 y la fila queda `status='pending'` vinculada a ese Área y Nivel
- _Verificación pytest:_ `test_post_users_creates_pending_user_with_grant` — test EXISTENTE, **a reescribir** conservando el nombre

#### Scenario: crear un usuario sin ningún sujeto devuelve 201 en pending

- **GIVEN** un administrador con el permiso concedido y un email sin fila previa
- **WHEN** `POST /users` con nombre, apellido y email, sin la marca de administrador y sin Área, Sub-área ni Nivel
- **THEN** HTTP 201, la fila queda `status='pending'` sin sujeto, y el payload devuelve el sujeto vacío (`is_admin: false` y los cinco campos restantes en `null`)
- **AND** la verificación de coherencia contra la base MUST NOT ejecutarse: correrla con los tres en `NULL` devuelve cero filas, o sea un 422 permanente
- _Verificación pytest:_ `test_post_users_creates_a_member_without_any_subject`

#### Scenario: crear un Miembro con el par y sin Sub-área devuelve 201

- **GIVEN** un administrador con el permiso concedido
- **WHEN** `POST /users` sin la marca de administrador, con Área y Nivel, y sin Sub-área
- **THEN** HTTP 201 y el sujeto devuelto lleva Área y Nivel resueltos con `subarea_id`/`subarea_name` en `null`
- _Verificación pytest:_ `test_post_users_creates_a_member_with_the_pair_and_no_subarea`

#### Scenario: crear un administrador no acepta Área ni Nivel

- **GIVEN** un administrador con el permiso concedido
- **WHEN** `POST /users` con la marca de administrador **y** un Área o un Nivel en el cuerpo
- **THEN** la respuesta es 422 en `application/problem+json`
- _Verificación pytest:_ `test_post_users_admin_rejects_area_and_level`

#### Scenario: un Admin sin la clave de creación no puede crear un administrador

- **GIVEN** el sujeto Admin con `crear_editar_desactivar_usuarios` destildada
- **WHEN** `POST /users` con la marca de administrador
- **THEN** 403 y no se escribe ninguna fila
- _Verificación pytest:_ `test_post_users_admin_by_admin_without_the_creation_key_returns_403` (integración)

#### Scenario: un Miembro no puede crear un administrador

- **GIVEN** un Miembro con los 5 permisos de plataforma concedidos
- **WHEN** `POST /users` con la marca de administrador
- **THEN** 403 y no se escribe ninguna fila
- _Verificación pytest:_ `test_post_users_admin_by_a_member_returns_403` (integración)

#### Scenario: el alta de un administrador se audita y la de un Miembro no

- **GIVEN** el logging real configurado, leído en el logger raíz
- **WHEN** un Admin crea un administrador y después un Miembro
- **THEN** hay exactamente una línea `admin_role_changed` con `via=post_users`, el id del creado y `before_is_admin=absent`
- _Verificación pytest:_ `test_post_users_admin_emits_the_audit_line_and_member_does_not` (integración)

#### Scenario: un alta de administrador rechazada con 409 o 422 no se audita

- **GIVEN** el logging real configurado, leído en el logger raíz
- **WHEN** un Admin intenta crear un administrador con un email que ya existe (409) y otro con Área y Nivel (422)
- **THEN** no se emite ninguna línea `admin_role_changed`
- _Verificación pytest:_ `test_post_users_admin_rejected_with_409_or_422_emits_no_audit_line` (integración; el 409 mata el mutante que mueve el log a un `finally:`. Con `is_admin=true` el único 422 es el de forma, que Pydantic levanta antes del handler: la verificación de coherencia solo corre para un Miembro)

#### Scenario: un par (Área, Nivel) incompleto es 422 nombrando el campo que falta

> **Un eje por escenario, deliberadamente.** Un negativo que violara los dos ejes a la vez sería
> rescatado por la otra guarda al relajar una: la mutación moriría en el lugar equivocado y dejaría
> creer que se probó lo que se mutó. Ya pasó en este ciclo con las dos FKs compuestas de
> `level_area_access`.

- **GIVEN** un administrador con el permiso concedido
- **WHEN** `POST /users` sin la marca de administrador, con Área, sin Nivel y sin Sub-área
- **THEN** 422 en `application/problem+json` y el detalle nombra `level_id`
- _Verificación pytest:_ `test_post_users_rejects_an_area_without_its_level`

#### Scenario: un Nivel sin su Área es 422 nombrando el campo que falta

- **GIVEN** un administrador con el permiso concedido
- **WHEN** `POST /users` sin la marca de administrador, con Nivel, sin Área y sin Sub-área
- **THEN** 422 en `application/problem+json` y el detalle nombra `area_id`
- _Verificación pytest:_ `test_post_users_rejects_a_level_without_its_area`

#### Scenario: una Sub-área sin el par (Área, Nivel) es 422

- **GIVEN** un administrador con el permiso concedido
- **WHEN** `POST /users` sin la marca de administrador, con Sub-área y sin Área ni Nivel
- **THEN** 422 en `application/problem+json` y el detalle nombra `area_id` y `level_id`
- _Verificación pytest:_ `test_post_users_rejects_a_subarea_without_the_area_and_level_pair`

#### Scenario: una Sub-área declarada que no existe es 422, no 500

> Este eje sería INVISIBLE sin su propio escenario. Con `JOIN subareas`, un `subarea_id`
> inexistente daba cero filas y caía en "alguno de los ids no existe". Al pasar a `LEFT JOIN` —lo
> que la Sub-área opcional exige— la fila **vuelve**, con las columnas de Sub-área en `NULL`, que
> es exactamente lo que también devuelve un cuerpo que NO pidió Sub-área. Los dos casos se
> distinguen por el cuerpo, no por la fila.

- **GIVEN** un administrador con el permiso concedido
- **WHEN** `POST /users` con Área, Nivel y un `subarea_id` que no existe
- **THEN** 422, nunca 500, y no se escribe ninguna fila
- _Verificación pytest:_ `test_post_users_rejects_a_subarea_that_does_not_exist_with_422_not_500`

#### Scenario: un Área o un Nivel desconocidos son 422, no 500

- **GIVEN** un administrador con el permiso concedido
- **WHEN** `POST /users` con un `area_id` o un `level_id` que no existen
- **THEN** 422, nunca 500, y no se escribe ninguna fila
- _Verificación pytest:_ `test_post_users_rejects_an_unknown_area_or_level_with_422_not_500` — test EXISTENTE, **a renombrar** desde test_post_users_rejects_an_unknown_level_or_subarea_with_422_not_500 (sin backticks a proposito: es un nombre RETIRADO, no una cita pendiente, y el control de citas contra el codigo lo contaria como MUST colgado. El nombre viejo afirmaba cubrir la Sub-área, eje que el `LEFT JOIN` le sacó)

#### Scenario: el Nivel y la Sub-área MUST pertenecer al Área declarada

> `area_levels` y `subareas` apuntan a `areas` por **separado**, así que un Nivel de Tecnología con
> una Sub-área de Marketing pasa las dos FKs compuestas y deja una fila cuyo sujeto no significa
> nada. Ninguna constraint cubre esto.

- **GIVEN** un administrador con el permiso concedido
- **WHEN** `POST /users` con un Nivel y una Sub-área de áreas distintas
- **THEN** 422 y no se escribe ninguna fila
- _Verificación pytest:_ `test_post_users_rejects_a_level_and_subarea_from_different_areas` — test EXISTENTE, sin cambios

#### Scenario: crear usuario con email ya existente responde 409

- **GIVEN** un email con fila existente
- **WHEN** `POST /users` con ese email
- **THEN** HTTP 409, no 500
- _Verificación pytest:_ `test_post_users_duplicate_email_returns_409_not_500` — test EXISTENTE, sin cambios

#### Scenario: un email fuera de los dominios del Workspace es 422 con los dominios ordenados

- **GIVEN** `google_workspace_hds=("tekiio.com.ar", "tekiio.com")`
- **WHEN** `POST /users` con `persona@gmail.com`
- **THEN** 422 `email_domain_not_allowed` con `allowed_domains=["tekiio.com", "tekiio.com.ar"]` y ninguna fila escrita
- _Verificación pytest (unit):_ `test_post_users_rejects_an_email_outside_the_workspace_domains_with_sorted_domains` — a crear

#### Scenario: la comparación ignora mayúsculas y es exacta

- **GIVEN** `google_workspace_hds=("tekiio.com",)`
- **WHEN** se evalúan `Ana@TEKIIO.com`, `ana@ventas.tekiio.com` y `ana@tekiio.com.evil.io`
- **THEN** el primero se acepta; los otros dos se rechazan
- _Verificación pytest (unit):_ `test_allowed_email_domain_ignores_case_and_rejects_subdomains_and_suffixes` — a crear (mutantes obligatorios: quitar `casefold`, `==` → `endswith`)

#### Scenario: sin dominios configurados no hay restricción

- **GIVEN** `google_workspace_hds=()`
- **WHEN** `POST /users` con `persona@cualquiera.org`
- **THEN** 201
- _Verificación pytest (unit):_ `test_post_users_accepts_any_domain_when_the_workspace_domains_are_empty` — a crear (mutante obligatorio: tupla vacía → rechazo)

#### Scenario: un email fuera de dominio no revela si ya existe

- **GIVEN** una fila existente con `viejo@gmail.com` (anterior a la regla) y `google_workspace_hds=("tekiio.com",)`
- **WHEN** `POST /users` con `viejo@gmail.com` y con `nuevo@gmail.com`
- **THEN** los dos responden el mismo 422 `email_domain_not_allowed`, y la fila existente queda intacta
- _Verificación pytest (integración):_ `test_post_users_domain_check_runs_before_the_duplicate_check` — a crear

#### Scenario: el alta informa el estado de la invitación

- **GIVEN** el flag de invitaciones apagado
- **WHEN** `POST /users` crea un usuario
- **THEN** 201 y el cuerpo lleva `invitation.status="disabled"` además de los campos de siempre
- _Verificación pytest (unit):_ `test_post_users_response_carries_the_invitation_status` — a crear

#### Scenario: el nombre derivado del alta tiene tope de 200 caracteres

- **GIVEN** un administrador con el permiso concedido
- **WHEN** `POST /users` con nombre y apellido cuyo valor derivado (recortados y unidos por un espacio) mide 200 caracteres y, en otro pedido, 201
- **THEN** el primero responde 201 con ese `display_name`; el segundo responde 422 sin `code`, con un detalle que nombra `first_name` y `last_name`, y no se escribe ninguna fila
- _Verificación pytest (unit):_ `test_post_users_caps_the_derived_display_name_at_200_characters` (`tests/unit/test_users_router.py`) (mutante obligatorio: medir antes de recortar, o cambiar `>` por `>=`)

### Requirement: patch-users-asigna-el-sujeto-de-un-usuario-existente

`PATCH /users/{user_id}` MUST existir, y MUST autorizar contra el permiso de administración
`asignar_area_subarea_nivel` (uno de los 6 de `ADMIN_PERMISSION_KEYS`, distinto del que gatea
`GET`/`POST /users`).

**Por qué es un requirement nuevo y no un detalle de implementación:** hasta este cambio no había
NINGUNA vía por API para asignarle sujeto a una fila que ya existe. `POST /users` sólo crea filas
nuevas, y un usuario auto-aprovisionado nace sin Área, sin Nivel y sin marca de administrador (PR2a
cerró su fail-open). Desde que el sujeto del alta es opcional, ese estado es además el caso normal.
**Sin este endpoint, "sin sujeto" es un estado del que no se sale**: la fila existe, no tiene ningún
acceso, y ninguna pantalla puede cambiarlo. Es lo que bloqueaba la mitad de edición de la pantalla
de Usuarios (deuda P1 de PR2b), no el frontend.

El cuerpo MUST aceptar Área, Sub-área y Nivel, todos opcionales, con **exactamente la misma forma**
que `POST /users`:

- Área y Nivel son un par: los dos o ninguno; el par incompleto MUST responder 422 nombrando el
  campo que falta.
- Sub-área es opcional pero MUST NOT viajar sola.
- El cuerpo vacío (`{}`) MUST **retirar** el sujeto. Sin esa rama, una asignación equivocada no se
  revierte por API.

MUST verificar la coherencia cross-área contra la base con la misma verificación que el alta: el
Nivel y la Sub-área MUST pertenecer a la Área declarada. `area_levels` y `subareas` apuntan a
`areas` por **separado**, así que un Nivel de Tecnología con una Sub-área de Marketing satisface
las dos FKs compuestas y **ninguna constraint se opone**.

El endpoint MUST NOT cambiar el tipo de sujeto ni el `status`:

- No MUST aceptar un campo `is_admin`, y un cuerpo que lo traiga MUST responder 422 —no ignorarlo
  en silencio, que dejaría al cliente creyendo que convirtió a alguien en administrador.
- Un `user_id` que sea administrador MUST responder 422: Admin y Miembro son tipos mutuamente
  excluyentes y el CHECK `NOT (is_admin AND level_id IS NOT NULL)` haría de la escritura un 500.
  Esto MUST valer también cuando la promoción es **concurrente**: la lectura del objetivo MUST
  bloquear su fila (`FOR UPDATE`), de modo que un `PATCH` que llega mientras `PUT /users/{user_id}/admin`
  tiene la fila tomada espere, lea la versión confirmada y responda 422, nunca 500.
- La escritura MUST nombrar sólo las columnas del sujeto de Miembro, de modo que la exclusión de
  tipos se sostenga **por construcción** y no por disciplina.

Un `user_id` inexistente —o no visible bajo RLS, que es el mismo caso a propósito, porque
distinguirlos sería un oráculo de existencia cross-tenant— MUST responder 404. Un `user_id` que **no es
un UUID** MUST responder 422 en `application/problem+json` antes de cualquier acceso a la base: el
parámetro del path se tipa como UUID, así que el valor nunca llega a la comparación contra la columna
`uuid` (que levantaría `DataError`, un 500).

La respuesta MUST tener la misma forma que una fila de `GET /users` (`UserManagementItem`), para que
la pantalla que asigna y la que lista no lean dos formas del mismo hecho.

#### Scenario: sin el permiso de asignación, la respuesta es 403

- **GIVEN** un token de un administrador que tiene la gestión de usuarios pero **no**
  `asignar_area_subarea_nivel`
- **WHEN** `PATCH /users/{user_id}`
- **THEN** HTTP 403 en `application/problem+json`
- _Verificación pytest:_ `test_patch_users_without_the_assignment_permission_returns_403`

> El llamante **es** Admin y **sí** tiene la gestión de usuarios: el único eje que falla es la clave
> de asignación. Con un llamante que no fuera Admin, el 403 llegaría por la disyunción de sujetos y
> el test sería verde sin probar el permiso que dice probar.

#### Scenario: asignar el par (Área, Nivel) y la Sub-área a un usuario existente

- **GIVEN** un administrador con `asignar_area_subarea_nivel` y un usuario sin sujeto
- **WHEN** `PATCH /users/{user_id}` con Área, Sub-área y Nivel coherentes
- **THEN** HTTP 200, el payload lleva el sujeto resuelto (nombres de Área y Sub-área, número y alias
  del Nivel) y la fila queda persistida con ese Nivel y esa Sub-área
- **AND** la escritura MUST NOT nombrar `is_admin` ni `status`
- _Verificación pytest:_ `test_patch_users_assigns_the_area_and_level_pair_to_an_existing_user`
- _Verificación pytest:_ `test_patch_users_assigns_the_subject_and_the_row_is_persisted` (integración, Postgres real: que el `UPDATE` persista y que `users_subject_shape` no lo rechace son propiedades del motor, y contra un doble un CHECK que rechazara la escritura sería invisible)

#### Scenario: el cuerpo vacío retira el sujeto

- **GIVEN** un administrador con el permiso y un usuario con sujeto asignado
- **WHEN** `PATCH /users/{user_id}` con `{}`
- **THEN** HTTP 200, el sujeto devuelto está vacío, y las dos columnas quedan en `NULL`
- **AND** la verificación de coherencia MUST NOT ejecutarse
- _Verificación pytest:_ `test_patch_users_clears_the_subject_when_the_body_carries_no_ids`
- _Verificación pytest:_ `test_patch_users_clearing_the_subject_persists_the_nulls` (integración)

#### Scenario: un usuario inexistente es 404 y no escribe nada

- **GIVEN** un administrador con el permiso
- **WHEN** `PATCH /users/{user_id}` con un id que no existe
- **THEN** HTTP 404 en `application/problem+json` y ningún `UPDATE`
- _Verificación pytest:_ `test_patch_users_unknown_user_returns_404_without_writing`

> **Este escenario necesita una aserción de no-vacuidad, y se descubrió midiéndolo.** El test pasaba
> con la ruta todavía inexistente: Starlette responde 404 cuando **ninguna** ruta matchea, así que
> "404" es indistinguible de "el endpoint no existe". Aseverar que el `SELECT` del objetivo **sí** se
> ejecutó es lo que ata el 404 al handler. Es otra instancia de la clase "un test que pasa por una
> razón distinta a su nombre".

#### Scenario: un user_id que no es UUID es 422, no 500

- **GIVEN** un administrador con el permiso
- **WHEN** `PATCH /users/{user_id}` con un id que no es un UUID
- **THEN** 422 en `application/problem+json`, el detalle nombra `user_id`, y ningún acceso a la base
- _Verificación pytest:_ `test_patch_users_malformed_user_id_returns_422_without_touching_the_database` (unit, parametrizado)

#### Scenario: un par (Área, Nivel) incompleto es 422 nombrando el campo que falta

- **GIVEN** un administrador con el permiso
- **WHEN** `PATCH /users/{user_id}` con Área, sin Nivel y sin Sub-área
- **THEN** 422 y el detalle nombra `level_id`
- _Verificación pytest:_ `test_patch_users_rejects_an_area_without_its_level`

#### Scenario: un Nivel sin su Área es 422 nombrando el campo que falta

- **GIVEN** un administrador con el permiso
- **WHEN** `PATCH /users/{user_id}` con Nivel, sin Área y sin Sub-área
- **THEN** 422 y el detalle nombra `area_id`
- _Verificación pytest:_ `test_patch_users_rejects_a_level_without_its_area`

#### Scenario: una Sub-área de otra Área es 422 y no escribe nada

- **GIVEN** un administrador con el permiso, y un Nivel y una Sub-área de la misma organización pero
  de Áreas distintas
- **WHEN** `PATCH /users/{user_id}`
- **THEN** 422, nunca 500, y la fila queda con el sujeto que tenía
- _Verificación pytest:_ `test_patch_users_rejects_a_subarea_from_another_area`
- _Verificación pytest:_ `test_patch_users_rejects_a_foreign_subarea_with_both_composite_fks_satisfied` (integración: la Sub-área foránea es de la MISMA organización, así que `(subarea_id, org_id)` la acepta; lo único que la rechaza es la comparación del handler. Contra un doble esa propiedad no se puede afirmar, habría que creerle al fixture)

#### Scenario: el objetivo es un administrador -> 422 y ningún UPDATE

- **GIVEN** un administrador con el permiso
- **WHEN** `PATCH /users/{user_id}` donde ese usuario es administrador
- **THEN** 422 con la causa nombrada, y ningún `UPDATE`
- _Verificación pytest:_ `test_patch_users_refuses_to_assign_a_subject_to_an_administrator`

#### Scenario: un PATCH concurrente con una promoción del mismo usuario es 422, no 500

- **GIVEN** una promoción del objetivo en curso (transacción abierta, fila bloqueada)
- **WHEN** `PATCH /users/{user_id}` con un Área y un Nivel coherentes, y la promoción confirma mientras el `PATCH` espera
- **THEN** 422 en `application/problem+json`, y la fila queda Admin con Nivel y Sub-área en `NULL`
- _Verificación pytest:_ `test_patch_users_concurrent_with_a_promotion_answers_422_not_500` (integración, dos conexiones `mobeats_app`: el test espera a que Postgres reporte al `PATCH` esperando un lock antes de confirmar la promoción)

#### Scenario: un cuerpo que intenta cambiar el tipo de sujeto es 422

- **GIVEN** un administrador con el permiso
- **WHEN** `PATCH /users/{user_id}` con un campo `is_admin` en el cuerpo
- **THEN** 422 y ningún `UPDATE`
- _Verificación pytest:_ `test_patch_users_rejects_a_body_that_tries_to_change_the_subject_type`

> El default de Pydantic **descarta** el campo desconocido. Descartarlo devolvería 200 sin haber
> convertido a nadie, o sea la peor de las dos respuestas. `extra="forbid"` lo vuelve 422, que es la
> verdad. Misma razón por la que la rama de administrador del alta rechaza Área/Nivel en vez de
> ignorarlos.

#### Scenario: un usuario sin sujeto sigue apareciendo en el listado de gestión

> No es un escenario de este endpoint pero es su **precondición**: si el listado filtrara a los
> usuarios sin sujeto, el único que puede asignárselo no los vería, y este endpoint sería
> inalcanzable desde la UI. El `LEFT JOIN` de `_LIST_USERS_SQL` está puesto a propósito.

- **GIVEN** un usuario creado sin Área, Sub-área ni Nivel
- **WHEN** `GET /users`
- **THEN** el usuario aparece, con el sujeto vacío
- _Verificación pytest:_ `test_post_users_without_a_subject_persists_and_stays_visible_in_the_listing` (integración)
- _Verificación pytest:_ `test_get_users_management_shows_a_user_without_a_subject_instead_of_hiding_it` — test EXISTENTE, sin cambios

### Requirement: get-areas-catalogo-asignable-con-niveles-y-subareas

`GET /areas` MUST existir, y MUST devolver las Áreas de la organización del llamante, cada una con
**sus Niveles y sus Sub-áreas**.

**Por qué es un requirement y no un detalle de implementación:** `POST /users` acepta el par
`(Área, Nivel)` y `PATCH /users/{user_id}` lo asigna a una fila existente, pero **ninguno de los dos
tenía de dónde sacar las opciones**. Sin este endpoint la pantalla de gestión puede crear usuarios y
**no puede darles acceso**, que es exactamente el defecto que la pantalla existe para arreglar.

**Y las opciones asignables MUST NOT derivarse del listado de usuarios.** Es una trampa de arranque
con la firma de funcionar, y las dos derivaciones se ven iguales: las opciones de **filtro** SÍ
pueden derivarse de las filas cargadas —sólo se puede filtrar lo que se cargó—, pero derivar las
**asignables** de la misma lista dejaría a la **primera persona de un Área sin poder ser creada
nunca**, y a un Área nueva **invisible**.

MUST autorizar contra `asignar_area_subarea_nivel`. El permiso **MUST NOT ser más restrictivo que
ése**: quien asigna el sujeto de un usuario es precisamente quien necesita ver las Áreas, así que
gatearlo con `crear_editar_eliminar_areas` —el permiso de *administrar* el catálogo— dejaría sin
opciones al caso de uso central. Tampoco MUST quedar solamente autenticado: la lista de Áreas y
Sub-áreas de una organización es su organigrama.

> **Asimetría conocida y declarada, no resuelta acá.** `POST /users` acepta el par gateado con
> `crear_editar_desactivar_usuarios`, una clave **distinta**. Un administrador con la gestión de
> usuarios y sin la de asignación puede **mandar** un sujeto en el alta y no puede **leer** el
> catálogo para elegirlo: en la práctica el alta con sujeto exige las dos claves. Resolverlo exigiría
> una autorización "una de dos" (`require_org` toma UNA clave) o cambiar el permiso de un endpoint ya
> especificado; las dos son decisiones con su propio delta. Mientras eso no se decida, el frontend
> MUST **degradar explícitamente** ante un 403 de `/areas` —decir que falta el permiso— y MUST NOT
> mostrar tres selectores vacíos.

Cada Área MUST llevar el `id` de cada Nivel, porque es lo que el cuerpo del alta y de la asignación
persisten (`users.level_id`). Los Niveles MUST ser **los que existen en la base**, nunca tres
sintetizados a partir del número: el modelo los declara fijos —3 por Área, creados con el Área— así
que fabricarlos **parece** seguro y produciría un `level_id` inexistente que el alta rechaza con 422.

`levels` y `subareas` MUST ser listas, y las dos pueden venir **vacías** —nunca ausentes ni `null`—.
`subareas: []` es el estado **normal de todo despliegue hoy**: la tabla nace vacía y no tiene ningún
escritor (su CRUD es trabajo de PR6, su permiso `crear_editar_subareas` ya está en el catálogo).

El payload MUST NOT llevar colecciones, sensibilidades ni conteos de usuarios: este endpoint responde
una sola pregunta —qué se puede **asignar** como sujeto—, y el acceso a contenido es el eje de
`level_area_access` y de la pantalla 2b.6.

#### Scenario: sin el permiso de asignación, la respuesta es 403

- **GIVEN** un token de un administrador que tiene la gestión de usuarios pero **no**
  `asignar_area_subarea_nivel`
- **WHEN** `GET /areas`
- **THEN** HTTP 403 en `application/problem+json`
- _Verificación pytest:_ `test_get_areas_without_the_assignment_permission_returns_403`

> El llamante **es** Admin y **sí** tiene la gestión de usuarios: el único eje que falla es la clave
> de asignación. Con un llamante que no fuera Admin, el 403 llegaría por la disyunción de sujetos y
> el test sería verde sin probar el permiso que dice probar.

#### Scenario: el permiso no es el de gestión de usuarios

- **GIVEN** un administrador que tiene **sólo** `asignar_area_subarea_nivel`
- **WHEN** `GET /areas`
- **THEN** HTTP 200
- _Verificación pytest:_ `test_get_areas_is_not_gated_by_the_user_management_permission`

> Este escenario es lo que **fija** la elección del permiso. Sin él, gatear con
> `crear_editar_desactivar_usuarios` pasaría el resto de la suite.

#### Scenario: cada Área viaja con sus Niveles y sus Sub-áreas

- **GIVEN** un administrador con el permiso, y dos Áreas con Niveles y Sub-áreas
- **WHEN** `GET /areas`
- **THEN** HTTP 200, cada Área lleva `id`/`name`, sus Niveles con `id`/`level_number`/`alias` y sus
  Sub-áreas con `id`/`name`, y ninguna fila hija cuelga del Área equivocada
- _Verificación pytest:_ `test_get_areas_returns_each_area_with_its_levels_and_subareas`
- _Verificación pytest:_ `test_get_areas_groups_the_two_one_to_many_relations_without_duplicating` (integración, Postgres real)

> **El caso de integración es el que no puede ser un doble.** `area_levels` y `subareas` son **dos**
> relaciones 1-a-N sobre la misma Área, así que una única consulta con los dos JOIN devuelve su
> **producto cartesiano**: con 3 Niveles y 2 Sub-áreas, 6 filas por Área. Contra un doble esa
> consulta pasa —el spy devuelve las filas que el test le puso—, y el defecto es **invisible**
> mientras haya 0 o 1 Sub-área, que es el estado de todo despliegue hoy. La semilla escribe **dos**
> Sub-áreas exactamente para que sea visible.

#### Scenario: un Área sin Sub-áreas devuelve una lista vacía

- **GIVEN** un administrador con el permiso y un Área sin ninguna Sub-área
- **WHEN** `GET /areas`
- **THEN** `subareas` es `[]` —presente y vacío, nunca ausente ni `null`—
- _Verificación pytest:_ `test_get_areas_returns_an_area_without_subareas_as_an_empty_list`

#### Scenario: los Niveles son los que hay, no tres sintetizados

- **GIVEN** un Área con dos Niveles en la base
- **WHEN** `GET /areas`
- **THEN** el payload devuelve **dos**, con sus `level_number` reales
- _Verificación pytest:_ `test_get_areas_does_not_fabricate_the_three_fixed_levels`

#### Scenario: una fila hija sin su Área no inventa un Área

- **GIVEN** un Nivel o una Sub-área cuyo `area_id` no está entre las Áreas devueltas
- **WHEN** `GET /areas`
- **THEN** no aparece ninguna Área extra, y ese hijo simplemente no viaja
- _Verificación pytest:_ `test_get_areas_drops_orphan_children_instead_of_inventing_an_area`

> Es el modo de falla de agrupar con un `defaultdict` y recorrer **las claves del grupo** en vez de
> las Áreas: una fila hija de un `area_id` ausente fabricaría un Área con `name: null`. Mejor un
> hijo de menos que un Área inventada.

#### Scenario: RLS oculta las Áreas y los Niveles de otra organización

- **GIVEN** dos organizaciones, cada una con sus Áreas y Niveles
- **WHEN** `GET /areas` con el token de una
- **THEN** el catálogo trae sólo las Áreas de esa organización, y ningún Nivel ajeno
- _Verificación pytest:_ `test_get_areas_rls_hides_another_organizations_area_and_levels` (integración)

> Las **tres** tablas tienen su propia política de aislamiento. Si a una le faltara, el catálogo
> ofrecería como asignable un `level_id` de otra organización —que la FK compuesta rechazaría, pero
> recién después de haberlo mostrado como opción válida—. Un unit test no puede verlo: el doble no
> aplica RLS.

#### Scenario: cada Área lleva su estado de conexión de carpetas

> **Agregado en la pasada de PR6.** La pantalla de lista de Áreas (Figma `2411:33336`) pinta una
> columna "Estado de conexión" — cuántas de las 3 carpetas fijas están vinculadas a Drive — y este
> endpoint es el único que puede darle ese dato: `areas-folders-levels` fija que las carpetas nacen
> **sin vincular** y que ese estado es válido, pero no dice qué endpoint lo expone. Sin este campo,
> la pantalla tendría que hacer un request por Área para armar la columna, o inventarse el dato.

Cada Área MUST llevar además `folders_linked_count: number` (0 a 3, cuántas de sus 3 carpetas
fijas tienen `drive_link` no nulo). MUST NOT llevar el link en sí ni la sensibilidad de cada
carpeta — ese detalle es del endpoint de detalle de Área, no del catálogo/lista. El conteo MUST
reflejar el estado real, no un booleano "está completo": `1` y `2` MUST distinguirse, porque la
columna del Figma pinta `0 de 3`, `1 de 3`, etc. — no un simple sí/no.

- **GIVEN** un Área con la carpeta `Restringido` vinculada y `Público interno`/`Confidencial` sin vincular
- **WHEN** `GET /areas`
- **THEN** esa Área trae `folders_linked_count: 1`
- **AND** un Área sin ninguna carpeta vinculada trae `folders_linked_count: 0`, y una con las 3 trae `3`
- _Verificación pytest:_ `test_get_areas_returns_folders_linked_count_per_area`

### Requirement: post-areas-crea-area-con-tres-carpetas-y-tres-niveles

> **Agregado en la pasada de PR6.** Es el endpoint que `area-con-tres-carpetas-y-tres-niveles-creados-automaticamente`
> (`areas-folders-levels`) da por existente sin nombrarlo.

`POST /areas` MUST autorizar con `require_org(crear_editar_eliminar_areas)`, aceptar únicamente
`{name: string}`, y en éxito crear el Área más sus 3 carpetas sin vincular y sus 3 Niveles sin
grants de contenido, **más los 3 grants de contenido del sujeto Admin** sobre el área nueva, en una
sola transacción, tal como `areas-folders-levels` y
`level-access-grants §el-alta-de-un-area-siembra-los-grants-del-admin-en-las-tres-sensibilidades` lo
definen. Un nombre repetido dentro de la organización MUST responder 409, no 500, y no dejar ninguna
fila huérfana del intento, incluidas las de sujeto Admin.
(Previously: no sembraba ningún grant del Admin, así que toda área creada por la UI quedaba fuera del
conjunto resuelto de los administradores —de `GET /collections`, de la bitácora y del chat—,
violando `level-access-grants:98`.)

#### Scenario: crear un Área devuelve 201 con sus 3 carpetas y 3 niveles

- **GIVEN** un administrador con `crear_editar_eliminar_areas` y una organización sin el Área `Tecnología`
- **WHEN** `POST /areas` con `{"name": "Tecnología"}`
- **THEN** HTTP 201, y el cuerpo trae el Área con exactamente 3 carpetas (sin `drive_link`) y 3 Niveles
- _Verificación pytest:_ `test_post_areas_creates_area_with_three_folders_and_three_levels` —
  comparte propiedad con `test_create_area_creates_three_folders_and_three_levels` de
  `areas-folders-levels`, que verifica el modelo; éste verifica el contrato HTTP

#### Scenario: el Área creada entra en el conjunto resuelto del Admin

- **GIVEN** un Área recién creada por `POST /areas`
- **WHEN** un administrador llama a `GET /collections`
- **THEN** el listado incluye sus 3 carpetas
- _Verificación pytest:_ `test_post_areas_seeds_the_admin_grants_in_the_three_sensitivities`

#### Scenario: sin el permiso, 403

- **GIVEN** un administrador sin `crear_editar_eliminar_areas`
- **WHEN** `POST /areas`
- **THEN** HTTP 403
- _Verificación pytest:_ `test_post_areas_without_permission_returns_403`

#### Scenario: nombre repetido responde 409 y no deja fila huérfana

- **GIVEN** una organización con el Área `Tecnología` ya creada
- **WHEN** `POST /areas` con `{"name": "Tecnología"}`
- **THEN** HTTP 409, y el conteo de Áreas, carpetas, Niveles y grants de sujeto Admin de la organización no cambió
- _Verificación pytest:_ `test_post_areas_duplicate_name_returns_409_without_orphan_rows` —
  **EXISTENTE, se amplía**; comparte propiedad con `test_duplicate_area_name_rejected_without_partial_rows`

### Requirement: patch-areas-edita-el-nombre

`PATCH /areas/{area_id}` MUST autorizar con `require_org(crear_editar_eliminar_areas)` y aceptar
únicamente `{name: string}` — es el único campo mutable del Área (UC-A1 no define un "editar" más
amplio, y el Figma no tiene ningún control de edición fuera del nombre, §6.5.2). Un `area_id` que
no exista o no sea visible bajo RLS MUST responder 404. Un nombre que colisione con otra Área de la
misma organización MUST responder 409.

#### Scenario: renombrar un Área devuelve 200 con el nombre actualizado

- **GIVEN** un administrador con el permiso y el Área `Tecnología`
- **WHEN** `PATCH /areas/{id}` con `{"name": "Tecnología y Datos"}`
- **THEN** HTTP 200 y el Área queda persistida con el nuevo nombre
- _Verificación pytest:_ `test_patch_areas_renames_and_returns_200` (`test_areas_write_surface.py`) — comparte propiedad con
  `test_patch_areas_renames_the_area`

#### Scenario: un area_id inexistente es 404

- **GIVEN** un administrador con el permiso
- **WHEN** `PATCH /areas/{id}` con un id que no existe
- **THEN** HTTP 404
- _Verificación pytest:_ `test_patch_areas_unknown_id_returns_404` (`test_areas_write_surface.py`) — comparte propiedad con
  `test_patch_areas_unknown_area_returns_404`

#### Scenario: un nombre que colisiona con otra Área es 409

- **GIVEN** las Áreas `Tecnología` y `Marketing`
- **WHEN** `PATCH /areas/{id de Marketing}` con `{"name": "Tecnología"}`
- **THEN** HTTP 409 y `Marketing` conserva su nombre
- _Verificación pytest:_ `test_patch_areas_name_collision_returns_409` (`test_areas_write_surface.py`) — comparte
  propiedad con `test_patch_areas_rejects_a_name_colliding_with_another_area`

### Requirement: patch-level-alias-edita-unicamente-el-alias

`PATCH /areas/{area_id}/levels/{level_number}` MUST autorizar con
`require_org(crear_editar_eliminar_areas)` y aceptar únicamente `{alias: string | null}`, con
`extra="forbid"` — mismo criterio que `AdminPermissionsRequest` para el mínimo de Admin. El
**número** (1/2/3) es la identidad estable del Nivel y su **nombre** se deriva de ese número; ninguno
de los dos es editable por esta ni por ninguna otra ruta, y no existe columna `name` en
`area_levels`. Un `(area_id, level_number)` que no exista MUST responder 404. Editar el alias MUST
NOT tener ningún efecto sobre `level_area_access` ni `platform_permission_grants`: el alias no
participa de ninguna resolución de acceso (`areas-folders-levels`
§nivel-con-nombre-fijo-y-alias-editable).

#### Scenario: editar el alias de un Nivel devuelve 200 con el estado actualizado

- **GIVEN** un administrador con el permiso y el Nivel 1 del Área `Tecnología`
- **WHEN** `PATCH /areas/{area_id}/levels/1` con `{"alias": "Gerente"}`
- **THEN** HTTP 200 y el Nivel queda persistido con ese alias
- _Verificación pytest:_ `test_level_alias_has_no_functional_effect` (`test_areas_write_surface.py`)

#### Scenario: un body que nombra `name` es 422 antes de que el handler corra

- **GIVEN** un administrador con el permiso
- **WHEN** `PATCH /areas/{area_id}/levels/1` con `{"name": "Nivel Custom"}`
- **THEN** HTTP 422 — `extra="forbid"` rechaza la clave desconocida
- _Verificación pytest:_ `test_level_name_is_read_only` (`test_areas_write_surface.py`)

#### Scenario: un (area_id, level_number) inexistente es 404

- **GIVEN** un administrador con el permiso
- **WHEN** `PATCH /areas/{id}/levels/4` (el número 4 no existe para ningún Área)
- **THEN** HTTP 404
- _Verificación pytest:_ `test_patch_level_alias_unknown_level_number_returns_404`
  (`test_areas_write_surface.py`)

### Requirement: delete-areas-rechaza-si-el-area-esta-en-uso

> **Decisión del usuario (2026-09-25), ya no un supuesto.** El borrado de un Área se **bloquea, no
> se cascadea**, ante cualquier vínculo real. La única excepción son las subáreas **sin** usuarios:
> son un dato informativo (`areas-folders-levels §subareas-son-informativas`) y se borran junto con
> el Área. La nota anterior ("Bloquea a `sdd-tasks`… preguntarle a Tekiio") queda resuelta por esta
> decisión.

> **Decisión del usuario (2026-09-28): los accesos no bloquean.** Las filas de `level_area_access`
> son **configuración, no contenido**: dejan de ser un motivo de rechazo y se borran junto con el
> Área. En este modelo un rol es un Área con sus 3 Niveles fijos, así que "eliminar un rol" es
> eliminar el Área; las Áreas de la carga inicial traen accesos configurados en sus Niveles y, antes
> de esta decisión, borrarlas exigía apagar a mano todos los accesos de los 3 Niveles.

`DELETE /areas/{area_id}` MUST autorizar con `require_org(crear_editar_eliminar_areas)`. Un
`area_id` inexistente o no visible bajo RLS MUST responder **404**, antes de evaluar cualquier eje.

MUST responder **409**, sin borrar nada, si el Área está en uso por cualquiera de estos ejes. Si
aplica más de uno, el `code` MUST ser el del **primero** en este orden:

| # | `code` | El Área está en uso si… |
|---|---|---|
| 1 | `usuario_asignado` | algún usuario tiene como Nivel uno de los 3 Niveles del Área |
| 2 | `subarea_con_usuarios` | algún usuario tiene como subárea una subárea del Área |
| 3 | `carpeta_drive` | alguna de sus 3 carpetas tiene un link de Drive guardado (verificado o no) |
| 4 | `documentos` | existe algún documento en sus carpetas, **activo o borrado lógicamente** |
| 5 | `sincronizacion` | existe estado o historial de sincronización de Drive que nombra alguna de sus carpetas (incluida la carpeta de origen de un documento suspendido) |
| 6 | `conversaciones` | existe alguna fila de `conversation_scope_entries`, **de cualquier dueño**, con `area_id` = el Área —como área completa o por alguna de sus carpetas— |

La procedencia por turno (`conversation_messages.source_collection_ids`) **no** es un eje de esta
tabla y no bloquea el borrado: no lleva FK, y un turno que cita una colección borrada queda oculto
para todo lector (`conversation-persistence
§cada-turno-persiste-la-procedencia-por-carpeta-de-sus-citas`).

**Ninguna** fila de `level_area_access` es un eje: ni las del sujeto Admin, ni las cuyo sujeto es un
Nivel del Área, ni las de un Nivel de **otra** Área cuyo destino es el Área. Los valores
`acceso_propio` y `acceso_cruzado` MUST NOT existir en el conjunto cerrado del `code`.

**Contrato del 409.** El cuerpo MUST ser `application/problem+json` con
`type="https://mobeats.io/problems/area-in-use"`, `status=409`, un `detail` **fijo** (el mismo para
todos los ejes) y el miembro de extensión `code` con un valor del conjunto cerrado de la tabla más
`en_uso` (siete valores). MUST NOT incluir conteos, ids, nombres de usuario ni de conversación, ni el nombre de una
restricción de la base.

**Red de seguridad.** Si la evaluación de los ejes no ve un vínculo y el borrado lo encuentra por
integridad referencial, MUST responder 409 con el mismo contrato y MUST NOT responder 500: una
violación de `conversation_scope_entries_area_id_org_id_fkey` —la única restricción del conjunto de
FKs de conversación que reconoce el borrado de área (`_CONVERSATION_FOREIGN_KEYS`)— MUST responder
`code="conversaciones"` (las conversaciones
son visibles sólo para su dueño, así que la evaluación no ve las ajenas); cualquier otra violación de
FK MUST responder `code="en_uso"`. En ambos casos no queda nada borrado.

**Concurrencia.** Una escritura concurrente que cree un vínculo MUST NOT terminar ni en un Área
borrada con el vínculo huérfano ni en un 500: o el borrado responde 409, o el vínculo falla.

Si ningún eje aplica, MUST borrar en la misma transacción el Área, sus 3 carpetas, sus 3 Niveles,
sus subáreas (todas sin usuarios a esta altura), las filas de `platform_permission_grants` de esos
Niveles y **toda** fila de `level_area_access` que cumpla alguna de estas dos condiciones, y
responder 204:

- su sujeto es uno de los 3 Niveles del Área, sea cual sea su destino (el Área misma u otra); o
- su destino es el Área, sea cual sea su sujeto (el Admin o un Nivel de otra Área).

Las filas de `level_area_access` de un Nivel de otra Área cuyo destino **no** es el Área MUST NOT
tocarse, ni las del Admin sobre otras Áreas. Las filas cuyo sujeto es un Nivel del Área MUST
borrarse **antes** que los Niveles: la FK `level_area_access → area_levels` no declara `ON DELETE`.

**Qué pierde el usuario (declarado).** El borrado elimina configuración de **otras** Áreas: los
accesos que sus Niveles tenían sobre el Área borrada. No se recuperan al volver a crear un Área con
el mismo nombre. Ningún usuario pierde acceso resuelto a contenido que siga existiendo: nadie tiene
asignado un Nivel del Área (eje 1) y sus carpetas no tienen documentos (eje 4). La confirmación de
la UI MUST avisarlo (`areas-folders-levels §el-detalle-de-area-permite-eliminarla-y-explica-el-rechazo`).

**Oráculo declarado.** `code="conversaciones"` revela a quien tiene
`crear_editar_eliminar_areas` que existe al menos una conversación de alguien sobre el Área; no
revela cuántas, de quién ni su contenido. Se acepta: es el motivo que el usuario necesita para
entender el rechazo.

(Previously: el eje 6 decía *"existe alguna conversación que nombra una de sus carpetas o que tiene
al Área como scope `area`"* —la carpeta vía `conversations.collection_id`, columna retirada en
`consulta-multi-area-coleccion`, y el área vía `conversations.area_id`—, y la red de seguridad
nombraba "la FK de `conversations` hacia las carpetas o hacia el Área". Antes: ocho ejes, con
`acceso_propio` y `acceso_cruzado` en las posiciones 2 y 3, y el borrado sólo alcanzaba las filas de
`level_area_access` del sujeto Admin sobre el Área; y antes tres ejes, 409 sin motivo legible, sin
borrar subáreas y sin red de seguridad.)

#### Scenario: borrar un Área sin ningún uso responde 204 y no deja rastro

- **GIVEN** un Área recién creada, sin usuarios asignados y sin ninguna fila de `level_area_access`
  que la mencione salvo las del Admin
- **WHEN** `DELETE /areas/{id}`
- **THEN** HTTP 204, y el Área, sus carpetas, sus Niveles y los grants del Admin sobre ella ya no existen
- _Verificación pytest:_ `test_delete_areas_without_use_returns_204` (`test_areas_write_surface.py`) — EXISTENTE

#### Scenario: los accesos de nivel se borran con el Área, y sólo ésos

- **GIVEN** un Área `T` con un acceso de su Nivel 1 hacia `T` y uno de su Nivel 2 hacia otra Área
  `M`; un acceso de un Nivel de `M` hacia `T`; un acceso de ese mismo Nivel de `M` hacia una tercera
  Área `F`, y uno de otro Nivel de `M` hacia `M`; y las filas del Admin sobre las tres Áreas
- **WHEN** `DELETE /areas/{T}`, como `mobeats_app` bajo RLS
- **THEN** HTTP 204, y de `level_area_access` desaparecen **exactamente** los tres primeros accesos y
  las 3 filas del Admin sobre `T`
- **AND** siguen existiendo los accesos de `M` hacia `F` y hacia `M`, y las 6 filas del Admin sobre
  `M` y `F`
- _Verificación pytest (integración):_
  `test_delete_areas_deletes_the_level_grants_of_its_levels_and_those_targeting_it`
  (`test_areas_write_surface.py`)

#### Scenario: con accesos y un eje que sigue bloqueando, gana el eje y no se borra ningún acceso

- **GIVEN** un Área con un acceso propio, un acceso de otra Área que la apunta y un usuario asignado
- **WHEN** `DELETE /areas/{id}`
- **THEN** HTTP 409 con `code="usuario_asignado"`, y el conjunto de filas de `level_area_access` de
  la organización es idéntico al de antes
- _Verificación pytest (integración):_
  `test_delete_areas_with_grants_is_still_blocked_by_a_remaining_axis_and_keeps_them`
  (`test_areas_write_surface.py`)

#### Scenario: un Área con subáreas sin usuarios se borra junto con ellas

- **GIVEN** un Área sin uso con dos subáreas y ningún usuario apuntando a ellas
- **WHEN** `DELETE /areas/{id}`
- **THEN** HTTP 204, y ni el Área ni sus dos subáreas existen
- _Verificación pytest:_ `test_delete_areas_deletes_its_subareas_without_users`

#### Scenario: cada eje bloquea con su propio code y no borra nada

- **GIVEN** un Área cuyo único vínculo es el del eje `E` de la tabla (uno por caso, los seis; el eje
  6 probado con una selección que la nombra como área completa y con otra que nombra sólo una de sus
  carpetas)
- **WHEN** `DELETE /areas/{id}`
- **THEN** HTTP 409 con `code = E`, y el Área, sus carpetas, sus Niveles y sus subáreas siguen existiendo
- _Verificación pytest (integración, uno por eje):_ `test_delete_areas_blocked_by_assigned_user`
  (EXISTENTE), `test_delete_areas_blocked_by_a_subarea_with_users`,
  `test_delete_areas_blocked_by_a_linked_drive_folder`, `test_delete_areas_blocked_by_documents_even_soft_deleted`,
  `test_delete_areas_blocked_by_sync_state_or_history`,
  `test_delete_areas_blocked_by_a_selection_naming_one_of_its_folders` (**reapuntado** desde
  `test_delete_areas_blocked_by_an_own_conversation_in_its_folder`, cuyo fixture usaba
  `conversations.collection_id`) y `test_delete_areas_blocked_by_an_area_scoped_conversation`
  (**fixture modificado**: una entrada de área completa)

#### Scenario: con varios ejes, gana el de mayor prioridad

- **GIVEN** un Área con un usuario asignado, un link de Drive y un documento
- **WHEN** `DELETE /areas/{id}`
- **THEN** HTTP 409 con `code="usuario_asignado"`
- **AND** sin el usuario, el mismo caso responde `code="carpeta_drive"`
- _Verificación pytest:_ `test_delete_areas_reports_the_highest_priority_reason`

#### Scenario: una conversación ajena, invisible para el admin, bloquea por la red de seguridad

- **GIVEN** un Área cuya carpeta `P` es nombrada por la selección de una conversación de **otro**
  usuario, y otra Área nombrada como área completa por una conversación ajena
- **WHEN** el admin hace `DELETE /areas/{id}` sobre cada una
- **THEN** HTTP 409 con `code="conversaciones"` en las dos, sin 500, y nada fue borrado
- _Verificación pytest (integración, `mobeats_app` + RLS real — requiere Docker y
  `KB_REQUIRE_INTEGRATION=1`):_ `test_delete_areas_blocked_by_another_owners_conversation_via_the_foreign_key`
  — test EXISTENTE, **fixture modificado** (entradas de selección en vez de `collection_id`/`area_id`;
  mata al mutante que deja el nombre de la FK fuera del frozenset)

#### Scenario: un turno que cita una carpeta del Área no bloquea su borrado

- **GIVEN** un Área sin ningún uso de la tabla —ninguna selección la nombra y sus fuentes ya no
  existen, ni siquiera borradas lógicamente—, y un turno de una conversación General cuyo
  `source_collection_ids` incluye una de sus colecciones
- **WHEN** `DELETE /areas/{id}`
- **THEN** HTTP 204, y la lectura siguiente de esa conversación muestra el turno oculto
- _Verificación pytest (integración, requiere Docker y `KB_REQUIRE_INTEGRATION=1`):_
  `test_turn_provenance_does_not_block_area_deletion`

#### Scenario: una violación de FK no mapeada responde en_uso, nunca 500

- **GIVEN** una violación de FK durante el borrado cuya restricción no es
  `conversation_scope_entries_area_id_org_id_fkey`
- **WHEN** `DELETE /areas/{id}`
- **THEN** HTTP 409 con `code="en_uso"` y el `detail` fijo, sin el nombre de la restricción
- _Verificación pytest:_ `test_delete_areas_maps_an_unknown_foreign_key_violation_to_en_uso`

#### Scenario: el 409 lleva el type propio y un code del conjunto cerrado por HTTP

- **GIVEN** un Área bloqueada por cualquier eje
- **WHEN** `DELETE /areas/{id}` a través de la app con sus handlers registrados
- **THEN** HTTP 409, `type="https://mobeats.io/problems/area-in-use"`, `code` en el conjunto cerrado
- **AND** el cuerpo no contiene ningún número ni ningún id
- **AND** el conjunto cerrado tiene siete valores, en el orden de la tabla más `en_uso`, sin
  `acceso_propio` ni `acceso_cruzado`
- _Verificación pytest:_ `test_area_in_use_error_maps_to_409_with_its_type_and_code`
  (`tests/unit/test_rfc7807_handlers.py`; quitar el registro del handler MUST ponerlo en rojo) y
  `test_area_in_use_priority_lists_the_six_axes_in_spec_order` (`tests/unit/services/test_area_deletion.py`)

#### Scenario: las filas del Área quedan bloqueadas antes de evaluar los ejes

- **GIVEN** un Área sin uso
- **WHEN** `DELETE /areas/{id}` mientras se registran las sentencias SQL de la transacción
- **THEN** la sentencia que bloquea el Área, sus Niveles, sus subáreas y sus carpetas precede a la
  evaluación de los ejes y a todo `DELETE`
- _Verificación pytest (integración):_ `test_delete_areas_locks_its_rows_before_evaluating_use`
  (listener `before_cursor_execute`; la concurrencia real queda cubierta además por la red de seguridad)

#### Scenario: un area_id inexistente es 404, no 409

- **GIVEN** un administrador con el permiso
- **WHEN** `DELETE /areas/{id}` con un id que no existe
- **THEN** HTTP 404
- _Verificación pytest:_ `test_delete_areas_unknown_id_returns_404_not_409` (`test_areas_write_surface.py`) — EXISTENTE

#### Scenario: un area_id mal formado es 422, no 500

- **GIVEN** un administrador con el permiso
- **WHEN** `DELETE /areas/{id}` con un id que no es UUID
- **THEN** HTTP 422 que nombra `area_id`, sin abrir una sesión de base de datos
- _Verificación pytest:_ `test_delete_areas_malformed_area_id_returns_422_without_touching_the_database`
  (`tests/unit/test_areas_router.py`). El resto de las rutas con id en el path sigue la misma regla:
  `los-ids-de-ruta-de-areas-y-roles-son-uuid-en-el-borde`.

#### Scenario: un escritor concurrente espera los bloqueos del borrado

- **GIVEN** un `DELETE /areas/{id}` detenido después de su último `FOR UPDATE`, con la transacción abierta
- **WHEN** otra transacción, como `mobeats_app` bajo RLS, asigna un usuario a un Nivel de esa Área
- **THEN** esa transacción aparece esperando un bloqueo (`wait_event_type = 'Lock'` en
  `pg_stat_activity`, leído desde una conexión `AUTOCOMMIT`)
- **AND** si el borrado confirma (204), la asignación termina en violación de FK y ningún usuario
  queda en un Nivel inexistente; si el borrado se rechaza (409), la asignación se completa
- _Verificación pytest (integración):_ `test_delete_areas_makes_a_concurrent_writer_wait_for_its_row_locks`
  (`tests/integration/test_area_deletion.py`; quitar el `FOR UPDATE` MUST ponerlo en rojo)

### Requirement: subareas-crud-sin-impacto-de-acceso

`POST /areas/{area_id}/subareas` MUST autorizar con `require_org(crear_editar_subareas)`, aceptar
`{name: string}` y crear la Sub-área bajo esa Área. `PATCH /subareas/{subarea_id}` MUST autorizar
con el mismo permiso y aceptar únicamente `{name: string}` (UC-A3: alta y edición de nombre,
ninguna otra cosa). Un `area_id` o `subarea_id` inexistente o no visible bajo RLS MUST responder
404 en ambos.

**409 sólo para el nombre repetido.** `POST /areas/{area_id}/subareas` MUST responder 409 únicamente
ante la violación de unicidad `(org_id, area_id, name)` (SQLSTATE `23505`). Si el Área se borra entre
la lectura y el `INSERT` —un `DELETE /areas` concurrente—, la violación de la FK
`subareas_area_id_org_id_fkey` (`23503`) MUST responder **404**, no 409: no hay ningún nombre repetido
que buscar. Cualquier otra violación de integridad MUST seguir siendo un 500 y MUST NOT disfrazarse de
409 ni de 404. (Previously: todo `IntegrityError` del alta respondía 409 "ya existe una subárea con ese
nombre", también la carrera con el borrado del Área.)

`DELETE /subareas/{subarea_id}` MUST autorizar con el mismo permiso y MUST responder 204,
consistente con `subareas-son-informativas` (`areas-folders-levels`): borrar una Sub-área MUST NOT
cambiar ningún acceso resuelto. Cualquier usuario cuyo `subarea_id` apunte a la fila borrada MUST
quedar con `subarea_id = NULL` — nunca con una referencia colgante, y nunca bloqueando el borrado
por ese motivo (a diferencia de `DELETE /areas`, acá no hay grant que perder).

#### Scenario: crear una Sub-área devuelve 201

- **GIVEN** un administrador con `crear_editar_subareas` y el Área `Tecnología`
- **WHEN** `POST /areas/{id}/subareas` con `{"name": "Infraestructura"}`
- **THEN** HTTP 201 y la Sub-área queda creada bajo esa Área
- _Verificación pytest:_ `test_subareas_crud_create_returns_201` (`test_areas_write_surface.py`) — comparte propiedad con
  `test_post_subareas_creates_subarea_under_area`

#### Scenario: editar el nombre de una Sub-área devuelve 200

- **GIVEN** una Sub-área existente
- **WHEN** `PATCH /subareas/{id}` con `{"name": "Plataforma"}`
- **THEN** HTTP 200 y el nombre queda persistido
- _Verificación pytest:_ `test_subareas_crud_patch_returns_200` (`test_areas_write_surface.py`) — comparte propiedad con
  `test_patch_subareas_renames_the_subarea`

#### Scenario: borrar una Sub-área limpia la referencia de sus usuarios sin tocar su acceso

- **GIVEN** un usuario con `subarea_id` apuntando a una Sub-área, y su conjunto de accesos resuelto
- **WHEN** `DELETE /subareas/{id}`
- **THEN** HTTP 204, `GET /users` muestra a ese usuario con `subarea_id: null`
- **AND** su conjunto de accesos resuelto es idéntico antes y después del borrado
- _Verificación pytest:_ `test_subareas_crud_delete_clears_user_reference_without_touching_access` —
  comparte propiedad con `test_delete_subareas_clears_user_reference_without_changing_access`
  (`test_areas_write_surface.py`). **Corrección:** la cita previa apuntaba a
  `test_subarea_crud_does_not_change_resolved_access` (`areas-folders-levels`), que describe el
  escenario de CREAR/EDITAR una Sub-área, no el de BORRARLA — ese test no existe en el código y el
  escenario que sí cubre la propiedad de borrado es este

#### Scenario: sin el permiso, los tres verbos responden 403

- **GIVEN** un administrador sin `crear_editar_subareas`
- **WHEN** `POST`/`PATCH`/`DELETE` sobre Sub-áreas
- **THEN** HTTP 403 en los tres casos
- _Verificación pytest:_ `test_subareas_crud_without_permission_returns_403`
  (parametrizado sobre los 3 verbos)

#### Scenario: la subárea creada en carrera con el borrado del Área es 404, no 409

- **GIVEN** un `DELETE /areas/{id}` detenido con sus bloqueos tomados
- **WHEN** `POST /areas/{id}/subareas` espera esos bloqueos en su `INSERT` y el borrado confirma
- **THEN** el borrado responde 204 y el alta responde 404 `application/problem+json`, sin el nombre de
  la restricción
- _Verificación pytest (integración):_ `test_create_subarea_racing_an_area_delete_returns_404_not_409`
  (`tests/integration/test_area_deletion.py`); por unidad, `test_create_subarea_racing_an_area_delete_is_404_not_409`,
  `test_create_subarea_duplicate_name_is_409` y `test_create_subarea_reraises_any_other_integrity_error`
  (`tests/unit/test_areas_router.py`)

### Requirement: put-carpetas-vincula-o-cambia-el-link-de-drive

`PUT /areas/{area_id}/folders/{sensitivity}/link` MUST autorizar con
`require_org(vincular_carpetas_drive)`, aceptar `{drive_link: string}` con `sensitivity` en
`{P, R, C}`, y MUST **validar que el link sea accesible en Drive antes de persistirlo**: "accesible"
significa que la service account tiene **lectura efectiva** sobre la carpeta (UC-A2, decisión D5 del
ciclo `drive-shared-drive-sync`). Si la verificación falla, el endpoint MUST responder error en
formato `application/problem+json` y la carpeta MUST quedar **exactamente como estaba** — sin link
nuevo, y sin perder el link previo si ya tenía uno.

Cuando la verificación resulta exitosa, el endpoint MUST persistir, además del link tal como el
usuario lo escribió, la **identidad resuelta** de la carpeta (`driveId` y `folderId`): el link es
texto libre y no es un identificador estable, así que el motor de sync MUST NOT depender de
reparsearlo en cada corrida.

MUST poder invocarse sin restricción sobre una carpeta ya vinculada, para cambiar el link (UC-A2:
*"se puede cambiar la carpeta vinculada en cualquier momento sin restricción"*) — el mismo endpoint
sirve al modal "Vincular carpeta" y al modal "Editar carpeta" del Figma, porque la operación es
idéntica (upsert del link). Un `area_id` o una `sensitivity` fuera de `{P, R, C}` MUST responder
404/422, y esa validación MUST ocurrir **antes** de cualquier llamada a Drive.

La verificación MUST poder degradarse a advertencia sin bloquear el guardado **por configuración**,
sin revertir código (plan de rollback de la propuesta). El default MUST ser bloquear.

**Contrato del rechazo.** Cuando la verificación falla, el cuerpo MUST llevar
`type="https://mobeats.io/problems/drive-link-rejected"`, un `detail` **fijo** por motivo y el miembro
de extensión `code` con un valor de este conjunto cerrado:

| `code` | HTTP | Qué pasó |
|---|---|---|
| `not_parseable` | 422 | el texto no es un link de carpeta de Drive |
| `not_found` | 422 | la carpeta no existe o la service account no la ve |
| `access_denied` | 422 | la service account no tiene lectura sobre la carpeta |
| `credential_error` | 503 | falló la credencial propia: el link puede estar bien |
| `unavailable` | 503 | Drive no respondió (5xx, timeout, cuota); también el respaldo de un error de Drive sin clasificar |

422 significa que el cliente puede arreglar el link; 503, que no se pudo averiguar. El cuerpo MUST NOT
llevar el texto de Drive ni nada de la credencial. El rechazo MUST responderse con un handler propio y
MUST NOT pasar por el handler genérico de `HTTPException`, cuyo enmascaramiento del `detail` (422/503
llegan como `"HTTP Error"`) no se modifica. El frontend MUST traducir `code` a texto propio y MUST NOT
mostrar el `detail`; un `code` desconocido MUST mostrar el texto genérico. La `sensitivity` es un
`Literal["P","R","C"]` del path: su 422 lo produce la validación del borde y MUST nombrar el campo.
(Previously: `HTTPException(422|503)` con un texto en español que el handler genérico reemplazaba por
`"HTTP Error"` —hallazgo 63—, y el modal mostraba "HTTP 422: HTTP Error".)

**Un solo mapeo, sobre el rechazo original.** Los modales "Vincular carpeta" y "Editar carpeta"
MUST recibir el rechazo tal como lo produjo el cliente HTTP —con `status`, `problem` y la marca
`timeout`—: el contenedor MUST NOT envolverlo en un error nuevo, porque eso vuelve inalcanzable todo
mapeo. El texto lo arma un único módulo, por `type`: `drive-link-rejected` → el texto de su `code`;
`drive-folder-already-linked` → el texto de §put-carpetas-rechaza-una-carpeta-de-drive-ya-vinculada
(nombra Área y sensibilidad); sin respuesta (timeout) → *"No pudimos confirmar si el enlace se
guardó. Revisá la carpeta antes de volver a intentar."*, porque el vínculo pudo haberse guardado y
MUST NOT decirse que falló; cualquier otro error, incluido un 409 con otro `type`, → el texto
genérico del modal. (Previously: `AreaDetail` reemplazaba todo rechazo por "No se pudo vincular la
carpeta. Intentá de nuevo." —RELIABILITY-001—, así que ni el `code` ni el 409 ni el timeout
llegaban al modal.)

> **Scenario retirado el 2026-09-16** (ciclo `drive-shared-drive-sync`, tarea 2.4): *"no valida
> accesibilidad de Drive — declarado, no un bug"*. Su verificador
> `test_put_folder_link_does_not_call_drive_to_validate_the_link` existía y estaba vivo (la
> anotación "a crear" del spec estaba rancia); se **invirtió** a
> `test_put_folder_link_calls_drive_to_validate_the_link`. La prosa del requirement se reemplazó en
> el mismo commit: retirar sólo el scenario habría dejado vivo el `MUST NOT validar que el link sea
> accesible` de este mismo párrafo, o sea un delta parcial — el corpus igual de contradictorio, con
> la firma de haberlo arreglado.

#### Scenario: vincular una carpeta sin vínculo previo devuelve 200

- **GIVEN** el Área `Tecnología` con la carpeta `C` sin vincular, y un link legible por la service account
- **WHEN** `PUT /areas/{id}/folders/C/link` con `{"drive_link": "https://drive.google.com/..."}`
- **THEN** HTTP 200, y `GET /areas` refleja `folders_linked_count` incrementado en 1 para esa Área
- _Verificación pytest:_ `test_put_folder_link_creates_link_without_previous_value`
  (`test_areas_write_surface.py`) — inyecta un doble de `DrivePort` accesible y afirma que la
  verificación ocurrió

#### Scenario: cambiar el link de una carpeta ya vinculada no está restringido

- **GIVEN** la carpeta `C` ya vinculada a un link, y un link nuevo legible por la service account
- **WHEN** `PUT /areas/{id}/folders/C/link` con un link distinto
- **THEN** HTTP 200, y el link queda actualizado — `folders_linked_count` no cambia (ya contaba)
- _Verificación pytest:_ `test_put_folder_link_changes_an_already_linked_folder`
  (`test_areas_write_surface.py`): afirma además que los **dos** links pasaron por la verificación,
  no sólo el primero

#### Scenario: el link se verifica contra Drive antes de persistirse

- **GIVEN** un `drive_link` legible por la service account
- **WHEN** `PUT /areas/{id}/folders/P/link` responde 200
- **THEN** hubo exactamente una resolución del link contra el `DrivePort`
- _Verificación pytest:_ `test_put_folder_link_calls_drive_to_validate_the_link`
  (`test_areas_write_surface.py`)

#### Scenario: un link inaccesible para la service account NO se guarda

- **GIVEN** un `drive_link` sintácticamente válido sobre una carpeta que la service account no puede leer
- **WHEN** `PUT /areas/{id}/folders/P/link`
- **THEN** la respuesta es un error `application/problem+json`
- **AND** `GET /areas/{id}` muestra esa carpeta con `drive_link: null` y `linked: false`
- _Verificación pytest:_ `test_put_folder_link_rejects_a_link_the_service_account_cannot_read`
  (`test_areas_write_surface.py`)

#### Scenario: un link inaccesible no destruye el vínculo previo

- **GIVEN** la carpeta `R` ya vinculada y funcionando
- **WHEN** `PUT /areas/{id}/folders/R/link` con un link inaccesible
- **THEN** la respuesta es un error
- **AND** `GET /areas/{id}` sigue mostrando el link ANTERIOR intacto
- _Verificación pytest:_ `test_put_folder_link_failure_preserves_the_previous_link`
  (`test_areas_write_surface.py`)

#### Scenario: al vincular se persiste la identidad resuelta de la carpeta

- **GIVEN** un link accesible que resuelve a una unidad compartida y una carpeta concretas
- **WHEN** `PUT /areas/{id}/folders/C/link` responde 200
- **THEN** la carpeta queda con `driveId` y `folderId` persistidos y no vacíos
- _Verificación pytest:_ `test_put_folder_link_persists_the_resolved_drive_and_folder_identity`
  (`test_areas_write_surface.py`)

#### Scenario: la verificación se degrada a advertencia por configuración

- **GIVEN** `DRIVE_LINK_VALIDATION_ENFORCED` apagado y un link que Drive rechaza
- **WHEN** `PUT /areas/{id}/folders/P/link`
- **THEN** HTTP 200 y el link queda guardado sin identidad resuelta, con una advertencia en el log
- **AND** no se encola ninguna sincronización — sin identidad no hay carpeta que el job pueda leer
- _Verificación pytest:_ `test_put_folder_link_degrades_to_a_warning_when_validation_is_not_enforced`
  (`test_areas_write_surface.py`)

#### Scenario: una sensitivity fuera de P/R/C es 422 sin tocar Drive

- **GIVEN** un administrador con el permiso
- **WHEN** `PUT /areas/{id}/folders/X/link`
- **THEN** HTTP 422 cuyo `detail` nombra `sensitivity`
- **AND** no se realizó ninguna llamada a Drive
- _Verificación pytest:_ `test_put_folder_link_invalid_sensitivity_returns_422`
  (`test_areas_write_surface.py`)

#### Scenario: el rechazo de Drive lleva un type propio y un code cerrado

- **GIVEN** cada uno de los cinco errores tipados de Drive (`DriveLinkNotParseable`, `DriveNotFound`,
  `DriveAccessDenied`, `DriveCredentialError`, `DriveUnavailable`)
- **WHEN** `PUT /areas/{id}/folders/R/link`
- **THEN** 422, 422, 422, 503 y 503, con `type="https://mobeats.io/problems/drive-link-rejected"` y
  `code` igual a `not_parseable`, `not_found`, `access_denied`, `credential_error` y `unavailable`
- **AND** el cuerpo no contiene el texto que levantó Drive
- _Verificación pytest:_ `test_put_folder_link_drive_rejection_carries_type_and_code`
  (`test_areas_write_surface.py`, integración, 5 casos) y
  `test_drive_link_rejected_error_maps_to_its_status_type_and_code` (`tests/unit/test_rfc7807_handlers.py`;
  quitar el registro del handler MUST ponerlo en rojo)

#### Scenario: los modales de carpeta explican el rechazo con el code

- **GIVEN** un rechazo con `code="access_denied"` (o `unavailable` en el modal de edición)
- **WHEN** el Admin envía el link desde "Vincular carpeta" o "Editar carpeta"
- **THEN** el aviso dice el motivo en español y no contiene "HTTP Error"
- **AND** un `code` desconocido, o un `code` bajo otro `type`, muestra el texto genérico
- _Verificación vitest:_ `test_area_detail_link_folder_shows_the_reason_drive_rejected_the_link` (`AreaDetail.test.tsx`)
- _Verificación vitest:_ `test_area_detail_edit_folder_shows_the_reason_drive_rejected_the_link` (`AreaDetail.test.tsx`)
- _Verificación vitest:_ `test_link_folder_modal_shows_the_reason_drive_rejected_the_link` (`LinkFolderModal.test.tsx`)
- _Verificación vitest:_ `test_edit_folder_modal_shows_the_reason_drive_rejected_the_link` (`EditFolderModal.test.tsx`)
- _Verificación vitest:_ `test_drive_link_error_unknown_code_falls_back_to_the_generic_copy` (`driveLinkErrors.test.ts`)
- _Verificación vitest:_ `test_drive_link_error_ignores_a_code_under_another_problem_type` (`driveLinkErrors.test.ts`)

#### Scenario: el contenedor entrega al modal el rechazo original

- **GIVEN** el detalle de un Área con el hook real de vinculación y el cliente HTTP rechazando el `PUT`
- **WHEN** el Admin envía "Vincular carpeta" o "Editar carpeta"
- **THEN** el aviso es el del `type` y el `code` del rechazo, no "No se pudo vincular la carpeta.
  Intentá de nuevo." — volver a envolver el rechazo en el contenedor MUST ponerlo en rojo
- _Verificación vitest:_ `test_area_detail_link_folder_shows_the_reason_drive_rejected_the_link` (`AreaDetail.test.tsx`)
- _Verificación vitest:_ `test_area_detail_edit_folder_shows_the_reason_drive_rejected_the_link` (`AreaDetail.test.tsx`)
- _Verificación vitest:_ `test_area_detail_link_folder_other_errors_keep_the_generic_message` (`AreaDetail.test.tsx`)

#### Scenario: la carpeta de Drive ya vinculada se explica en los dos modales

- **GIVEN** el 409 `drive-folder-already-linked` con `linked_area_name: "Ventas"` y
  `linked_sensitivity: "confidencial"`
- **WHEN** el Admin envía "Vincular carpeta" o "Editar carpeta"
- **THEN** el aviso dice "Esa carpeta de Drive ya está vinculada a Ventas — Confidencial. Una carpeta
  de Drive solo puede estar vinculada una vez: usá otra carpeta." y no dice "Intentá de nuevo"
- **AND** un 409 con otro `type` muestra el texto genérico (por `type`, nunca por `status`)
- _Verificación vitest:_ `test_area_detail_link_folder_duplicate_names_where_the_drive_folder_is_linked` (`AreaDetail.test.tsx`)
- _Verificación vitest:_ `test_area_detail_edit_folder_duplicate_names_where_the_drive_folder_is_linked` (`AreaDetail.test.tsx`)
- _Verificación vitest:_ `test_folder_link_error_wins_over_the_callers_fallback` (`driveLinkErrors.test.ts`)
- _Verificación vitest:_ `test_folder_link_error_maps_by_type_not_by_status` (`driveLinkErrors.test.ts`)

#### Scenario: sin respuesta, el modal no afirma que el vínculo falló

- **GIVEN** el `PUT` que vence por timeout, sin respuesta del servidor
- **WHEN** el Admin envía "Vincular carpeta" o "Editar carpeta"
- **THEN** el aviso dice "No pudimos confirmar si el enlace se guardó…" y no el texto genérico de
  fallo del modal
- _Verificación vitest:_ `test_area_detail_link_folder_timeout_says_it_could_not_confirm_the_save` (`AreaDetail.test.tsx`)
- _Verificación vitest:_ `test_area_detail_edit_folder_timeout_says_it_could_not_confirm_the_save` (`AreaDetail.test.tsx`)
- _Verificación vitest:_ `test_drive_link_error_timeout_does_not_claim_the_link_was_not_saved` (`driveLinkErrors.test.ts`)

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
reintentar ni desvincular. Cualquier otro error sigue
§put-carpetas-vincula-o-cambia-el-link-de-drive: el rechazo de Drive por su `code`, el timeout con
su propio texto, y el resto con el texto genérico del modal.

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
- _Verificación vitest:_ `test_folder_link_error_maps_by_type_not_by_detail` (`driveLinkErrors.test.ts`)
- _Verificación vitest:_ `test_folder_link_error_maps_by_type_not_by_status` (`driveLinkErrors.test.ts`)

#### Scenario: sin la otra carpeta, la UI dice la causa sin nombrarla

- **GIVEN** el 409 con `type` propio y sin miembros de extensión
- **WHEN** se arma el texto
- **THEN** "Esa carpeta de Drive ya está vinculada a otra carpeta de la organización. …"
- _Verificación vitest:_ `test_folder_link_error_without_the_place_says_the_cause_without_naming_it`
  (`driveLinkErrors.test.ts`)

### Requirement: los-ids-de-ruta-de-areas-y-roles-son-uuid-en-el-borde

Todo parámetro de path `*_id` de las rutas de `api/routers/areas.py` y `api/routers/roles_permissions.py`
MUST declararse `uuid.UUID`, de modo que un id mal formado responda **422** en el borde —con un `detail`
que nombra el parámetro— y MUST NOT llegar a SQL, donde la columna `uuid` levantaba `DataError` (500).
Hacia SQL y hacia los modelos de respuesta que devuelven el id, el valor MUST viajar como texto
canónico. La dependencia de autorización corre **antes** que la validación del path: un llamante sin
el permiso MUST recibir 403 también con un id mal formado, así que la forma del id no revela nada.

Las rutas de `conversations.py`, `personal_projects.py` y `sources.py` quedan **fuera** a propósito:
fijan un 404 ante un id mal formado y tienen tests que lo sostienen.

La `sensitivity` de `PUT .../folders/{sensitivity}/link` y de los dos `PUT .../content-access/...` MUST
declararse `Literal["P","R","C"]`, con el mismo conjunto que `SENSITIVITY_BY_MATRIX_CODE`.

#### Scenario: un id mal formado es 422 que lo nombra, sin abrir sesión

- **GIVEN** un administrador con el permiso de cada ruta
- **WHEN** cualquiera de las rutas de Áreas, Sub-áreas, carpetas, accesos de contenido (Nivel y Admin),
  permisos de plataforma o configuración de Nivel recibe `not-a-uuid`, `123` o un UUID con un carácter
  de menos en un parámetro `*_id`
- **THEN** HTTP 422 `application/problem+json` cuyo `detail` nombra el parámetro, y no se abrió ninguna
  sesión de base de datos ni se usó Drive ni la cola
- _Verificación pytest:_ `test_area_routes_malformed_id_returns_422_without_touching_the_database`
  (`tests/unit/test_areas_router.py`, 12 rutas × 3 ids)

#### Scenario: sin el permiso, un id mal formado es 403

- **GIVEN** un Admin sin la clave de la ruta
- **WHEN** la misma ruta recibe un id mal formado
- **THEN** HTTP 403
- _Verificación pytest:_ `test_area_routes_malformed_id_without_permission_returns_403`

#### Scenario: ninguna ruta nueva puede volver a tipar un id como str

- **GIVEN** la tabla de rutas real de la app
- **WHEN** se recorren los parámetros `*_id` de las rutas de esos dos routers
- **THEN** todos son `uuid.UUID`, y se recorrieron al menos 13
- _Verificación pytest:_ `test_no_area_or_roles_route_types_an_id_path_param_as_str` y
  `test_matrix_sensitivity_code_matches_the_matrix_map` (`tests/unit/test_areas_router.py`)

### Requirement: una-escritura-de-grants-en-carrera-con-el-borrado-del-area-es-404

Los tres `PUT` que escriben grants —`.../content-access/{target_area_id}/{sensitivity}` de un Nivel,
`/admin/content-access/{target_area_id}/{sensitivity}` y `.../levels/{level_number}/platform-permissions`—
leen el Nivel y el Área destino **sin bloqueo** y después insertan. Si `DELETE /areas/{area_id}`
confirma en ese intervalo, o mientras el chequeo de FK del `INSERT` espera su `FOR UPDATE`, el `INSERT`
viola una FK. Esa violación MUST responder **404** `application/problem+json`, y MUST NOT responder 500,
**sólo** si es un `23503` sobre una de estas restricciones:

| Ruta | Restricciones |
|---|---|
| content-access de un Nivel | `level_area_access_area_id_org_id_fkey`, `level_area_access_subject_level_id_org_id_fkey` |
| content-access del Admin | `level_area_access_area_id_org_id_fkey` |
| platform-permissions | `platform_permission_grants_subject_level_id_org_id_fkey` |

Cualquier otra violación de integridad —otra FK, unicidad, un `CHECK`, o una FK sin nombre— MUST seguir
siendo un 500. El `try` MUST envolver a la transacción, de modo que cuando se responde el 404 ya hizo
rollback y no quedó nada escrito. El nombre de la restricción MUST NOT llegar al cliente.

Se descartó bloquear las lecturas con `FOR KEY SHARE`: con destino el Área propia se interbloquea con
el borrado, que bloquea el Área antes que sus Niveles mientras esta escritura bloquearía el Nivel antes
que el Área.

#### Scenario: la escritura de un grant en carrera con el borrado responde 404

- **GIVEN** un `DELETE /areas/{id}` detenido después de su último `FOR UPDATE`
- **WHEN** un `PUT` de content-access (con el Área borrada como destino, o como dueña del Nivel sujeto),
  de content-access del Admin (con su grant previo revocado, para que el `INSERT` ocurra) o de
  platform-permissions aparece esperando un bloqueo (`wait_event_type = 'Lock'`, leído desde una
  conexión `AUTOCOMMIT`) y el borrado confirma
- **THEN** el borrado responde 204 y el `PUT` responde 404 sin el nombre de la restricción
- _Verificación pytest (integración):_ `test_put_level_content_access_racing_an_area_delete_returns_404_not_500`
  (`target` y `subject`), `test_put_admin_content_access_racing_an_area_delete_returns_404_not_500` y
  `test_put_level_platform_permissions_racing_an_area_delete_returns_404_not_500`
  (`tests/integration/test_area_deletion.py`)

#### Scenario: otra violación de integridad sigue siendo 500

- **GIVEN** el `INSERT` de cualquiera de los tres `PUT` levanta `23505`, `23514`, un `23503` sobre otra
  restricción o un `23503` sin nombre
- **WHEN** se responde
- **THEN** HTTP 500; y cada restricción de la tabla, levantada sola, responde 404
- _Verificación pytest:_ `test_put_content_access_reraises_a_non_foreign_key_integrity_error` y
  `test_put_grant_maps_a_vanished_reference_to_404` (`tests/unit/test_areas_router.py`)

### Requirement: put-content-access-otorga-o-revoca-una-celda-de-un-nivel

`PUT /areas/{area_id}/levels/{level_number}/content-access/{target_area_id}/{sensitivity}` MUST
autorizar con `require_org(configurar_roles_y_permisos)` y aceptar `{granted: boolean}`. Es el
único endpoint que **escribe** `level_area_access` para un sujeto Nivel — hoy no existe ninguno, y
sin él la pantalla de "Roles y permisos" (`943:23176`) sólo puede leer la matriz que
`level-access-grants` sembró, nunca cambiarla. El mismo endpoint cubre las **dos** tablas de la
pantalla: `target_area_id == area_id` es "acceso a carpetas propias del área"; `target_area_id`
distinto es "acceso a otras áreas" — es la misma fila de `level_area_access`, con la misma clave
`(sujeto, área destino, sensibilidad)` que `level-access-grants` ya fija.

`granted: true` MUST crear la fila si no existe (no-op si ya existe); `granted: false` MUST borrar
la fila si existe (no-op si no existe) — nunca escribir una fila en `false` (§ MUST NOT
materializarse filas en `false`, `level-access-grants`). Un `area_id`/`level_number`/
`target_area_id` inexistente MUST responder 404; una `sensitivity` fuera de `{P, R, C}` MUST
responder 422.

#### Scenario: otorgar una celda crea la fila

- **GIVEN** el Nivel 1 de `Tecnología` sin ninguna fila de acceso a `Marketing`
- **WHEN** `PUT .../levels/1/content-access/{id de Marketing}/R` con `{"granted": true}`
- **THEN** HTTP 200, y existe exactamente 1 fila de `level_area_access` para ese sujeto y ese destino
- _Verificación pytest:_ `test_put_content_access_grants_a_cell_creates_the_row` —
  comparte propiedad con `test_missing_grant_row_means_no_access` (`level-access-grants`)

#### Scenario: revocar una celda borra la fila, no la deja en false

- **GIVEN** el Nivel 1 de `Tecnología` con una fila de acceso `R` a `Marketing`
- **WHEN** `PUT .../levels/1/content-access/{id de Marketing}/R` con `{"granted": false}`
- **THEN** HTTP 200, y no queda ninguna fila de `level_area_access` para ese sujeto y ese destino
- _Verificación pytest:_ `test_put_content_access_revoking_deletes_the_row` — comparte propiedad
  con `test_revoking_grant_deletes_the_row` (`level-access-grants`)

#### Scenario: otorgar la misma celda dos veces es idempotente

- **GIVEN** el Nivel 1 de `Tecnología` con acceso `P` ya otorgado a `Marketing`
- **WHEN** se repite `PUT .../levels/1/content-access/{id de Marketing}/P` con `{"granted": true}`
- **THEN** HTTP 200 en las dos llamadas, y sigue existiendo exactamente 1 fila para ese par
- _Verificación pytest:_ `test_put_content_access_granting_twice_is_idempotent`

#### Scenario: sin el permiso, 403

- **GIVEN** un administrador sin `configurar_roles_y_permisos`
- **WHEN** `PUT .../content-access/...`
- **THEN** HTTP 403
- _Verificación pytest:_ `test_put_content_access_without_permission_returns_403`

### Requirement: put-content-access-del-admin-otorga-o-revoca-una-celda

`PUT /admin/content-access/{target_area_id}/{sensitivity}` MUST autorizar con
`require_org(configurar_roles_y_permisos)` y aceptar `{granted: boolean}`, escribiendo filas de
`level_area_access` con `subject_kind = 'admin'` — el mismo mecanismo que
`put-content-access-otorga-o-revoca-una-celda-de-un-nivel`, pero para el sujeto Admin, que es único
y global (`el-admin-es-un-sujeto-de-la-misma-tabla-de-grants`, `level-access-grants`): destildar acá
afecta a todos los administradores a la vez, nunca a uno solo.

#### Scenario: destildar una sensibilidad al Admin cambia lo que el Admin recupera

- **GIVEN** un Admin con acceso por default a todas las áreas × P/R/C, y chunks `C` en `Tecnología`
- **WHEN** `PUT /admin/content-access/{id de Tecnología}/C` con `{"granted": false}`
- **AND** un administrador consulta sobre `Tecnología`
- **THEN** el conjunto de chunks devuelto NO contiene ningún chunk `C`
- _Verificación pytest:_ el mismo test citado en `level-access-grants` —
  `test_unchecking_admin_sensitivity_changes_retrieved_chunks`, ahora con este endpoint como el
  punto de entrada HTTP que lo ejercita

#### Scenario: el cambio afecta a todos los administradores

- **GIVEN** dos usuarios administradores
- **WHEN** uno de los dos hace `PUT /admin/content-access/{id}/R` con `{"granted": false}`
- **THEN** la resolución de accesos del otro administrador refleja el mismo cambio
- _Verificación pytest:_ mismo test citado en `level-access-grants` —
  `test_admin_grants_are_global_to_the_role`

### Requirement: put-platform-permissions-de-un-nivel

`PUT /areas/{area_id}/levels/{level_number}/platform-permissions` MUST autorizar con
`require_org(configurar_roles_y_permisos)` y aceptar el cuerpo con **exactamente** las 5 claves de
`cinco-permisos-de-plataforma-por-area-mas-nivel` (`level-access-grants`), cada una `boolean`.
`extra="forbid"` — un cuerpo con una clave desconocida o con una de las 6 claves de administración
MUST responder 422, no ignorarla en silencio (mismo criterio que `PATCH /users/{user_id}` con
`is_admin`). Escribe las 5 filas de `platform_permission_grants` de ese Nivel en una sola operación.

#### Scenario: actualizar los 5 permisos de un Nivel devuelve 200 con el estado resultante

- **GIVEN** el Nivel 2 de `Tecnología` con los 5 permisos en default (todos `true`)
- **WHEN** `PUT .../levels/2/platform-permissions` con `{"crear_proyectos": false, "compartir_conversaciones": true, "gestionar_fuentes_propias": true, "marcar_no_relevante": true, "ver_consumo": true}`
- **THEN** HTTP 200, y `crear_proyectos` queda `false` mientras los otros 4 quedan `true`
- _Verificación pytest:_ comparte propiedad con
  `test_revoking_one_platform_permission_leaves_the_other_four` (`level-access-grants`)

#### Scenario: un permiso de administración en el cuerpo es 422

- **GIVEN** un Nivel cualquiera
- **WHEN** `PUT .../platform-permissions` con `configurar_roles_y_permisos: true` entre las claves
- **THEN** HTTP 422, y ningún permiso del Nivel cambió
- _Verificación pytest:_ `test_put_platform_permissions_admin_key_in_body_returns_422`
  (`test_roles_permissions_write_surface.py`)

**Errata (corregida en la revisión post-apply, hallazgo `READ-002` del 4R):** la cita anterior
apuntaba a `test_admin_permission_cannot_be_granted_to_a_level` (`level-access-grants`), que es un
test de UNIDAD del resolver `is_permission_granted` — nunca invoca HTTP ni asevera un 422. El test
correcto para este escenario HTTP ya existía en el mismo archivo que otros tests que este spec cita
correctamente; solo faltaba usarlo.

#### Scenario: falta una de las 5 claves es 422

- **GIVEN** un Nivel cualquiera
- **WHEN** `PUT .../platform-permissions` con solo 4 de las 5 claves
- **THEN** HTTP 422 — el cuerpo declara el estado completo, no un patch parcial por clave
- _Verificación pytest:_ `test_put_platform_permissions_rejects_an_incomplete_body`

### Requirement: put-admin-permissions-globales-al-rol

`PUT /admin/permissions` MUST autorizar con `require_org(configurar_roles_y_permisos)` y aceptar
el cuerpo con **exactamente** las 6 claves de `seis-permisos-de-administracion-con-minimo-no-destildable`
(`level-access-grants`), cada una `boolean`. Es **un único conjunto global** para el rol Admin, no
uno por usuario administrador (mismo invariante que el contenido: destildar afecta a todos los
administradores). `extra="forbid"`: un cuerpo con una clave desconocida MUST responder 422.

**El permiso mínimo no destildable MUST NO ser una clave aceptada por este endpoint.** Por diseño
(`design.md` D5: *"el acceso a la pantalla de configuración de Admin es una constante del
resolver, no un grant"*) no existe ningún campo que lo represente: no hay forma de nombrarlo en el
payload para destildarlo, y el schema Pydantic lo garantiza estructuralmente en vez de por
disciplina de runtime.

#### Scenario: destildar un permiso de administración lo desactiva para todos los admins

- **GIVEN** los 6 permisos activados
- **WHEN** `PUT /admin/permissions` con `crear_editar_eliminar_areas: false` y el resto sin cambios
- **AND** otro administrador intenta crear un Área
- **THEN** la operación es rechazada con 403
- _Verificación pytest:_ comparte propiedad con `test_put_admin_permissions_disables_for_every_admin`
  (`test_roles_permissions_write_surface.py`): la fila que escribe es `subject_kind = 'admin'` sin
  columna por-usuario, así que "todos los admins" es un hecho estructural de la fila — no un 403
  de enforcement verificado end-to-end sobre `POST /areas` con un segundo admin real (mismo
  alcance que cita `level-access-grants` §seis-permisos-de-administracion-con-minimo-no-destildable
  para el escenario idéntico).

**Errata (corregida en la revisión post-apply, hallazgo `READ-001` del 4R):** la cita anterior
nombraba `test_disabled_admin_permission_blocks_the_action_for_all_admins`, que no existe en
ningún archivo del repo. La copia de este escenario en `level-access-grants` cita el test real
correcto y acota honestamente su alcance a "hecho estructural de la fila"; esta copia perdió esa
honestidad y afirmaba más de lo que el test citado verifica.

#### Scenario: un payload que intenta nombrar el permiso mínimo es 422, no un downgrade silencioso

- **GIVEN** los 6 permisos activados
- **WHEN** `PUT /admin/permissions` con una clave extra, p. ej. `acceso_configuracion_admin: false`,
  junto a las 6 válidas
- **THEN** HTTP 422, y ninguno de los 6 permisos cambió
- **AND** la pantalla de configuración de Admin sigue siendo alcanzable
- _Verificación pytest:_ `test_put_admin_permissions_rejects_an_unknown_key_impersonating_the_minimum`

### Requirement: get-configuracion-de-un-nivel

`GET /areas/{area_id}/levels/{level_number}` MUST autorizar con
`require_org(configurar_roles_y_permisos)` y devolver, para ese Nivel: sus 5 permisos de
plataforma, su acceso de contenido a su propia Área (P/R/C), y su acceso de contenido a otras
Áreas — esta última tabla **paginada y con búsqueda** por nombre de Área, tal como
`la-pantalla-de-acceso-a-otras-areas-escala-a-cien-areas` (`areas-folders-levels`) exige para la
lectura. Sin este endpoint, la pantalla `943:23176` no tiene de dónde leer lo que las escrituras de
arriba cambian.

La respuesta MUST incluir `area_name` (`string`): el nombre del Área del path, que la pantalla
usa como título. Viaja acá y NO se lee de `GET /areas/{area_id}` (`get-detalle-de-area`) porque ese
endpoint exige `crear_editar_eliminar_areas`, que es destildable: un Admin sin esa clave vería la
pantalla sin saber qué Área está configurando.

#### Scenario: la tabla de otras áreas pagina y busca contra este endpoint

- **GIVEN** una organización con 100 Áreas y el Nivel 2 de `Tecnología` con accesos dispersos
- **WHEN** `GET /areas/{id}/levels/2?search=Comercial&page=1`
- **THEN** HTTP 200 con una página acotada, filtrada por nombre, no las 100 filas
- _Verificación pytest:_ comparte propiedad con `renders a paginated page instead of all 100 areas`
  y `search filters the other-areas table by name` (`areas-folders-levels`, tests de frontend que
  consumen este endpoint)

#### Scenario: un Nivel recién creado devuelve los 5 permisos en default y cero accesos

- **GIVEN** un Área recién creada
- **WHEN** `GET /areas/{id}/levels/1`
- **THEN** HTTP 200, los 5 permisos de plataforma en `true`, acceso propio en `{}` (ninguna
  sensibilidad) y la tabla de otras áreas vacía
- _Verificación pytest:_ `test_get_level_config_returns_defaults_for_a_fresh_level`

#### Scenario: la respuesta nombra el Área que configura

- **GIVEN** las Áreas `Tecnologia` y `Marketing`
- **WHEN** `GET /areas/{id de Tecnologia}/levels/2`
- **THEN** HTTP 200 con `area_name` igual a `Tecnologia`
- _Verificación pytest:_ `test_get_level_config_names_the_area_it_configures`; en frontend,
  `test_role_area_detail_titles_the_screen_with_the_area_name`

### Requirement: get-detalle-de-area

`GET /areas/{area_id}` MUST devolver el detalle que la pantalla de detalle de Área necesita y que el
catálogo NO lleva: por cada una de las **3 carpetas fijas**, su `sensitivity`, su `drive_link`
(`string | null`) y el booleano `linked` derivado; más `id`, `name` y las sub-áreas del Área.

> **Este requirement cierra una referencia colgada que dejó la propia fase de spec de PR6.** El
> requirement `get-areas` (arriba) excluye el detalle por carpeta y lo difiere a *"el endpoint de
> detalle de Área"* — un endpoint que nunca se especificó ni se construyó. El agente de `PR6-A-FE`
> lo reportó al implementar `AreaDetail`: sin este endpoint la pantalla no tiene de dónde sacar el
> estado por carpeta, y **derivarlo de `folders_linked_count` seria inventar el dato** (el conteo
> dice cuántas, no cuáles). Es la clase MUST-colgado, esta vez introducida por el propio ciclo.

**Gate**: `require_org("crear_editar_eliminar_areas")`. Es el permiso de la superficie que esta
lectura sirve —la pantalla de administración de Áreas—, siguiendo el precedente de `get-areas`, que
se gatea con el permiso de la operación a la que alimenta y no con uno de lectura genérico.

`drive_link` MUST ser `string | null` y **NUNCA opcional**: opcional vuelve indistinguible "no está
vinculada" de "el servidor no mandó el campo", que es la misma razón por la que `project_id` no es
opcional en la proyección de conversaciones.

Las 3 carpetas MUST venir **siempre las 3**, incluso sin vincular. `areas-folders-levels` fija que
una carpeta sin vincular no es estado de error, así que omitirla haría desaparecer de la pantalla
justo el caso que hay que poder resolver.

#### Scenario: el detalle trae las tres carpetas con su estado real

- **GIVEN** un Área con `Restringido` vinculada y `Público interno` / `Confidencial` sin vincular
- **WHEN** `GET /areas/{area_id}` con `crear_editar_eliminar_areas`
- **THEN** HTTP 200 con **exactamente 3** entradas de carpeta
- **AND** la de `Restringido` trae `drive_link` no nulo y `linked: true`
- **AND** las otras dos traen `drive_link: null` y `linked: false`
- _Verificación pytest:_ `test_get_area_detail_returns_three_folders_with_real_link_state`

#### Scenario: un Área recién creada trae las tres carpetas sin vincular

- **GIVEN** un Área creada por `POST /areas`, sin ningún link
- **WHEN** `GET /areas/{area_id}`
- **THEN** las 3 entradas vienen con `linked: false`, y **ninguna se omite**
- _Verificación pytest:_ `test_get_area_detail_of_a_fresh_area_lists_three_unlinked_folders`

#### Scenario: sin el permiso, 403

- **GIVEN** un sujeto sin `crear_editar_eliminar_areas`
- **WHEN** `GET /areas/{area_id}`
- **THEN** HTTP 403
- _Verificación pytest:_ `test_get_area_detail_without_permission_returns_403`

#### Scenario: un Área inexistente es 404

- **WHEN** `GET /areas/{area_id}` con un uuid que no existe
- **THEN** HTTP 404
- _Verificación pytest:_ `test_get_area_detail_unknown_area_returns_404`

### Requirement: get-permisos-de-administracion

`GET /admin/permissions` MUST autorizar **solo** con la condición de ser el sujeto Admin (el
permiso mínimo no destildable, § `design.md` D5) — MUST NOT exigir además ninguno de los 11
permisos nombrados.

> **La razón anterior era FALSA y se corrige acá (2026-09-06).** Decía que exigir
> `configurar_roles_y_permisos` para leer esta pantalla *"reabriría exactamente el bloqueo total que
> el permiso mínimo existe para evitar"*. **Eso hoy no puede pasar**: D5 hace ese permiso
> incondicional, y `resolve_admin_permissions` lo agrega a todo Admin exista o no su fila
> (`granted = set(granted_keys) | {MINIMUM_ADMIN_PERMISSION_KEY}`). O sea que
> `require_org(configurar_roles_y_permisos)` se reduce **exactamente** a `is_admin`, y las dos
> guardas son hoy indistinguibles para cualquier sujeto. El orquestador verificó esto leyendo el
> resolver, dedujo que la exención no compraba nada, cambió el endpoint a `require_org(...)` — y
> este MUST NOT lo refutó. Se revirtió.
>
> **La razón VERDADERA es un desacople, no un bloqueo.** El MUST NOT existe para que esta lectura
> NO quede atada a una clave nombrada, de modo que la pantalla siga siendo alcanzable **si D5
> cambia** y el mínimo se vuelve destildable. Con la guarda por factory, ese cambio dejaría afuera
> justo al Admin que el mínimo protege, y el defecto aparecería lejos de acá. Con `is_admin`
> inline, no.
>
> Se deja escrito porque una razón falsa en un requirement es peor que ninguna: invita a
> "arreglar" el código que la contradice, que es exactamente lo que estuvo por pasar.

#### Scenario: un Admin con todo lo demás destildado sigue pudiendo leer esta pantalla

- **GIVEN** un Admin con los otros 5 permisos de administración destildados
- **WHEN** `GET /admin/permissions`
- **THEN** HTTP 200, con los 6 permisos y su estado actual
- _Verificación pytest:_ comparte propiedad con
  `test_admin_config_screen_reachable_with_all_other_permissions_off` (`level-access-grants`)

#### Scenario: un sujeto Nivel, no Admin, no puede leer esta pantalla

- **GIVEN** un usuario cuyo sujeto es Área+Nivel, no Admin
- **WHEN** `GET /admin/permissions`
- **THEN** HTTP 403
- _Verificación pytest:_ `test_get_admin_permissions_rejects_a_non_admin_subject`

### Requirement: las-rutas-de-proyecto-personal-no-viven-bajo-el-namespace-de-coleccion

(Agregado por `adr-040-rename-restante`.)

Ninguna ruta de `api/routers/personal_projects.py` (prefijo `/personal-projects/`) MUST coincidir
con, ni quedar anidada bajo, el prefijo `/collections/` que este cambio introduce para el recurso
de colección. Es la propiedad que un rename ingenuo pondría en riesgo de volverse trivial: antes
del rename, "proyecto personal" y "colección" ya usaban palabras distintas en el path
(`/personal-projects/` vs `/projects/`) por construcción; este requirement existe para que, tras
mover la colección a `/collections/`, no se reintroduzca sin querer un alias o una ruta de
colección bajo `/projects/` que vuelva a coincidir con el prefijo de proyecto personal.

#### Scenario: ninguna ruta de colección usa el prefijo de proyecto personal

- **GIVEN** la app FastAPI después de este cambio
- **WHEN** se enumeran las rutas cuyo path empieza con `/personal-projects/`
- **THEN** las 7 rutas son exactamente las de `personal_projects.py`, ninguna es de `sources` ni de
  ningún otro recurso de colección
- _Verificación pytest:_ `test_personal_projects_do_not_live_under_the_collection_namespace`
  (`tests/unit/test_personal_projects_endpoint.py:136`)

#### Scenario: el path-param de proyecto personal no resuelve como collection_id

Control cruzado con `rbac-authorization
§el-resolver-de-collection-id-no-comparte-clave-de-path-con-otra-ruta` (mismo cambio): la
propiedad de namespace de arriba no alcanza sola si el resolver de autorización lee por nombre de
parámetro en vez de por prefijo de ruta.

- **GIVEN** una request a `/personal-projects/{project_id}`
- **WHEN** se resuelve qué valor extraería el resolver de `collection_id`
- **THEN** ningún valor se extrae — el path-param se llama `project_id`, no `collection_id`
- _Verificación pytest:_ ver `rbac-authorization
  §el-resolver-de-collection-id-no-comparte-clave-de-path-con-otra-ruta`, mismo verificador, no se
  duplica

### Requirement: vincular-una-carpeta-encola-su-sincronizacion-inicial

Cuando `PUT /areas/{area_id}/folders/{sensitivity}/link` valida el link con éxito y persiste la
identidad resuelta (`driveId`/`folderId`), MUST encolar la **sincronización inicial** de esa carpeta.
El disparo es del lado del servidor y lo produce el alta del vínculo; NO es una acción de sync
explícita del usuario, y este ciclo sigue sin exponer ningún endpoint ni control de disparo manual.

Sin este encolado, vincular una carpeta no produce ningún efecto observable hasta el siguiente tick
del cron, y el Admin no puede distinguir *"funcionó y todavía no corrió"* de *"no funcionó"*.

El orden es normativo y no es un detalle de implementación:

1. La validación contra Drive MUST ocurrir **antes** del encolado. Un link rechazado MUST NOT encolar
   nada — ni un job que después falle, ni uno que se cancele: cero jobs.
2. El encolado MUST ocurrir **después** de que la persistencia del vínculo esté confirmada. El job
   MUST NOT poder observar la carpeta sin su identidad resuelta.

Re-vincular una carpeta que ya tenía link MUST encolar de nuevo, **incluso si la identidad resuelta
no cambió**: es una acción explícita del Admin y el encolado es idempotente (el motor deduplica por
identidad de archivo y por hash de contenido, así que una carpeta sin cambios no reingesta nada). Si
la identidad **sí** cambió, el encolado MUST apuntar a la carpeta nueva, y el contenido ya ingerido
desde la anterior MUST NOT borrarse por el re-vínculo.

Un fallo del encolado MUST NOT revertir el vínculo ni convertir la respuesta en error: el vínculo ya
está verificado y persistido. La carpeta MUST quedar con estado de sincronización **pendiente**, y el
cron MUST recogerla en su siguiente corrida. Perder el atajo MUST NOT perder el vínculo.

El flag de configuración que apaga el sync MUST apagar también este encolado (ver `queue-arq`): es
la palanca de rollback del ciclo, y un encolado que la ignora la deja a medias. Con el sync apagado,
el endpoint MUST seguir validando y persistiendo el vínculo, y la carpeta MUST quedar **pendiente**.

#### Scenario: un vínculo exitoso encola la sincronización inicial

- **GIVEN** un `drive_link` legible por la service account sobre una carpeta sin vincular
- **WHEN** `PUT /areas/{id}/folders/C/link` responde 200
- **THEN** existe exactamente un job de sincronización inicial encolado para esa carpeta
- _Verificación pytest:_ `test_put_folder_link_enqueues_the_initial_sync_on_success`

#### Scenario: un link inaccesible no encola ningún job

- **GIVEN** un `drive_link` que la service account no puede leer
- **WHEN** `PUT /areas/{id}/folders/C/link` responde con error
- **THEN** la cantidad de jobs de sincronización encolados es **cero**
- _Verificación pytest:_ `test_put_folder_link_enqueues_nothing_when_validation_fails`

#### Scenario: el job nunca observa la carpeta sin identidad resuelta

- **GIVEN** un vínculo exitoso cuyo job de sincronización inicial arranca inmediatamente
- **WHEN** el job lee la carpeta que lo originó
- **THEN** encuentra `driveId` y `folderId` no nulos
- _Verificación pytest:_ `test_initial_sync_job_never_sees_the_folder_without_resolved_identity`

#### Scenario: re-vincular con el mismo link vuelve a encolar y no reingesta nada

- **GIVEN** una carpeta ya vinculada y ya sincronizada, sin cambios en Drive
- **WHEN** `PUT /areas/{id}/folders/C/link` con el mismo link responde 200
- **THEN** se encola una sincronización inicial nueva
- **AND** al ejecutarse no reingesta ninguna fuente ni soft-deletea ningún chunk
- _Verificación pytest:_ `test_relinking_the_same_folder_enqueues_again_without_reingesting`

#### Scenario: re-vincular a otra carpeta no borra lo ingerido de la anterior

- **GIVEN** una carpeta vinculada con fuentes ya ingeridas
- **WHEN** se la re-vincula a un link que resuelve a otra `folderId` y el job corre
- **THEN** las fuentes de la carpeta anterior siguen existiendo con sus chunks consultables
- _Verificación pytest:_ `test_relinking_to_a_different_folder_keeps_the_previously_ingested_content`

#### Scenario: un fallo al encolar no revierte el vínculo

- **GIVEN** una cola que rechaza el encolado
- **WHEN** `PUT /areas/{id}/folders/C/link` con un link válido
- **THEN** la respuesta es 200 y la carpeta queda vinculada con su identidad resuelta
- **AND** su estado de sincronización es **pendiente**
- _Verificación pytest:_ `test_put_folder_link_keeps_the_link_when_enqueueing_fails`

### Requirement: el-listado-de-fuentes-expone-estado-de-sync-y-ruta-relativa

Los ítems de la respuesta de `GET /collections/{collection_id}/sources` MUST incluir, por cada
fuente, su **estado de sincronización** tomado de un conjunto cerrado y predefinido de valores
(como mínimo: sincronizada, pendiente, suspendida por movimiento, acceso perdido, error de ingesta)
y, cuando la fuente proviene de Drive, su **ruta relativa almacenada completa**. Una fuente que no
proviene de Drive MUST reportar un valor del mismo conjunto cerrado que la identifique como no
sincronizada, nunca `null` ambiguo ni texto libre.

La respuesta MUST NOT incluir el diagnóstico crudo de Drive, ni identificadores de credencial, ni
ningún valor de configuración de la service account.

Este ciclo NO agrega ningún endpoint de **disparo** de sincronización: el motor corre por cron. Un
control de "sincronizar ahora" pertenece al nivel de carpeta y queda fuera de alcance. La
prohibición vale para **toda** ruta de la app cuyo path hable de sincronizar, no sólo para las que
están bajo `sources` o `collections`.
(Previously: el barrido de disparo se acotaba a rutas bajo `sources` o `collections`; la bitácora
bare `GET /drive-sync-events` queda fuera de ese acote y el ancla de no vacuidad nombraba la ruta
retirada.)

#### Scenario: cada fuente reporta un estado de sync del conjunto cerrado

- **GIVEN** una collection con fuentes de Drive en distintos estados y una fuente manual
- **WHEN** `GET /collections/{collection_id}/sources`
- **THEN** cada ítem trae un estado de sync perteneciente al conjunto cerrado
- **AND** la fuente manual reporta el valor "no sincronizada", no `null`
- _Verificación pytest:_ `test_list_sources_reports_a_closed_set_sync_status_for_every_source`

#### Scenario: la respuesta no filtra diagnóstico ni configuración de la credencial

- **GIVEN** una fuente de Drive en estado de error con diagnóstico crudo almacenado
- **WHEN** `GET /collections/{collection_id}/sources`
- **THEN** el cuerpo no contiene el diagnóstico crudo ni el email de la service account ni ningún valor de configuración de la credencial
- _Verificación pytest:_ `test_list_sources_never_leaks_drive_diagnostics_or_credential_config`

#### Scenario: no existe endpoint de disparo de sync

- **GIVEN** el esquema OpenAPI generado
- **WHEN** se buscan rutas de disparo de sincronización en **cualquier** path que hable de sincronizar
- **THEN** no existe ninguna
- **AND** el barrido alcanza `GET /drive-sync-events` (ancla de no vacuidad)
- _Verificación pytest:_ `test_openapi_exposes_no_manual_sync_trigger_endpoint` — **EXISTENTE**, cambia
  (`tests/unit/test_list_sources_endpoint.py`). Barre por **métodos de escritura**, no por
  substring de la ruta: el requirement habla de *disparar*, y un `GET` de solo lectura bajo
  una ruta que dice `sync` no dispara nada.

### Requirement: get-bitacora-de-sincronizacion-por-coleccion-paginada-por-keyset

MUST existir `GET /drive-sync-events`, de **sólo lectura**, que devuelva la bitácora de sincronización
de Drive de **una o varias** colecciones, más recientes primero. Las colecciones viajan como parámetro
de query repetido y **requerido**: `?collection_id=a&collection_id=b`. La ruta colección-scopeada
`GET /collections/{collection_id}/drive-sync-events` **MUST NOT** seguir registrada: hay una sola ruta
y una sola forma de autorizar esta lectura.

**Autorización.** MUST autorizar con el control de **sujeto Admin sobre un conjunto de colecciones**
(`require_admin_subject_many()`, `la-superficie-de-fuentes-y-de-bitacora-exige-el-sujeto-admin`):
**cada** id de la lista MUST estar en el conjunto resuelto del llamante **y** el llamante MUST ser el
sujeto Admin. Un id fuera del conjunto, un id en blanco o la lista vacía MUST responder 403, **nunca**
una intersección silenciosa que devuelva los eventos del resto. Un id repetido cuenta una sola vez, y
cada evento MUST salir una sola vez. El listado MUST usar el conjunto que devuelve la decisión de
autorización, no la query cruda. **MUST NOT** introducirse ninguna clave de permiso nueva.

**Tope.** La lista MUST tener un techo duro de **50** ids por request; por encima, MUST responder 422.

**Orden de respuestas.** 401 → 403 → 422. Ninguna validación de forma de la query (tope de ids,
`limit`, cursor) MUST decidirse antes que la autorización: la forma de un request no se revela a quien
no está autorizado.
(Previously: `GET /collections/{collection_id}/drive-sync-events`, una colección por request, con
`require_admin_subject()`; la ruta MUST era colección-scopeada y MUST NOT bare, *"que es la condición
bajo la cual el guardrail de rutas protegidas del repo la cubre"*. Esa condición era un **medio**: el
fin —que ninguna ruta de colecciones quede sin guard— lo sostienen ahora los guards de
`la-superficie-de-fuentes-y-de-bitacora-exige-el-sujeto-admin` y de
`require-org-para-endpoints-de-alcance-organizacion`, extendidos en el mismo commit que la ruta.)

> **El bucket sin colección.** Con `unattributed=true` la respuesta incluye los eventos cuyo
> `collection_id` es nulo, y esos son de **alcance ORGANIZACIÓN**, no de las colecciones pedidas:
> quedan acotados sólo por RLS y **no dependen de la selección**. La selección MUST autorizarse
> completa igual: un id ajeno en la lista es 403 también con `unattributed=true`. Con el control de
> sujeto Admin la exposición del bucket queda cerrada: sólo lo ve el Admin, que ya alcanza toda la
> organización por sus grants.
> (Previously: la colección del path era el alcance de autorización del bucket.)

**Paginación.** MUST nacer paginada, y la paginación MUST ser **por keyset**, no por `OFFSET`. El
motivo es normativo porque distingue dos implementaciones que se ven iguales: bajo inserciones
concurrentes —que es el estado normal de esta tabla— `OFFSET` **saltea y duplica filas entre
páginas**, mientras que el keyset ordena por la misma clave compuesta del índice y no puede. El
orden MUST incluir un **desempate monótono por fila**, porque un lote multi-fila comparte el mismo
instante y sin desempate el borde de página es ambiguo.

**Una sola secuencia sobre varias colecciones.** Con varias colecciones, la respuesta MUST ser **una**
secuencia ordenada por `(occurred_at, seq)` descendente, global a las colecciones pedidas: el
desempate MUST valer también **entre** colecciones, con el mismo instante en dos de ellas. El cursor
MUST ser el mismo y MUST poder continuar la secuencia sin perder ni duplicar filas. **Con una sola
colección, las páginas MUST ser idénticas a las de la ruta retirada.**

**Plan.** Listar varias colecciones **MUST NOT** ordenar la tabla: sobre el statement que se ejecuta,
el plan MUST recorrer el índice de listado **una vez por colección**, con un límite por colección, y el
único ordenamiento permitido es el de a lo sumo `limit+1` filas por colección. Con filtro por archivo,
el plan MUST NOT tener `Seq Scan`.

El cursor MUST ser **opaco** y MUST validarse: un cursor malformado MUST responder 422 y
**MUST NOT** degradarse a "desde el principio" —degradar devuelve resultados plausibles y falsos—.
El cursor MUST viajar a SQL como parámetro decodificado, nunca interpolado.

El tamaño de página MUST tener default y **techo duro** validados por el esquema.

**Sin total.** La respuesta **MUST NOT** incluir un conteo total ni un estimado: un `COUNT(*)` sobre
la tabla más grande del sistema es justamente la consulta que se degrada, y un total estimado es un
número que miente. La respuesta lleva la página y un cursor de continuación, que es `null` cuando no
hay más.

**Filtro por archivo.** MUST aceptar un filtro opcional por identificador de archivo de Drive, que
devuelve **la historia de ese archivo** en las colecciones pedidas, con la misma forma de respuesta y
la misma paginación. Es la pregunta natural desde la pantalla de fuentes y el índice del diseño ya la
habilita.

La respuesta **MUST NOT** incluir identificadores de credencial ni valores de configuración de la
service account, con el mismo criterio que el listado de fuentes.

#### Scenario: la primera página devuelve el tope pedido y un cursor de continuación

- **GIVEN** una colección con más eventos que el tamaño de página pedido
- **WHEN** `GET /drive-sync-events?collection_id={id}&limit=50`
- **THEN** devuelve 50 eventos, más recientes primero, y un cursor de continuación no nulo
- _Verificación pytest:_ `test_list_drive_sync_events_returns_the_first_keyset_page` — **EXISTENTE**, reapuntado a la ruta nueva

#### Scenario: con una sola colección, las páginas son las de antes

- **GIVEN** los tests de listado de una colección, con sus datos y sus aserciones
- **WHEN** se llaman con la lista de un solo id
- **THEN** pasan **sin cambiar ninguna aserción**
- _Verificación pytest:_ los de `test_drive_sync_event_log_listing.py` que hoy listan una colección —`test_keyset_page_boundary_neither_duplicates_nor_drops_rows_sharing_a_timestamp`, `test_the_page_boundary_holds_when_the_filter_changes_the_plan`, `test_the_page_is_ordered_newest_first_across_the_boundary`, `test_a_page_that_exhausts_the_log_carries_no_cursor`, `test_the_listing_never_leaves_its_collection`, `test_event_log_order_does_not_follow_last_seen_at`, `test_drive_sync_events_can_be_filtered_by_file_id`— **EXISTENTES**, migrados a la lista de un id

#### Scenario: varias colecciones salen en una sola secuencia

- **GIVEN** eventos en las colecciones A, B y C, y una petición por A y B
- **WHEN** se recorre la bitácora página por página
- **THEN** cada evento de A y de B sale exactamente una vez, en orden `(occurred_at, seq)` descendente
- **AND** ningún evento de C aparece
- _Verificación pytest:_ `test_the_listing_merges_several_collections_into_one_keyset_sequence` y `test_the_listing_never_returns_a_collection_that_was_not_asked_for` — **EXISTENTE** (integración)

#### Scenario: los empates entre colecciones se desempatan sin perder filas

- **GIVEN** un lote que alterna A, B, A, B con el mismo instante, más filas empatadas por colección que el `limit`
- **WHEN** se recorre todo con el cursor
- **THEN** cada fila sale una vez y `seq` es estrictamente descendente dentro del instante
- _Verificación pytest:_ `test_ties_across_collections_are_broken_by_seq_and_each_row_appears_once` — **EXISTENTE** (integración; mata quitar `seq` del orden interno o del externo)

#### Scenario: la segunda página sigue a la primera entre colecciones

- **GIVEN** eventos de A y B intercalados en el tiempo
- **WHEN** se pide la página 2 con el cursor de la 1
- **THEN** su primer evento es el siguiente, en la secuencia global, al último de la página 1
- _Verificación pytest:_ `test_the_second_page_continues_the_first_across_collections` — **EXISTENTE** (integración)

#### Scenario: el plan recorre el índice por colección y no ordena la tabla

- **GIVEN** una org propia con volumen, varias colecciones, y el mismo string SQL que se ejecuta
- **WHEN** se corre `EXPLAIN (ANALYZE, FORMAT JSON)` sin filtro de archivo
- **THEN** hay un límite interno con `Actual Loops` igual a la cantidad de colecciones y a lo sumo `limit+1` filas por vuelta, sobre el índice de listado
- **AND** no hay `Seq Scan`, y el único `Sort` está encima de la unión de ramas
- _Verificación pytest:_ `test_the_multi_collection_listing_walks_the_index_once_per_branch` — **EXISTENTE** (integración; es el único que mata quitar el `LIMIT` por rama, equivalente en resultados)

#### Scenario: con filtro por archivo, el plan tampoco barre la tabla

- **GIVEN** el mismo montaje, con filtro por un archivo con historia en A y en B
- **WHEN** se corre el `EXPLAIN (ANALYZE, FORMAT JSON)` del string que se ejecuta
- **THEN** no hay `Seq Scan`, y la historia de las dos colecciones sale completa
- _Verificación pytest:_ `test_the_multi_collection_file_filter_never_seq_scans` y `test_the_file_filter_spans_every_selected_collection` — **EXISTENTE** (integración)

#### Scenario: el borde de página no duplica ni pierde filas con el mismo instante

- **GIVEN** tres eventos escritos en un mismo lote, con idéntico instante
- **WHEN** se piden dos páginas de a dos usando el cursor devuelto
- **THEN** las dos páginas contienen los tres eventos, cada uno exactamente una vez
- _Verificación pytest:_ `test_keyset_page_boundary_neither_duplicates_nor_drops_rows_sharing_a_timestamp` — **EXISTENTE**
  (mata al mutante que saca el desempate del `ORDER BY` o del predicado)

#### Scenario: un cursor malformado es 422, nunca "desde el principio"

- **GIVEN** un valor de cursor que no decodifica
- **WHEN** se pide la bitácora con él
- **THEN** responde 422
- **AND** no devuelve la primera página
- _Verificación pytest:_ `test_malformed_cursor_returns_422_instead_of_restarting_the_listing` — **EXISTENTE**

#### Scenario: el tamaño de página tiene techo duro

- **GIVEN** una petición con un tamaño de página por encima del máximo
- **WHEN** se llama al endpoint
- **THEN** responde 422
- _Verificación pytest:_ `test_drive_sync_events_page_size_is_capped` — **EXISTENTE**

#### Scenario: más de 50 ids es 422, y 50 pasan

- **GIVEN** el sujeto Admin con la colección `a` en su conjunto resuelto
- **WHEN** pide con 51 repeticiones de `a`, y después con 50
- **THEN** responde 422 y 200
- _Verificación pytest:_ `test_more_than_fifty_collection_ids_return_422_and_fifty_are_accepted` — **EXISTENTE** (unit)

#### Scenario: la autorización se decide antes que la forma de la query

- **GIVEN** un request con la lista vacía y un `limit` fuera de rango
- **WHEN** se llama al endpoint
- **THEN** responde 403, no 422
- _Verificación pytest:_ `test_the_authorization_is_decided_before_the_query_is_validated` — **EXISTENTE** (unit; mata poner el tope antes que la autorización)

#### Scenario: una colección fuera del alcance del sujeto no devuelve eventos

- **GIVEN** un sujeto sin alcance sobre la colección pedida
- **WHEN** llama al endpoint para esa colección
- **THEN** no recibe ningún evento de esa colección
- _Verificación pytest:_ `test_drive_sync_events_are_scoped_to_the_callers_collection` — **EXISTENTE**, reapuntado
  (mata al mutante que quita el filtro por colección y al que quita la dependencia de autorización;
  sus sujetos MUST ser Admin, o el 403 del gate tapa el filtro por colección que el test mide)

#### Scenario: un id ajeno en la lista es 403, no un recorte

- **GIVEN** el sujeto Admin, una colección `a` de su conjunto resuelto y otra `x` fuera de él
- **WHEN** pide `?collection_id=a&collection_id=x`
- **THEN** responde 403 y no recibe ningún evento, tampoco de `a`
- _Verificación pytest:_ `test_a_foreign_collection_id_in_the_list_returns_403_without_events` — **EXISTENTE** (integración)

#### Scenario: un id repetido devuelve cada evento una vez

- **GIVEN** el sujeto Admin y eventos en `a`
- **WHEN** pide `?collection_id=a&collection_id=a`
- **THEN** cada evento de `a` sale una sola vez
- _Verificación pytest:_ `test_a_repeated_collection_id_returns_each_event_once` — **EXISTENTE** (integración; mata al handler que lee la query cruda)

#### Scenario: un sujeto que no es Admin no recibe eventos

- **GIVEN** un sujeto Área+Nivel con la colección pedida en su conjunto resuelto
- **WHEN** llama al endpoint, con y sin `unattributed=true`
- **THEN** responde 403 las dos veces
- _Verificación pytest:_ `test_the_unattributed_bucket_is_refused_to_a_member`

#### Scenario: el filtro por archivo devuelve sólo la historia de ese archivo

- **GIVEN** eventos de dos archivos distintos en la misma colección
- **WHEN** se pide la bitácora filtrando por el identificador de uno de ellos
- **THEN** todos los eventos devueltos son de ese archivo, en orden cronológico descendente
- _Verificación pytest:_ `test_drive_sync_events_can_be_filtered_by_file_id` — **EXISTENTE**

#### Scenario: el bucket sin colección se pide explícitamente y no viene por default

- **GIVEN** la misma ruta, pedida por el sujeto Admin con sus colecciones
- **WHEN** se llama con `unattributed=true`
- **THEN** el listado responde con los eventos **sin colección** de esa org, y la lista pedida sigue
  siendo el alcance de autorización
- **AND** sin el parámetro la respuesta es la de las colecciones, exactamente como antes
- _Verificación pytest:_ `test_the_unattributed_bucket_reaches_the_port_and_is_off_by_default` — **EXISTENTE**, reapuntado
  (mata al mutante que deja de reenviar el parámetro al puerto)

#### Scenario: con varias colecciones, el bucket trae sólo los eventos sin colección

- **GIVEN** eventos en A, en B y sin colección
- **WHEN** el Admin pide A y B con `unattributed=true`
- **THEN** todos los eventos devueltos tienen `collection_id` nulo
- _Verificación pytest:_ `test_the_unattributed_bucket_ignores_the_selection_it_authorizes` — **EXISTENTE** (integración)

#### Scenario: la ruta es bare, de sólo lectura, y la colección-scopeada ya no existe

- **GIVEN** la app FastAPI de producción
- **WHEN** se enumeran sus rutas
- **THEN** `/drive-sync-events` existe con sólo `GET`, y no existe `/collections/{collection_id}/drive-sync-events`
- _Verificación pytest:_ `test_the_listing_route_is_bare_get_only_and_the_scoped_route_is_gone` — **EXISTENTE** (unit; reemplaza a test_the_listing_route_is_collection_scoped_and_not_bare, sin backticks a propósito: es un nombre RETIRADO que ningún spec cita)

#### Scenario: la respuesta no trae total

- **GIVEN** una colección con eventos
- **WHEN** se pide cualquier página
- **THEN** el cuerpo no contiene ningún campo de conteo total ni estimado
- _Verificación pytest:_ `test_drive_sync_events_response_carries_no_total_count` — **EXISTENTE**

#### Scenario: el endpoint no filtra configuración de la credencial

- **GIVEN** eventos de fallo con diagnóstico almacenado
- **WHEN** se pide la bitácora
- **THEN** el cuerpo no contiene el email de la service account ni ningún valor de configuración de la credencial
- _Verificación pytest:_ `test_drive_sync_events_never_leak_credential_config` — **EXISTENTE**

### Requirement: el-comentario-que-declara-que-ningun-endpoint-esta-paginado-deja-de-ser-cierto

Este ciclo **invalida** una afirmación escrita en dos lugares del frontend: que
`GET /collections/{collection_id}/sources` no está paginado **y que por eso ningún endpoint del repo
lo está**. La primera mitad sigue siendo cierta; la segunda deja de serlo con el endpoint de arriba.

Las dos apariciones MUST corregirse **en el mismo commit** que agrega el endpoint: el docstring de
`apps/frontend/lib/pagination.ts` y el docstring de `apps/frontend/tests/unit/lib/pagination.test.ts`,
que repite la misma afirmación. Dejar cualquiera de las dos es la forma exacta del defecto "MUST
colgado" que este repo ya documenta cinco veces, sólo que en un comentario.

> **Corrección al `design.md` (V3), reportada y no acomodada.** V3 afirma *"No existe
> `lib/pagination.test.ts`"*. **Es falso**: el archivo existe
> (`apps/frontend/tests/unit/lib/pagination.test.ts`, 12 tests vivos). Lo que sí se confirma es la
> conclusión de V3 —ningún test **ejecuta** la verificación de "5 rutas, ninguna paginada"; es prosa
> en el docstring— pero el hecho colateral importa, porque la afirmación rancia vive en **dos**
> archivos y no en uno, y arreglar sólo el que V3 nombra dejaría la otra mitad mintiendo.

#### Scenario: ningún comentario del frontend afirma que no hay endpoints paginados

- **GIVEN** el árbol después del cambio
- **WHEN** se busca la afirmación "none paginated" (y su equivalente) bajo `apps/frontend/`
- **THEN** no queda ninguna ocurrencia que afirme la propiedad global
- _Verificación:_ **grep en el mismo commit**, sin `head` — no lleva test propio; un guard textual
  sobre prosa de comentarios sería más frágil que el defecto que previene

---

### Requirement: la-superficie-de-fuentes-y-de-bitacora-exige-el-sujeto-admin

Toda ruta de la superficie de **Gestión de fuentes** y de **Sincronización de documentos** MUST
autorizar con un control de **sujeto Admin**. Las de fuentes usan el que ya existe
(`require_admin_subject()`, en `api/dependencies/rbac.py`); la de la bitácora usa su variante sobre un
**conjunto** de colecciones (`require_admin_subject_many()`, mismo módulo):

| Ruta | Factory | Antes |
|---|---|---|
| `GET /collections/{collection_id}/sources` | `require_admin_subject()` | `require()` sin permiso |
| `POST /collections/{collection_id}/sources` | `require_admin_subject()` | `require("gestionar_fuentes_propias")` |
| `POST /collections/{collection_id}/sources/upload` | `require_admin_subject()` | `require("gestionar_fuentes_propias")` |
| `GET /collections/{collection_id}/sources/formats` | `require_admin_subject()` | `require()` sin permiso |
| `DELETE /collections/{collection_id}/sources/{source_id}` | `require_admin_subject()` | ya era sujeto Admin, sin cambio |
| `POST /collections/{collection_id}/sources/{source_id}/retry` | `require_admin_subject()` | ruta nueva (`reintentar-fuentes-fallidas`) |
| `GET /drive-sync-events` | `require_admin_subject_many()` | `GET /collections/{collection_id}/drive-sync-events` con `require_admin_subject()` |

El control es **conjuntivo**: la colección del path —o **cada** colección de la lista, en la
variante de conjunto— MUST estar en el conjunto resuelto del llamante **y** el llamante MUST ser el
sujeto Admin. **No es un atajo por condición de administrador** en el sentido que prohíbe
`rbac-authorization §autorizacion-por-sujeto-y-permiso-nombrado`: no concede nada por ser Admin, sólo
restringe. Un Admin sin la colección en su conjunto resuelto recibe 403 igual que cualquiera.

**La variante de conjunto.** `require_admin_subject_many()` MUST leer la lista **sólo** del parámetro
de query `collection_id` (ni del path ni del cuerpo), MUST rechazar con 403 la lista vacía, un id en
blanco o un id fuera del conjunto resuelto —nunca con 500 ni recortando la lista—, MUST exigir un
`sub` no vacío, y MUST entregarle al handler el conjunto autorizado sin repetidos, en el orden pedido.
La pertenencia se decide antes que el sujeto, igual que en `require_admin_subject()`, y el mensaje de
rechazo es el mismo genérico, sin oráculo de cuál id falló. MUST ser una factory **separada** y no un
flag de `require_admin_subject()`, para que las dos se distingan en una auditoría. Toda ruta que la use
MUST declarar `collection_id` como parámetro de query **requerido de tipo lista**.

**MUST NOT** introducirse ninguna clave de permiso nueva, ni reusarse una de las 6 de
administración. **Tener `gestionar_fuentes_propias` MUST NOT habilitar a un sujeto Área+Nivel en
ninguna de estas rutas.** Qué pasa con esa clave en el catálogo —retirarla o dejarla sin efecto—
lo decide `design`; los dos mecanismos cumplen este requirement. El reintento de una fuente fallida
**no** es una excepción: lo ejerce el mismo sujeto Admin, sin clave propia.

Esto **cierra la exposición del bucket sin colección** de la bitácora: `unattributed=true` devuelve
eventos de alcance organización, y los lee sólo el Admin.

Ninguna ruta de las dos superficies MUST quedar fuera del guard: el guard MUST reconocer la
superficie de fuentes por su prefijo y la de la bitácora por el segmento `drive-sync-events` en
**cualquier** parte del path, y MUST exigir la factory de cada superficie.
(Previously: la tabla tenía seis rutas; no existía `POST .../sources/{source_id}/retry`, y los
escenarios y el guard contaban seis. Antes: la bitácora era `GET /collections/{collection_id}/drive-sync-events` con
`require_admin_subject()`, citado como `rbac.py:459`; *"las rutas MUST seguir siendo
colección-scopeadas, que es lo que mantiene su cobertura por el guardrail"*, y el guard las encontraba
por dos prefijos.)

#### Scenario: un Miembro con los 5 permisos de plataforma es rechazado en cada ruta

- **GIVEN** un sujeto Área+Nivel con la colección en su conjunto resuelto y los 5 permisos de
  plataforma concedidos, incluido `gestionar_fuentes_propias`
- **WHEN** llama a cada una de las siete rutas de la tabla
- **THEN** las siete responden 403 en `application/problem+json`
- _Verificación pytest:_ `test_a_member_is_refused_on_every_sources_and_drive_sync_route` — **EXISTENTE, cambia**: la parametrización suma la ruta de reintento
  (parametrizado sobre las siete; con los 5 permisos concedidos, porque sin ellos el test no distingue
  el gate de sujeto del gate de permiso)

#### Scenario: el Admin llega a cada ruta, incluida la subida manual

- **GIVEN** el sujeto Admin con la colección en su conjunto resuelto
- **WHEN** lista fuentes, pide `/formats`, sube un archivo `manual` y pide la bitácora
- **THEN** responde 200, 200, 201 y 200
- _Verificación pytest:_ `test_the_admin_subject_reaches_every_sources_and_drive_sync_route` — **EXISTENTE**, reapuntado
  (la subida es el caso que daba 403 al Admin: nunca ejerce claves de plataforma,
  `access_resolution.py:295-296`). El camino feliz del reintento lo cubre
  `post-retry-reencola-una-fuente-fallida-reintentable`, que necesita una fuente `failed` sembrada

#### Scenario: el Admin fuera de su conjunto resuelto es rechazado

- **GIVEN** el sujeto Admin y una colección que **no** está en su conjunto resuelto (por ejemplo,
  una sin sensibilidad)
- **WHEN** llama a `GET /collections/{id}/sources`
- **THEN** responde 403
- _Verificación pytest:_ `test_the_admin_subject_is_refused_on_a_collection_outside_its_resolved_set`

#### Scenario: el bucket sin colección ya no se le entrega a un Miembro

- **GIVEN** un sujeto Área+Nivel con una colección en su alcance, y eventos sin colección en su org
- **WHEN** pide la bitácora con `unattributed=true`
- **THEN** responde 403 y no recibe ningún evento
- _Verificación pytest:_ `test_the_unattributed_bucket_is_refused_to_a_member`

#### Scenario: la variante de conjunto autoriza cada id y devuelve el conjunto sin repetidos

- **GIVEN** el sujeto Admin con `a` y `b` en su conjunto resuelto
- **WHEN** la factory recibe `[a, b]` y, por separado, `[a, a]`
- **THEN** entrega `(a, b)` y `(a,)`
- _Verificación pytest:_ `test_admin_subject_many_returns_the_authorized_ids_once_in_order` — **EXISTENTE** (unit, `tests/unit/test_require_admin_subject_many.py`)

#### Scenario: un id ajeno en cualquier posición es 403

- **GIVEN** el sujeto Admin con `a` en su conjunto resuelto y `x` fuera de él
- **WHEN** la factory recibe `[x, a]` y, por separado, `[a, x]`
- **THEN** las dos responden 403
- _Verificación pytest:_ `test_admin_subject_many_refuses_when_the_first_or_the_last_id_is_foreign` — **EXISTENTE** (unit; mata `any` por `all` e iterar sin el primero o sin el último)

#### Scenario: la lista vacía es 403

- **GIVEN** el sujeto Admin
- **WHEN** la factory recibe una lista vacía
- **THEN** responde 403
- _Verificación pytest:_ `test_admin_subject_many_refuses_an_empty_list` — **EXISTENTE** (unit; `all([])` es verdadero, así que sin rama explícita la lista vacía pasaría)

#### Scenario: con todos los ids en su conjunto, un no Admin es 403

- **GIVEN** un sujeto Área+Nivel con `a` y `b` en su conjunto resuelto
- **WHEN** la factory recibe `[a, b]`
- **THEN** responde 403
- _Verificación pytest:_ `test_admin_subject_many_refuses_a_member_even_with_every_id_in_its_set` — **EXISTENTE** (unit)

#### Scenario: un id en blanco o un sub vacío son 403, no 500

- **GIVEN** el sujeto Admin, y por separado unos claims con `sub` vacío
- **WHEN** la factory recibe `collection_id=` (en blanco), y la lista válida con el `sub` vacío
- **THEN** responde 403 las dos veces, nunca 500
- **AND** un `collection_id` en el path o en el cuerpo no entra a la lista
- _Verificación pytest:_ `test_admin_subject_many_refuses_a_blank_id_with_403_not_500`, `test_admin_subject_many_rejects_an_empty_sub_before_authorizing` y `test_admin_subject_many_reads_only_the_query` — **EXISTENTE** (unit)

#### Scenario: ninguna ruta de las dos superficies queda sin su control de sujeto Admin

- **GIVEN** las rutas registradas en la app bajo `/collections/{collection_id}/sources` y toda ruta
  cuyo path contenga `drive-sync-events`
- **WHEN** se inspecciona su dependencia de autorización
- **THEN** las de fuentes usan `require_admin_subject()`, la de la bitácora `require_admin_subject_many()`, y ninguna usa `require()`
- _Verificación pytest:_ `test_every_sources_and_drive_sync_route_requires_the_admin_subject` — **EXISTENTE, cambia**: `_EXPECTED` de
  `tests/unit/test_sources_routes_require_admin_subject.py` suma `POST .../sources/{source_id}/retry`
  (guard estructural; MUST llevar aserción anti-vacuidad —que encuentra al menos las siete rutas de la
  tabla—, porque un filtro de ruta que no matchea nada pasa siempre)

#### Scenario: el guard reporta una ruta de bitácora con la factory de una colección

- **GIVEN** una app fixture con una ruta cuyo path contiene `drive-sync-events`, gateada con `require_admin_subject()` a secas
- **WHEN** corre el detector de infractores
- **THEN** la reporta
- _Verificación pytest:_ `test_the_guard_reports_a_drive_sync_route_gated_by_the_single_collection_factory` — **EXISTENTE** (unit)
- _Y verificación pytest:_ `test_the_guard_reports_a_surface_route_gated_by_require` y `test_the_guard_reports_a_surface_route_that_carries_require_next_to_the_admin_subject` — **EXISTENTES**, siguen verdes

#### Scenario: toda ruta de la variante de conjunto exige la lista de ids

- **GIVEN** la app de producción, y una app fixture con una ruta que usa `require_admin_subject_many()` sin declarar `collection_id`
- **WHEN** corre el guard
- **THEN** en producción encuentra al menos una ruta y todas declaran `collection_id` requerido de tipo lista
- **AND** en el fixture reporta la ruta sin el parámetro
- _Verificación pytest:_ `test_every_multi_collection_route_requires_a_collection_id_list` — **EXISTENTE** (unit, `test_require_dependency.py`; hermano de `test_no_protected_endpoint_allows_optional_project_id`)

### Requirement: put-users-admin-cambia-el-tipo-de-sujeto

`PUT /users/{user_id}/admin` MUST existir y MUST ser el **único** camino por API para cambiar el tipo
de sujeto de un usuario existente: promoverlo a administrador o quitarle el rol. `PATCH /users/{user_id}`
MUST seguir sin nombrar `is_admin`.

**Gate.** MUST autorizar **solo** con la condición de ser el sujeto Admin, **sin depender de ninguna
de las 6 claves de administración**, incluida la mínima. MUST NOT expresarse con `require_org(...)`:
hoy `require_org("configurar_roles_y_permisos")` es equivalente en comportamiento, pero esa equivalencia
depende de que el mínimo siga siendo incondicional (`get-permisos-de-administracion`).
Un sujeto no Admin MUST recibir 403 **antes** de cualquier lectura o escritura de la base.

**Cuerpo.** `{ "is_admin": <booleano> }`. El campo MUST ser obligatorio y sin default (un `{}` que
degradara sería una pérdida silenciosa), MUST aceptar solo un booleano JSON (no `"true"` ni `1`), y un
campo extra MUST responder 422.

**Respuestas.**

| Código | Cuándo |
|---|---|
| 200 | Cambio aplicado, o no-op. Cuerpo con la misma forma que una fila de `GET /users` (`UserManagementItem`) |
| 401 | Sin token o token revocado |
| 403 | El llamante no es el sujeto Admin |
| 404 | Objetivo inexistente o de otra organización (el mismo 404, sin oráculo de existencia) |
| 409 | Quitar el rol dejaría a la organización sin ningún Admin activo |
| 422 | Cuerpo inválido, o un `user_id` que no es un UUID (en el borde, sin acceso a la base) |

**Efecto de un cambio aplicado.**

- **Promover**: la fila queda `is_admin=true` con `level_id` y `subarea_id` en `NULL`. Área, Sub-área y
  Nivel se pierden: los tipos son excluyentes. El CHECK `users_subject_shape` cubre el Nivel pero **no**
  la Sub-área, así que su limpieza MUST sostenerla el endpoint.
- **Quitar el rol**: la fila queda `is_admin=false` y "Sin asignar" (Nivel y Sub-área en `NULL`, aunque
  la fila trajera una Sub-área residual). El Área y el Nivel se asignan después con el flujo de `PATCH`.
- **En los dos sentidos**, el piso de revocación del objetivo (`users.tokens_valid_from`) MUST subir a
  un instante **estrictamente posterior** al segundo del cambio: todo token del objetivo emitido
  hasta ese segundo inclusive MUST recibir 401. La guarda de revocación trunca al segundo
  (`identity-provisioning §el-piso-de-revocacion-de-un-usuario-nuevo-sale-del-token`), así que un piso
  igual a `now()` dejaría vivo un token del mismo segundo. Así el promovido y el degradado **MUST volver
  a iniciar sesión**, y su sesión nueva trae los claims de su tipo nuevo (decisión del usuario).
- `status` MUST NOT cambiar.

**No-op idempotente.** Si el objetivo ya tiene el tipo pedido, MUST responder 200 con la fila actual,
y MUST NOT escribir, subir el piso ni emitir la línea de auditoría.

**Guarda del último Admin activo.** Admin activo es `is_admin AND status='active'`; un Admin `pending`
(nunca inició sesión, como el del bootstrap) **no cuenta**. Al quitarle el rol a un objetivo que hoy es
Admin, MUST quedar **al menos un Admin activo distinto del objetivo** en la organización del llamante.
Si no queda, MUST responder 409 sin cambiar nada. Autodegradarse es el mismo predicado con
objetivo = actor: permitido solo si queda otro Admin activo. Solo cuentan los Admins de la propia
organización. La guarda MUST resistir quitas concurrentes: dos cambios cruzados (A le quita el rol a B y
B a A, a la vez) MUST terminar con exactamente uno aplicado, el otro en 409, y un Admin activo. Promover
no pasa por la guarda.

**Auditoría.** Todo cambio aplicado MUST emitir exactamente **una** línea de log en nivel `INFO` por el
logger `mobeats_kb.audit`, **después** de confirmada la transacción (una línea por un cambio revertido
sería un registro falso). MUST llevar la organización, el actor, el objetivo, el tipo anterior y el
posterior, el Nivel y la Sub-área anteriores, y el origen (`via=put_admin_role`). MUST llevar solo
identificadores, nunca email ni nombre. El 409, el no-op y el 403 MUST NOT emitir la línea.

#### Scenario: un Admin promueve a un Miembro y pierde Área, Sub-área y Nivel

- **GIVEN** un Admin activo y un Miembro con Área, Sub-área y Nivel
- **WHEN** `PUT /users/{id}/admin` con `{"is_admin": true}`
- **THEN** 200 con la forma de una fila de `GET /users` y `subject.is_admin` verdadero
- **AND** la fila queda `is_admin=true`, `level_id` y `subarea_id` en `NULL`, `status` sin cambio
- _Verificación pytest:_ `test_put_admin_role_promote_clears_level_and_subarea_and_returns_the_listing_shape` (integración)

#### Scenario: quitar el rol deja al usuario Sin asignar, también con Sub-área residual

- **GIVEN** dos Admins activos, uno de ellos con una `subarea_id` residual
- **WHEN** se le quita el rol a ese Admin
- **THEN** 200, `is_admin=false`, `level_id` y `subarea_id` en `NULL`, y el sujeto devuelto vacío
- _Verificación pytest:_ `test_put_admin_role_demote_clears_a_residual_subarea` (integración)

#### Scenario: un Miembro con los 5 permisos de plataforma recibe 403

- **GIVEN** un Miembro con los 5 permisos de plataforma concedidos
- **WHEN** `PUT /users/{id}/admin` sobre cualquier usuario
- **THEN** 403 y la fila objetivo no cambia
- _Verificación pytest:_ `test_put_admin_role_member_with_every_platform_permission_gets_403_and_row_unchanged` (integración)

#### Scenario: un Admin con las 5 claves destildables apagadas puede promover y quitar el rol

- **GIVEN** un Admin con las 5 claves de administración destildables apagadas y otro Admin activo
- **WHEN** promueve a un Miembro y, después, le quita el rol a otro Admin
- **THEN** las dos respuestas son 200
- _Verificación pytest:_ `test_put_admin_role_admin_with_every_toggleable_admin_key_off_can_promote_and_demote` (integración)

#### Scenario: la ruta no depende de ningún require_org

- **GIVEN** la app FastAPI de producción
- **WHEN** se recorren recursivamente las dependencias de `PUT /users/{user_id}/admin`
- **THEN** ninguna es un closure de `require_org`, y la ruta figura razonada en `_NO_AUTHORIZATION_DECISION`
- _Verificación pytest:_ `test_put_admin_role_route_depends_on_no_require_org` (unit; es lo único que mata el mutante equivalente `require_org("configurar_roles_y_permisos")`)

#### Scenario: quitarle el rol al último Admin activo responde 409 y no cambia nada

- **GIVEN** una organización con un solo Admin activo
- **WHEN** ese Admin se quita el rol a sí mismo
- **THEN** 409 y la fila, su piso de revocación y el log quedan como estaban
- _Verificación pytest:_ `test_put_admin_role_demoting_the_last_active_admin_returns_409_and_changes_nothing` (integración)

#### Scenario: con otro Admin activo, autodegradarse está permitido

- **GIVEN** dos Admins activos, A y B
- **WHEN** A se quita el rol a sí mismo
- **THEN** 200 y A queda Sin asignar
- _Verificación pytest:_ `test_put_admin_role_self_demotion_succeeds_when_another_active_admin_exists` (integración)

#### Scenario: un Admin pending no salva al último Admin activo

- **GIVEN** un Admin activo A y un Admin `pending` P
- **WHEN** A se quita el rol a sí mismo
- **THEN** 409
- _Verificación pytest:_ `test_put_admin_role_pending_admin_does_not_count_for_the_guard` (integración)

#### Scenario: los Admins de otra organización no cuentan

- **GIVEN** la org A con un solo Admin activo y la org B con varios
- **WHEN** el Admin de A se quita el rol
- **THEN** 409
- _Verificación pytest:_ `test_put_admin_role_admins_of_another_org_do_not_count_for_the_guard` (integración, dos orgs)

#### Scenario: dos quitas cruzadas concurrentes dejan exactamente un Admin activo

- **GIVEN** dos Admins activos A y B, y dos conexiones reales
- **WHEN** A le quita el rol a B y B a A, con la segunda esperando un lock de la primera
- **THEN** exactamente una responde 200 y la otra 409
- **AND** queda exactamente un Admin activo
- _Verificación pytest:_ `test_put_admin_role_concurrent_cross_demotions_leave_exactly_one_active_admin` (integración; la espera se detecta por `pg_stat_activity`, la aserción no depende del tiempo)

#### Scenario: el piso de revocación sube al promover y al quitar el rol

- **GIVEN** un Miembro y un Admin, cada uno con un token de `iat` 60 s atrás que hoy pasa
- **WHEN** se promueve al Miembro y se le quita el rol al Admin
- **THEN** los dos tokens reciben 401
- **AND** un token emitido con `iat` igual o posterior al piso nuevo pasa
- _Verificación pytest:_ `test_put_admin_role_revokes_older_tokens_on_promote_and_on_demote` (integración)

#### Scenario: el piso no deja vivo un token del mismo segundo

> El piso sale del **reloj de la app** (el mismo `int(time.time())` que pone el `iat` del token de
> sesión), calculado en Python en UTC como el techo al segundo siguiente y pasado como parámetro del
> `UPDATE`; **nunca** de `now()` de Postgres, cuyo reloj puede estar desfasado del de la app.

- **GIVEN** el reloj de la app congelado en un instante con fracción (p. ej. `1_800_000_000.4`)
- **WHEN** se aplica un cambio de tipo sobre el objetivo
- **THEN** el piso guardado es el segundo siguiente (`1_800_000_001`), con fracción cero
- **AND** un token del objetivo con `iat` en el mismo segundo (`1_800_000_000`) recibe 401
- **AND** un token con `iat` en el segundo siguiente (`1_800_000_001`) pasa
- _Verificación pytest:_ `test_put_admin_role_floor_is_the_next_whole_second` (integración)

#### Scenario: pedir el tipo actual es un no-op

- **GIVEN** un Admin activo que pide promover a otro que ya es Admin
- **WHEN** `PUT /users/{id}/admin` con `{"is_admin": true}`
- **THEN** 200 con la fila actual, sin cambio de `tokens_valid_from` ni línea de auditoría
- _Verificación pytest:_ `test_put_admin_role_noop_does_not_write_raise_the_floor_or_log` (integración)

#### Scenario: objetivo inexistente o de otra organización es 404

- **GIVEN** un Admin activo
- **WHEN** `PUT /users/{id}/admin` con un id que no existe y, por separado, con uno de otra org
- **THEN** 404 en los dos casos, sin escritura
- _Verificación pytest:_ `test_put_admin_role_unknown_or_foreign_user_returns_404` (integración)

#### Scenario: un cuerpo inválido es 422

- **GIVEN** un Admin activo
- **WHEN** el cuerpo es `{}`, `{"is_admin": "true"}` o trae un campo extra
- **THEN** 422 en los tres casos y ningún acceso a la base
- _Verificación pytest:_ `test_put_admin_role_rejects_an_invalid_body_with_422` (unit, parametrizado)

#### Scenario: un user_id que no es UUID es 422, no 500

- **GIVEN** un Admin activo
- **WHEN** `PUT /users/{id}/admin` con un id que no es un UUID (`not-a-uuid`, `123`, un UUID con un carácter de menos)
- **THEN** 422 en `application/problem+json`, el detalle nombra `user_id`, y ningún acceso a la base
- **AND** un UUID válido que no existe sigue siendo 404 (escenario anterior)
- _Verificación pytest:_ `test_put_admin_role_malformed_user_id_returns_422_without_touching_the_database` (unit, parametrizado)

> Tipado como texto, el id llegaba a la comparación contra la columna `uuid` y Postgres levantaba
> `DataError`: un 500 en una ruta donde todo otro rechazo es un 4xx deliberado. Hallazgo compartido
> por dos lentes del 4R (RESILIENCE-002, RELIABILITY-002).

#### Scenario: un cambio aplicado emite una línea de auditoría después del commit

- **GIVEN** el logging real configurado (`configure_logging`), leído en el logger raíz y no con `caplog`
- **WHEN** un Admin promueve a un Miembro y después le quita el rol a otro Admin
- **THEN** hay exactamente dos líneas `admin_role_changed` en `INFO`, con org, actor, objetivo, antes, después y `via=put_admin_role`, y sin email
- _Verificación pytest:_ `test_admin_role_change_emits_one_audit_line_after_commit` (integración)

#### Scenario: un 409 o un no-op no emiten auditoría

- **GIVEN** el logging real configurado
- **WHEN** un cambio responde 409 y otro es un no-op
- **THEN** no se emite ninguna línea `admin_role_changed`
- _Verificación pytest:_ `test_admin_role_change_rejected_or_noop_emits_no_audit_line` (integración)

### Requirement: la-bitacora-publica-el-nombre-de-cada-archivo

Cada evento de `GET /drive-sync-events` MUST llevar un campo `file_name: string | null`, resuelto con
esta precedencia:

1. `payload.file_name` del evento (el nombre **al momento del evento**);
2. si el evento no lo trae, el último segmento de `relative_path` del estado de ese archivo en la
   org (el nombre **actual**; sólo alcanza a eventos escritos antes de este cambio). Si hay más de
   una fila de estado para el mismo `file_id`, MUST usarse la de `last_seen_at` más reciente;
3. si no hay estado, o su ruta es vacía, o el evento no tiene `file_id`: `null`.

La búsqueda del estado MUST ser **una sola consulta por página**, en la misma transacción y bajo el
mismo tenant que el listado, y MUST pedir sólo los `file_id` cuyos eventos no traen nombre; con
todos los nombres presentes MUST NOT ejecutarse. El filtro por archivo MUST seguir siendo por
`file_id`. El `payload` MUST publicarse sin cambios.
(Previously: la ruta era `GET /collections/{collection_id}/drive-sync-events`.)

#### Scenario: el nombre del evento gana sobre el del estado

- **GIVEN** un archivo renombrado de `viejo.docx` a `nuevo.docx`, con un evento que guardó `viejo.docx` y estado con ruta `Carpeta/nuevo.docx`
- **WHEN** se pide la bitácora
- **THEN** ese evento trae `file_name: "viejo.docx"`
- _Verificación pytest:_ `test_the_event_name_wins_over_the_current_state_name` (integración)

#### Scenario: un evento viejo sin nombre toma el nombre actual del estado

- **GIVEN** un evento sin `payload.file_name` y estado con ruta `Carpeta/Sub/plan.pdf`
- **WHEN** se pide la bitácora
- **THEN** el evento trae `file_name: "plan.pdf"`
- **AND** un evento sin estado, o con ruta vacía, trae `file_name: null`
- _Verificación pytest:_ `test_an_old_event_without_a_name_falls_back_to_the_state_name_or_null` (integración)

#### Scenario: la búsqueda del estado es una consulta por página y respeta la org

- **GIVEN** una página con tres eventos sin nombre de dos archivos, y otra org con estado para los mismos `file_id`
- **WHEN** se pide la página
- **THEN** se ejecuta exactamente una consulta de estado, y ningún nombre sale de la otra org
- **AND** con una página donde todos traen nombre, no se ejecuta ninguna
- _Verificación pytest:_ `test_state_names_are_read_in_one_query_per_page_within_the_org` (integración)

#### Scenario: la precedencia es una función pura

- **GIVEN** la función que resuelve el nombre
- **WHEN** recibe nombre de payload y ruta; sólo ruta; ruta vacía; nada; y payload con nombre vacío
- **THEN** devuelve el del payload; el último segmento; `null`; `null`; y cae a la ruta
- _Verificación pytest:_ `test_event_file_name_precedence_is_payload_then_state_then_null` (unidad; mutación exigida: invertir el orden y quitar el caso vacío)

### Requirement: la-bitacora-publica-la-frecuencia-del-sincronizador

La respuesta de `GET /drive-sync-events` MUST llevar
`sync_schedule: {enabled: bool, minutes_past_hour: int[]}`:

- `minutes_past_hour` MUST salir de **la misma constante** con la que se registra el cron de
  sincronización de Drive, ordenada ascendente. La constante MUST vivir en un módulo puro de
  `application/`; la API MUST NOT importar la configuración del worker.
- `enabled` MUST ser verdadero **sólo** si se cumplen las dos condiciones con que el cron hace
  trabajo: `drive_sync_enabled` y un `drive_sync_database_url` no vacío.

La respuesta sigue sin total ni estimado.
(Previously: la ruta era `GET /collections/{collection_id}/drive-sync-events`.)

#### Scenario: el cron y la respuesta leen la misma constante

- **GIVEN** la constante de minutos y la configuración del worker
- **WHEN** se compara el cron de `run_drive_sync` con la constante
- **THEN** sus minutos son exactamente los de la constante
- _Verificación pytest:_ `test_the_drive_sync_cron_runs_on_the_published_schedule` (`test_drive_sync_worker.py`)
- _Y verificación pytest:_ `test_worker_settings_registers_the_drive_sync_cron` — **EXISTENTE**, sin cambios

#### Scenario: enabled exige las dos condiciones

- **GIVEN** las cuatro combinaciones de `drive_sync_enabled` y DSN vacío o no
- **WHEN** se pide la bitácora
- **THEN** `enabled` es verdadero sólo con el flag encendido y el DSN no vacío
- _Verificación pytest:_ `test_sync_schedule_enabled_requires_the_flag_and_the_sweep_dsn` (mutación exigida: `and`→`or` y quitar cada condición)

#### Scenario: la respuesta publica los minutos ordenados

- **GIVEN** la constante vigente
- **WHEN** se pide la bitácora
- **THEN** `sync_schedule.minutes_past_hour` es `[5, 20, 35, 50]`
- _Verificación pytest:_ `test_drive_sync_events_response_carries_the_sync_schedule`

---

### Requirement: la-bitacora-publica-la-salud-de-las-corridas-de-corpus

La respuesta de `GET /drive-sync-events` MUST llevar `run_health`: una **lista** con **una entrada por
cada `drive_id` distinto** entre las colecciones autorizadas de la selección, ordenada por `drive_id`.
Cada entrada MUST llevar:

| Campo | Contenido |
|---|---|
| `drive_id`, `collection_ids` | la unidad y las colecciones de la selección que cubre |
| `consecutive_failures`, `failing_since` | corridas de corpus `failed` posteriores a la última `ok`, y el inicio de la más vieja (`null` sin racha) |
| `last_error_code` | la clase del error de la última corrida, o `null`; **nunca** texto crudo |
| `last_run_id`, `last_run_at`, `last_outcome` | la última corrida `ok` o `failed` de esa unidad; `last_outcome` ∈ {`ok`, `failed`} |
| `held_runs`, `cursor_held_since` | corridas de corpus `ok` que **empezaron** después de la última vez que el cursor avanzó, y ese instante (`drive_sync_cursor.last_drained_at`, o `created_at` si nunca drenó); sin fila de cursor, `0` y `null` |
| `failures_alerting` | `consecutive_failures ≥ 2` (`CONSECUTIVE_FAILURES_ALERT_THRESHOLD`) |
| `held_alerting` | `held_runs ≥ 4` (`CURSOR_HELD_ALERT_RUNS`, ≈1 h con el cron de 15 min) |
| `alerting` | `failures_alerting` **o** `held_alerting` |

Los tres booleanos se calculan en el servidor desde las mismas constantes que usa el worker; la
pantalla lee cada causa por separado y MUST NOT comparar un conteo contra un número propio.

- Las corridas `skipped_locked` y `deferred` MUST NOT contar en la racha ni reiniciarla.
- `held_runs` MUST contar sólo corridas `kind = 'corpus'` con resultado `ok` y `started_at` estrictamente
  posterior a `cursor_held_since`: la corrida que avanza el cursor escribe `last_drained_at = now()`, que
  en Postgres es el inicio de la transacción que toma el lock del cursor, posterior a su propio
  `started_at`, y no se cuenta (residuo de reloj mixto declarado en
  `drive-sync §la-corrida-de-corpus-avisa-cuando-el-cursor-queda-retenido`). Las `skipped_locked`, `deferred`,
  `failed` e `initial` MUST NOT contar.
- La lectura del cursor MUST nombrar la org del GUC: el rol de barrido lee `drive_sync_cursor`
  cross-tenant por diseño (policy `drive_sync_read_cursors`, `USING (true)`), así que RLS sola no la
  acota para ese rol.
- Una unidad sin ninguna corrida de corpus `ok` o `failed` MUST NOT tener entrada; sin ninguna, la
  lista MUST ser vacía.
- `run_health` MUST calcularse sobre el conjunto que devolvió la autorización, **igual** con `before`,
  con filtro por archivo y con `unattributed`: describe la unidad, no la página.
- Mismo gate (`require_admin_subject_many()`), ninguna clave de permiso nueva y ningún grant nuevo; el
  aislamiento por org lo da RLS.
- MUST ser **una** lectura adicional por request, y MUST recorrer el índice parcial de corridas de corpus.

#### Scenario: el listado lleva run_health de la selección autorizada

- **GIVEN** una selección autorizada de dos colecciones de la misma unidad con corridas de corpus
- **WHEN** `GET /drive-sync-events`
- **THEN** `run_health` tiene una entrada con esa unidad y los dos `collection_ids`
- _Verificación pytest:_ `test_the_listing_carries_run_health_for_the_authorized_selection` — **a crear** (`test_drive_sync_events_endpoint.py`)

#### Scenario: run_health no depende de la página, el filtro ni el bucket

- **GIVEN** la misma selección
- **WHEN** se pide con `before`, con filtro por archivo y con `unattributed=true`
- **THEN** `run_health` es el mismo en los tres casos
- _Verificación pytest:_ `test_run_health_is_present_on_older_pages_file_filters_and_the_bucket` — **a crear**

#### Scenario: alerting sigue al umbral compartido

- **GIVEN** entradas con una y con dos corridas fallidas seguidas
- **WHEN** se serializan
- **THEN** `alerting` es falso con una y verdadero con dos
- _Verificación pytest:_ `test_run_health_alerting_follows_the_shared_threshold` — **a crear**

#### Scenario: un cursor retenido alerta por su cuenta desde la cuarta corrida

- **GIVEN** entradas con 3 y con 4 corridas `ok` retenidas, con y sin racha de fallas
- **WHEN** se serializan
- **THEN** `held_alerting` es falso con 3 y verdadero con 4, `failures_alerting` sigue a la racha, y
  `alerting` es verdadero con cualquiera de las dos causas
- _Verificación pytest:_ `test_run_health_alerting_is_either_cause_with_its_own_threshold` — **creado** (corrección RESILIENCE-001, `test_drive_sync_events_endpoint.py`, mutación exigida)

#### Scenario: held_runs cuenta sólo las corridas ok de corpus posteriores al último avance

- **GIVEN** un cursor que avanzó y, después, corridas `ok`, `skipped_locked`, `deferred`, `failed`, `ok` y una `initial` `ok`
- **WHEN** se lee `run_health`
- **THEN** `held_runs` es 2 y `cursor_held_since` es el `last_drained_at`
- _Verificación pytest:_ `test_held_runs_count_only_ok_corpus_runs_after_the_last_drain` — **creado** (`tests/integration/test_drive_sync_run_health.py`, mutación exigida)

#### Scenario: held_runs vuelve a cero cuando una corrida avanza el cursor

- **GIVEN** cuatro corridas `ok` y un `last_drained_at` igual al inicio de la última
- **WHEN** se lee `run_health`
- **THEN** `held_runs` es 0: la comparación es estricta
- _Verificación pytest:_ `test_held_runs_reset_when_a_run_advances_the_cursor` — **creado**

#### Scenario: sin cursor no hay nada retenido

- **GIVEN** corridas `ok` de una unidad sin fila de cursor
- **WHEN** se lee `run_health`
- **THEN** `held_runs` es 0 y `cursor_held_since` es `null`
- _Verificación pytest:_ `test_held_runs_is_zero_without_a_cursor` — **creado**

#### Scenario: un cursor que nunca drenó cuenta desde su creación

- **GIVEN** un cursor con `last_drained_at` nulo y cuatro corridas `ok`
- **WHEN** se lee `run_health`
- **THEN** `held_runs` es 4 y `cursor_held_since` es el `created_at` del cursor
- _Verificación pytest:_ `test_a_never_drained_cursor_is_held_since_its_creation` — **creado**

#### Scenario: el cursor leído es el de la propia org, también para el rol de barrido

- **GIVEN** dos orgs con cursor sobre el mismo `drive_id`
- **WHEN** leen la API (rol de app) y el worker (rol de barrido)
- **THEN** las dos leen el cursor de su org y el SQL devuelve una sola fila
- _Verificación pytest:_ `test_held_runs_read_the_own_org_cursor_for_both_roles` — **creado** (mutación exigida sobre el predicado de org)

#### Scenario: la racha cuenta las fallidas desde la última ok

- **GIVEN** corridas `ok`, `failed`, `failed` en ese orden
- **WHEN** se lee `run_health`
- **THEN** `consecutive_failures` es 2 y `failing_since` es el inicio de la primera fallida
- _Verificación pytest:_ `test_run_health_counts_failed_runs_since_the_latest_ok` — **a crear** (`tests/integration/test_drive_sync_run_health.py`)

#### Scenario: una corrida con lock tomado no corta la racha

- **GIVEN** corridas `failed`, `skipped_locked`, `failed`
- **WHEN** se lee `run_health`
- **THEN** `consecutive_failures` es 2
- _Verificación pytest:_ `test_run_health_ignores_skipped_locked_runs_in_the_streak` — **a crear** (mutación exigida)

#### Scenario: una corrida ok reinicia la racha

- **GIVEN** corridas `failed`, `failed`, `ok`
- **WHEN** se lee `run_health`
- **THEN** `consecutive_failures` es 0 y `last_outcome` es `ok`
- _Verificación pytest:_ `test_run_health_resets_after_an_ok_run` — **a crear**

#### Scenario: una entrada por unidad con sus colecciones

- **GIVEN** tres colecciones seleccionadas, dos de la unidad A y una de la B
- **WHEN** se lee `run_health`
- **THEN** hay dos entradas, cada una con sus `collection_ids`
- _Verificación pytest:_ `test_run_health_is_one_entry_per_drive_with_its_collections` — **a crear**

#### Scenario: una unidad sin corridas de corpus no tiene entrada

- **GIVEN** una colección seleccionada cuya unidad nunca corrió
- **WHEN** se lee `run_health`
- **THEN** no hay entrada para esa unidad
- _Verificación pytest:_ `test_run_health_omits_drives_without_corpus_runs` — **a crear**

#### Scenario: run_health no sale de la org

- **GIVEN** otra org con corridas fallidas sobre el mismo `drive_id`
- **WHEN** se lee `run_health` bajo el GUC de la primera
- **THEN** sus corridas no cuentan
- _Verificación pytest:_ `test_run_health_is_tenant_scoped` — **a crear**

#### Scenario: la lectura recorre el índice parcial

- **GIVEN** el mismo SQL compuesto que ejecuta la lectura
- **WHEN** se lo mide con `EXPLAIN`
- **THEN** el plan usa el índice parcial de corridas de corpus
- _Verificación pytest:_ `test_run_health_query_uses_the_partial_corpus_index` — **a crear**

#### Scenario: los campos del cable coinciden con el esquema de Python

- **GIVEN** el esquema de Python de la entrada y la interfaz TypeScript
- **WHEN** el test de contrato los compara
- **THEN** los campos son exactamente los mismos
- _Verificación vitest:_ `test_drive_sync_run_health_fields_match_the_python_schema` — **a crear** (`driveSyncEventsWireContract.test.ts`)

---

### Requirement: la-linea-de-auditoria-de-cambio-de-rol-tiene-una-sola-forma-para-sus-tres-origenes

La línea `admin_role_changed` (INFO, `mobeats_kb.audit`, después del commit) MUST tener **una sola
forma** para sus tres orígenes —`via=put_admin_role`, `via=post_users` y `via=bootstrap_cli`— con
organización, actor, objetivo, tipo anterior y posterior, Nivel y Sub-área anteriores, y sólo
identificadores. El tipo anterior de una fila recién creada MUST ser `absent`.

**El actor.** En `put_admin_role` y `post_users` el actor MUST ser el id del llamante autenticado.
**Única excepción:** con `via=bootstrap_cli` no hay sujeto autenticado, y la línea MUST decir
`actor_id=none`. MUST NOT fabricarse un actor —ni el id del objetivo ni un usuario de sistema— y
ningún otro origen MUST emitir `actor_id=none`.

**El piso de revocación** de los tres escritores MUST ser el mismo: el segundo entero siguiente del
reloj de la app.

#### Scenario: la línea representa absent, none y bootstrap_cli

- **GIVEN** el formateador de la línea de auditoría
- **WHEN** recibe una fila creada, sin actor y con `via=bootstrap_cli`
- **THEN** la línea dice `before_is_admin=absent`, `actor_id=none` y `via=bootstrap_cli`
- _Verificación pytest:_ `test_audit_line_renders_absent_none_and_bootstrap_cli` — **a crear** (`tests/unit/services/test_admin_role_audit.py`)

#### Scenario: el piso compartido es el segundo entero siguiente

- **GIVEN** el reloj de la app congelado en un instante con fracción
- **WHEN** se calcula el piso
- **THEN** es el segundo siguiente, con fracción cero
- _Verificación pytest:_ `test_revocation_floor_is_the_next_whole_second` — **a crear**
- _Verificación pytest:_ `test_put_admin_role_floor_is_the_next_whole_second` — **EXISTENTE**, cambia sólo el punto de monkeypatch del reloj

#### Scenario: los orígenes de la API siguen nombrando al actor

- **GIVEN** el logging real configurado
- **WHEN** un Admin promueve a un Miembro
- **THEN** la línea lleva su id como actor y `via=put_admin_role`
- _Verificación pytest:_ `test_admin_role_change_emits_one_audit_line_after_commit` — **EXISTENTE**, sin cambios


## RESTAURADO AL ARCHIVAR

**Nada, para los primeros tres deltas.** Los tres deltas originales de esta capability son
puramente aditivos (`ADDED`), no hay ningún bloque `MODIFIED` ni `REMOVED` entre ellos, y por lo
tanto ningún requirement fue sobrescrito ni condensado. Ese merge es la concatenación literal de
los 12 requirements en orden de cadena.

**Única excepción, agregada al archivar 2026-08-22:** el cuarto change, `query-project-existence-check`,
sí trae un bloque `MODIFIED` sobre `post-query` (fix W8). El delta llegó **completo y sin
degradación** — no hubo contenido de la base que perder ni restaurar: los 8 scenarios
pre-existentes de `post-query` se conservan verbatim y se agrega 1 nuevo (9 total). No aplica
ninguna restauración porque no hubo nada que el delta omitiera.

---

## Observaciones y huecos registrados al archivar

> **1. HUECO DE CONTRATO — `GET /projects/{project_id}/sources` no está especificado en ningún spec del repositorio.**
>
> Dos requirements de esta capability legislan sobre los *items de la respuesta* de ese endpoint:
> - `list-sources-response-exposes-id`, aportado por `web-source-upload-and-delete`
>   (`openspec/changes/web-source-upload-and-delete/specs/api-endpoints/spec.md:133-141`)
> - `list-sources-response-exposes-failure-code`, aportado por `sources-debt-paydown`
>   (`openspec/changes/sources-debt-paydown/specs/api-endpoints/spec.md:12-38`)
>
> Sin embargo **ningún spec define el endpoint GET de listado en sí**. `bloque-3-api-ingesta`
> especifica únicamente `dependency-require-action`, `post-projects-sources`, `post-query`,
> `post-documents-generate`, `post-validate-test-case` y `proyecto-invisible-retorna-403`; los
> deltas de agosto agregan `POST .../sources/upload`, `DELETE .../sources/{source_id}` y
> `GET .../sources/formats`, pero no el listado.
>
> Consecuencia: ambos requirements quedan anclados a un endpoint sin contrato propio — su
> autorización requerida, la forma completa del item, la paginación y los filtros no están
> normados en ninguna parte. **No se inventa el requirement faltante al archivar.** Se registra
> el hueco para que un cambio futuro especifique el endpoint de listado.

> **2. Divergencia `ManualConfig` ↔ frontend — retenida a sabiendas, NO reconciliada.**
>
> La capability `source-config-schema` congela `ManualConfig` como `{filename, content_type}`,
> mientras que el frontend eliminó el campo de texto libre `filename`. Esa divergencia está
> **explícita y conscientemente retenida**: el último scenario de
> `multipart-upload-manual-source` ("the 4 JSON source types and JSON manual remain unaffected")
> declara que un source `manual` creado por JSON *"still predictably ends `failed` (knowingly
> retained, not addressed by this change)"*. Ese texto se preserva **verbatim** en este merge y
> **no se reconcilia** al archivar.

> **3. Estilo de verificación de tests entre cadenas.**
>
> Los requirements de `bloque-3-api-ingesta` mapean cada scenario a un test nombrado mediante
> líneas `_Verificación pytest:_` (regla `openspec/config.yaml:47` — "Cada spec debe mapear a al
> menos un caso de prueba futuro"). Los deltas de agosto usan Given/When/Then sin nombrar el test:
> el mapeo a caso de prueba queda al nivel del scenario. Se preserva tal como fue redactado — **no
> se inventan nombres de test al archivar**. Ninguna línea `_Verificación_` existente fue
> eliminada en el merge.

### Requirement: el-listado-de-colecciones-declara-si-la-coleccion-tiene-carpeta-de-drive-vinculada

`GET /collections` MUST incluir, por ítem, un **booleano** que declare si esa colección tiene carpeta
de Drive vinculada. El campo MUST ser **aditivo**: `id` y `name` MUST seguir presentes con el mismo
nombre y el mismo tipo.

**El criterio MUST ser el mismo que usa el motor de sincronización** para decidir si una colección es
sincronizable: identidad de unidad **y** carpeta resueltas, las dos no nulas. Es el predicado de
`_SELECT_COLLECTION_LINK`, y su motivo ya está normado en `drive-sync-event-log`: el "vinculado
legacy" —texto de link sin identidad resuelta— **MUST NOT** contar como vinculado, porque no hay
carpeta que listar y la pantalla mostraría una colección que nunca va a tener eventos. Duplicar el
criterio con otro más laxo es la forma exacta del defecto que este campo existe para evitar.

El campo MUST derivarse en la **misma consulta** que ya trae `id` y `name` —las tres columnas viven
en la misma tabla—, y **MUST NOT** agregar una petición por colección ni una migración: no hay
columna nueva, sólo una proyección.

**Alternativas descartadas y por qué**, para que no se reabran en apply:

- *Un parámetro de filtro en el endpoint* (`?linked=true`): mueve una decisión de presentación al
  servidor y le da a un mismo endpoint dos significados según un flag; el booleano deja que cada
  pantalla decida, que es lo que hace falta —la bitácora filtra, `/sources` y chat no—.
- *Un endpoint nuevo*: es una superficie más para autorizar y mantener por un booleano.

La autorización **MUST NOT** cambiar: el listado sigue saliendo del conjunto resuelto del llamante y
el campo **MUST NOT** revelar nada de una colección que el llamante no ve. El campo **MUST NOT**
exponer el identificador de la unidad ni el de la carpeta ni ningún valor de configuración de la
credencial —sólo el booleano—, con el mismo criterio que el listado de fuentes.

**El archivo `projects.py` NO se renombra en este cambio**, ni la ruta, ni ninguna ruta de API. Es
alcance aparte y rompería clientes; el nombre del módulo ya está declarado como deriva en su propio
docstring.

#### Scenario: una colección con carpeta vinculada se declara vinculada

- **GIVEN** una colección del conjunto resuelto con identidad de unidad y carpeta resueltas
- **WHEN** se llama a `GET /collections`
- **THEN** su ítem declara el booleano en verdadero, además de `id` y `name`
- _Verificación pytest:_ `test_list_collections_flags_a_collection_with_a_resolved_drive_link` — **EXISTENTE**

#### Scenario: una colección sin carpeta y una con vínculo legacy se declaran NO vinculadas

- **GIVEN** una colección sin ningún dato de Drive y otra con vínculo **legacy** —link guardado sin
  identidad resuelta—
- **WHEN** se llama a `GET /collections`
- **THEN** las dos declaran el booleano en falso
- _Verificación pytest:_ `test_list_collections_does_not_flag_an_unlinked_or_legacy_collection` — **EXISTENTE**
  (los dos casos en un solo test: separados, el mutante que chequea **una sola** de las dos columnas
  sobrevive al caso "sin ningún dato" y sólo muere en el legacy)

#### Scenario: el campo es aditivo y no rompe a los consumidores actuales

- **GIVEN** el contrato vigente de `GET /collections`
- **WHEN** se llama al endpoint
- **THEN** cada ítem sigue trayendo `id` y `name` con el mismo tipo
- _Verificación pytest:_ `test_list_collections_keeps_id_and_name_unchanged` — **EXISTENTE**
- _Y verificación vitest:_ el contrato de cable del frontend MUST reflejar el campo nuevo en
  `types/api.ts`; el typecheck es el verificador de que ningún consumidor lo lea con otro nombre

#### Scenario: el listado no filtra configuración de la credencial

- **GIVEN** una colección vinculada
- **WHEN** se llama a `GET /collections`
- **THEN** el cuerpo no contiene el identificador de unidad, el de carpeta ni ningún valor de
  configuración de la credencial
- _Verificación pytest:_ `test_list_collections_never_leaks_drive_identifiers` — **EXISTENTE**

### Requirement: los-errores-de-gestion-de-usuarios-llevan-un-code-cerrado

Los rechazos de negocio de las rutas de gestión de usuarios (`POST /users`, `DELETE /users/{user_id}`,
`PUT /users/{user_id}/deactivation`, `POST /users/{user_id}/invitation`) MUST responder
`application/problem+json` con un miembro `code` de este conjunto **cerrado**:

| `code` | HTTP | Extensión | Cuándo |
|---|---|---|---|
| `email_domain_not_allowed` | 422 | `allowed_domains` (ordenada alfabéticamente) | alta o reenvío fuera de dominio |
| `self_action_forbidden` | 422 | — | el objetivo es el propio llamante (borrar, desactivar, reactivar) |
| `user_not_pending` | 409 | — | borrar o reenviar a un usuario que no está `pending` |
| `user_referenced` | 409 | — | una FK impide borrar la fila |
| `last_active_admin` | 409 | — | desactivar al último Admin activo |
| `invitations_disabled` | 409 | — | reenviar con el envío de invitaciones apagado |
| `invitation_cooldown` | 429 | `retry_after_seconds` + header `Retry-After` | < 60 s del último envío |
| `invitation_daily_limit` | 429 | `retry_after_seconds` + header `Retry-After` | 5 envíos en las últimas 24 h |

Los miembros de extensión MUST estar **ausentes**, no en `null`, cuando no aplican. El `detail` MUST
ser un texto fijo en inglés por `code`, sin ids ni emails; la copia de usuario la arma el frontend por
`code`. Un id inexistente o de otra organización MUST seguir respondiendo 404 indistinguible (RLS),
sin `code`.

#### Scenario: cada code tiene su status, su detail fijo y solo sus extensiones

- **GIVEN** el handler del error de gestión de usuarios
- **WHEN** se produce cada `code` de la tabla
- **THEN** la respuesta lleva el status de su fila, `code`, un `detail` fijo, y solo las extensiones de su fila (las demás ausentes)
- _Verificación pytest (unit):_ `test_user_management_error_maps_each_code_to_its_status_and_extensions` (`test_rfc7807_handlers.py`) — a crear

#### Scenario: el detail no filtra ids ni emails

- **GIVEN** un rechazo `email_domain_not_allowed` por `x@gmail.com`
- **WHEN** se lee la respuesta
- **THEN** ni `detail` ni ningún otro miembro contiene `x@gmail.com` ni el id del usuario
- _Verificación pytest (unit):_ `test_user_management_error_detail_never_contains_ids_or_emails` — a crear

### Requirement: delete-users-elimina-solo-un-usuario-pending

`DELETE /users/{user_id}` MUST existir, autorizar con
`require_org("crear_editar_desactivar_usuarios")` y borrar físicamente la fila **solo si está
`pending`** (cancela la invitación: nunca inició sesión, no tiene datos propios). Responde **204**.

Orden de verificaciones: objetivo = llamante → 422 `self_action_forbidden`; no existe (o es de otra
organización) → 404; no está `pending` → 409 `user_not_pending`. La fila MUST bloquearse antes de
decidir y el borrado MUST condicionarse a `status='pending'`, de modo que una activación concurrente
que gane la carrera produzca 409 y nunca el borrado de un `active`. Una FK que referencie la fila
MUST responder 409 `user_referenced`, nunca 500 ni cascada. Un `user_id` que no es UUID MUST
responder 422.

Un usuario `active` o `inactive` MUST NOT poder borrarse por API: se desactiva
(`put-users-deactivation-desactiva-y-reactiva`). **Borrar un `pending` no bloquea su ingreso** si el
aprovisionamiento self-service está activo (`identity-provisioning §borrar-un-pending-no-bloquea-su-login-con-self-service`).

#### Scenario: borrar un pending devuelve 204 y la fila desaparece

- **GIVEN** un usuario `pending` y un llamante con el permiso
- **WHEN** `DELETE /users/{id}`
- **THEN** 204 y la fila no existe
- _Verificación pytest (integración):_ `test_delete_users_removes_a_pending_user_with_204` — a crear

#### Scenario: un active o un inactive no se borra

- **GIVEN** un usuario `active` y otro `inactive`
- **WHEN** `DELETE /users/{id}` para cada uno
- **THEN** 409 `user_not_pending` y las dos filas siguen intactas
- _Verificación pytest (integración):_ `test_delete_users_on_a_non_pending_user_returns_409_and_keeps_the_row` — a crear (mutante obligatorio: quitar `AND status='pending'`)

#### Scenario: la activación que gana la carrera impide el borrado

- **GIVEN** un `pending` cuyo primer login retiene el lock de la fila en otra sesión
- **WHEN** llega `DELETE /users/{id}` y después la activación confirma
- **THEN** el `DELETE` responde 409 y la fila queda `active`; en el orden inverso, el borrado gana y el login responde 401
- _Verificación pytest (integración, dos sesiones):_ `test_delete_users_racing_the_first_login_never_deletes_an_active_user` — a crear (mutante obligatorio: quitar el `FOR UPDATE`)

#### Scenario: nadie se borra a sí mismo

- **GIVEN** un llamante con el permiso
- **WHEN** `DELETE /users/{su propio id}`
- **THEN** 422 `self_action_forbidden` y ninguna escritura
- _Verificación pytest (integración):_ `test_delete_users_on_self_returns_422` — a crear (mutante obligatorio: quitar el chequeo)

#### Scenario: sin permiso, id inexistente, de otra org o no UUID

- **GIVEN** un llamante sin el permiso, y otro con el permiso
- **WHEN** el primero borra un `pending`; el segundo borra un id inexistente, uno de otra organización y `not-a-uuid`
- **THEN** 403; 404 y 404 indistinguibles; 422 — sin escritura en ningún caso
- _Verificación pytest (integración):_ `test_delete_users_rejects_without_permission_unknown_cross_org_and_non_uuid_ids` — a crear

#### Scenario: una FK que referencia la fila es 409, no 500

- **GIVEN** un `pending` referenciado por otra fila
- **WHEN** `DELETE /users/{id}`
- **THEN** 409 `user_referenced` y la fila sigue existiendo
- _Verificación pytest (integración):_ `test_delete_users_referenced_by_a_foreign_key_returns_409_not_500` — a crear

### Requirement: put-users-deactivation-desactiva-y-reactiva

`PUT /users/{user_id}/deactivation` MUST existir, autorizar con
`require_org("crear_editar_desactivar_usuarios")` y aceptar exactamente `{"deactivated": <bool
estricto>}`: un campo extra o un valor no booleano MUST responder 422. Responde 200 con el item del
usuario en la forma de `GET /users`.

| Desde | `deactivated` | Hacia | Efecto |
|---|---|---|---|
| `pending` o `active` | `true` | `inactive` | `tokens_valid_from` sube al **piso de revocación** compartido (nunca `now()` de la base) con `GREATEST`, como el logout: nunca baja un piso ya mayor |
| `inactive` | `false` | `pending` si nunca inició sesión (`idp_subject` nulo); si no, `active` | `tokens_valid_from` **no** baja |
| ya en el estado pedido | — | sin cambio | 200 sin escritura, sin mover el piso y sin auditoría |

Reactivar a quien nunca inició sesión MUST devolverlo a `pending`: `active` sin `idp_subject` viola
`users_active_requires_idp_subject` (`identity-provisioning`), y además es la verdad.

Orden de verificaciones: llamante = objetivo → 422 `self_action_forbidden`; no existe → 404; desactivar
al último Admin activo (`is_admin AND status='active'`) → 409 `last_active_admin`. La ruta MUST tomar
los locks en el **mismo orden** que `PUT /users/{user_id}/admin` —primero los Admins activos, después
el objetivo— para no producir deadlock entre las dos.

#### Scenario: desactivar un active corta su sesión

- **GIVEN** un usuario `active` con un token que hoy pasa
- **WHEN** `PUT /users/{id}/deactivation` con `{"deactivated": true}`
- **THEN** 200, la fila queda `inactive`, `tokens_valid_from` subió al piso y su próximo request es 401
- _Verificación pytest (integración):_ `test_deactivation_of_an_active_user_moves_the_floor_and_returns_401_next` — a crear (mutante obligatorio: quitar el piso)

#### Scenario: desactivar con un reloj atrasado no baja el piso

- **GIVEN** un usuario `active` cuyo `tokens_valid_from` ya es posterior al reloj de la aplicación (lo subió otro escritor desde un pod con el reloj adelantado)
- **WHEN** se lo desactiva
- **THEN** 200, la fila queda `inactive` y `tokens_valid_from` conserva el valor previo
- _Verificación pytest (integración):_ `test_deactivation_never_lowers_a_floor_already_in_the_future` (mutante: quitar `GREATEST`)

#### Scenario: desactivar un pending lo deja inactive

- **GIVEN** un usuario `pending`
- **WHEN** se lo desactiva
- **THEN** 200 y la fila queda `inactive`
- _Verificación pytest (integración):_ `test_deactivation_of_a_pending_user_leaves_it_inactive` — a crear

#### Scenario: reactivar devuelve a pending a quien nunca entró y a active a quien sí

- **GIVEN** un `inactive` con `idp_subject` nulo y otro con `idp_subject`
- **WHEN** se reactiva cada uno
- **THEN** el primero queda `pending`, el segundo `active`, y `tokens_valid_from` no cambia en ninguno
- _Verificación pytest (integración):_ `test_reactivation_returns_pending_without_idp_subject_and_active_with_it` — a crear (mutante obligatorio: `CASE` → siempre `'active'`)

#### Scenario: pedir el estado actual es un no-op

- **GIVEN** un `inactive`, y la configuración real de logging leída en el logger raíz
- **WHEN** se lo desactiva otra vez
- **THEN** 200, `tokens_valid_from` no cambia y no hay línea de auditoría
- _Verificación pytest (integración):_ `test_deactivation_to_the_current_state_is_a_noop_without_floor_or_audit` — a crear

#### Scenario: nadie se desactiva a sí mismo

- **GIVEN** un llamante con el permiso
- **WHEN** `PUT /users/{su propio id}/deactivation` con `true`
- **THEN** 422 `self_action_forbidden` y ninguna escritura
- _Verificación pytest (integración):_ `test_deactivation_on_self_returns_422` — a crear

#### Scenario: no se desactiva al último Admin activo, ni en carrera

- **GIVEN** dos Admins activos y un Miembro con el permiso
- **WHEN** el Miembro desactiva a los dos en dos sesiones concurrentes
- **THEN** una responde 200 y la otra 409 `last_active_admin`; queda un Admin activo
- _Verificación pytest (integración, dos sesiones):_ `test_concurrent_deactivation_of_the_two_last_admins_leaves_one_active` — a crear (mutante obligatorio: `if not others` → `if False`)

#### Scenario: desactivar y cambiar el rol en paralelo no producen deadlock

- **GIVEN** una sesión que retiene los locks de `PUT /users/{id}/admin`
- **WHEN** otra sesión desactiva al mismo usuario
- **THEN** la segunda espera y termina sin error de deadlock
- _Verificación pytest (integración, dos sesiones):_ `test_deactivation_and_admin_role_change_take_locks_in_the_same_order` — a crear

#### Scenario: el cuerpo es estricto

- **GIVEN** un llamante con el permiso
- **WHEN** el cuerpo es `{"deactivated": "true"}`, `{}` o `{"deactivated": true, "status": "active"}`
- **THEN** 422 en los tres y ninguna escritura
- _Verificación pytest (unit):_ `test_deactivation_body_rejects_non_bool_missing_and_extra_fields` — a crear

#### Scenario: sin permiso, 403

- **GIVEN** un llamante sin `crear_editar_desactivar_usuarios`
- **WHEN** `PUT /users/{id}/deactivation`
- **THEN** 403 y ninguna escritura
- _Verificación pytest (integración):_ `test_deactivation_without_permission_returns_403` — a crear

### Requirement: post-users-invitation-reenvia-la-invitacion-de-un-pending

`POST /users/{user_id}/invitation` MUST existir, autorizar con
`require_org("crear_editar_desactivar_usuarios")`, y reenviar la invitación según
`user-invitations` (destinatario de la fila, regla de dominio, ventana deslizante). No es idempotente:
cada llamada exitosa envía. Orden: envío apagado → 409 `invitations_disabled`; no existe → 404; no
está `pending` → 409 `user_not_pending`; fuera de dominio → 422 `email_domain_not_allowed`; límite →
429. Responde 200 con el resultado (`sent` o `failed` y, si falló, su código cerrado).

#### Scenario: con el envío apagado, 409 sin tocar la fila

- **GIVEN** el flag de invitaciones apagado y un `pending`
- **WHEN** `POST /users/{id}/invitation`
- **THEN** 409 `invitations_disabled` y `invitation_last_sent_at` no cambia
- _Verificación pytest (integración):_ `test_resend_invitation_with_the_flag_off_returns_409_and_claims_nothing` — a crear

#### Scenario: sin permiso o sobre otra organización

- **GIVEN** un llamante sin el permiso, y otro con él
- **WHEN** el primero reenvía a un `pending`; el segundo, a un `pending` de otra organización
- **THEN** 403; 404 indistinguible de un id inexistente — sin envío en ningún caso
- _Verificación pytest (integración):_ `test_resend_invitation_without_permission_or_cross_org_sends_nothing` — a crear

### Requirement: put-users-display-name-edita-el-nombre-de-un-usuario

`PUT /users/{user_id}/display-name` MUST existir, autorizar con
`require_org("crear_editar_desactivar_usuarios")` —la misma clave que crea, desactiva y borra; MUST
NOT introducirse una clave nueva— y aceptar exactamente `{"display_name": <string>}`:

- Un campo extra, un `display_name` ausente o que no sea string MUST responder 422.
- El valor MUST recortarse de espacios en los extremos **antes** de validar su longitud; los espacios
  internos se conservan. Tras el recorte MUST tener entre **1 y 200** caracteres. El tope de 200 es el
  **mismo** que el del nombre derivado del alta (`post-users-crea-usuario-pending-con-area-y-nivel-o-admin`).
- Responde **200** con el item del usuario en la forma de `GET /users` (`UserManagementItem`).

Este endpoint es **dedicado** y no una extensión de `PATCH /users/{user_id}`: ese `PATCH` limpia el
sujeto ante un cuerpo vacío o parcial y rechaza objetivos Admin, y lo gatea otra clave.

**Qué escribe.** La escritura MUST nombrar **solo** la columna `display_name`: estado, sujeto,
`tokens_valid_from`, `idp_subject` e `invitation_last_sent_at` MUST quedar intactos. La fila MUST
bloquearse antes de decidir. Un valor que, tras el recorte, es **idéntico** (comparación exacta, con
mayúsculas) al guardado MUST responder 200 **sin escritura y sin auditoría**.

**A quién.** MUST permitirse sobre cualquier estado (`pending`, `active`, `inactive`), sobre un
objetivo administrador y sobre el propio llamante: renombrar no cambia acceso ni sesión.

**Errores.** Un id inexistente o de otra organización MUST responder 404 indistinguible (RLS), sin
`code`, con la misma forma que las demás rutas de usuarios. Un `user_id` que no es UUID MUST
responder 422. Ninguna respuesta de esta ruta lleva `code`.

**Propagación.** El nombre nuevo MUST ser el que vean, desde la respuesta siguiente, `GET /users`,
`GET /users/directory`, `GET /me` del renombrado y el saludo de toda invitación posterior a un
`pending` (`user-invitations`: el destinatario se lee de la fila).

#### Scenario: renombrar devuelve la fila con la forma del listado

- **GIVEN** un usuario `active` y un llamante con el permiso
- **WHEN** `PUT /users/{id}/display-name` con `{"display_name": "Ana Pérez"}`
- **THEN** 200 con la forma de un item de `GET /users` y `display_name="Ana Pérez"`; un `GET /users` posterior muestra el mismo valor
- _Verificación pytest (integración):_ `test_put_display_name_renames_and_returns_the_listing_shape` (`tests/integration/test_users_rename.py`)

#### Scenario: el valor se recorta antes de medir su longitud

- **GIVEN** el cuerpo de la ruta
- **WHEN** se valida `"  Ana  Pérez  "`, un nombre de 200 caracteres rodeado de espacios y uno de 201 caracteres
- **THEN** el primero queda `"Ana  Pérez"`, el segundo se acepta con 200 caracteres y el tercero es 422
- _Verificación pytest (unit):_ `test_display_name_request_strips_before_validating_the_length` (`tests/unit/test_users_router.py`) (mutante obligatorio: validar la longitud antes del recorte)

#### Scenario: el cuerpo es estricto

- **GIVEN** un llamante con el permiso
- **WHEN** el cuerpo es `{}`, `{"display_name": "   "}`, `{"display_name": 5}` o `{"display_name": "Ana", "email": "x@tekiio.com"}`
- **THEN** 422 en los cuatro y ninguna escritura
- _Verificación pytest (unit):_ `test_display_name_request_rejects_missing_blank_non_string_and_extra_fields` (`tests/unit/test_users_router.py`)

#### Scenario: la escritura toca solo display_name

- **GIVEN** un usuario `active` con Área, Nivel, `idp_subject`, `tokens_valid_from` e `invitation_last_sent_at` poblados
- **WHEN** se lo renombra
- **THEN** todas las columnas de la fila salvo `display_name` son iguales a las de antes
- _Verificación pytest (integración):_ `test_put_display_name_writes_only_the_display_name_column` (`tests/integration/test_users_rename.py`) (mutante obligatorio: agregar `tokens_valid_from` u otra columna al `UPDATE`)

#### Scenario: se permite sobre cualquier estado, sobre un Admin y sobre uno mismo

- **GIVEN** un `pending`, un `inactive`, un administrador y el propio llamante
- **WHEN** se renombra a cada uno
- **THEN** los cuatro responden 200 y conservan su estado y su tipo de sujeto
- _Verificación pytest (integración):_ `test_put_display_name_allows_pending_inactive_admin_and_self_targets` (`tests/integration/test_users_rename.py`)

#### Scenario: el mismo nombre es un no-op

- **GIVEN** un usuario con `display_name="Ana"`, y la configuración real de logging leída en el logger raíz
- **WHEN** `PUT /users/{id}/display-name` con `{"display_name": " Ana "}`
- **THEN** 200, la fila no se reescribe (su `xmin` no cambia) y no hay línea de auditoría
- _Verificación pytest (integración):_ `test_put_display_name_with_the_current_value_is_a_noop_without_write_or_audit` (`tests/integration/test_users_rename.py`) (mutante obligatorio: quitar el corte por valor idéntico)

#### Scenario: sin la clave de gestión de usuarios, 403

- **GIVEN** el sujeto Admin con `crear_editar_desactivar_usuarios` destildada y las demás claves concedidas, y por separado un Miembro
- **WHEN** cada uno llama a `PUT /users/{id}/display-name`
- **THEN** 403 en los dos y la fila no cambia
- _Verificación pytest (integración):_ `test_put_display_name_without_the_user_management_key_returns_403` (`tests/integration/test_users_rename.py`) (mutante obligatorio: cambiar la clave del gate por otra clave de administración)

#### Scenario: id inexistente, de otra organización o no UUID

- **GIVEN** un llamante con el permiso
- **WHEN** renombra un id inexistente, uno de otra organización y `not-a-uuid`
- **THEN** 404 y 404 indistinguibles y sin `code`; 422 — sin escritura en ningún caso
- _Verificación pytest (integración):_ `test_put_display_name_rejects_unknown_cross_org_and_non_uuid_ids` (`tests/integration/test_users_rename.py`)

#### Scenario: la invitación posterior a un pending saluda con el nombre nuevo

- **GIVEN** un `pending` renombrado a "Lucía Gómez" y el envío de invitaciones habilitado con un adapter de correo de prueba
- **WHEN** `POST /users/{id}/invitation`
- **THEN** el mensaje enviado saluda `Hola Lucía Gómez:`
- _Verificación pytest (integración):_ `test_resend_invitation_after_a_rename_greets_with_the_new_name` (`tests/integration/test_users_invitation.py`)

### Requirement: las-acciones-de-ciclo-de-vida-se-auditan-solo-con-ids

Después del commit de un borrado, una desactivación, una reactivación o un **renombre efectivos**,
MUST emitirse exactamente una línea `user_lifecycle_changed` en `INFO` por `mobeats_kb.audit` con
`org_id`, `actor_id`, `target_id`, `action=deleted|deactivated|reactivated|renamed`, `before_status` y
`after_status` (`absent` tras borrar; en un renombre los dos son el estado actual de la fila, que no
cambia). MUST NOT contener emails ni nombres: la línea de un renombre MUST NOT llevar ni el nombre
anterior ni el nuevo. Un rechazo (403, 404, 409, 422) o un no-op —incluido renombrar con el mismo
valor— MUST NOT emitirla.
(Previously: solo borrado, desactivación y reactivación emitían la línea; renombrar no existía.)

#### Scenario: cada acción efectiva emite una línea con ids

- **GIVEN** la configuración real de logging leída en el logger raíz
- **WHEN** se borra un `pending`, se desactiva un `active` y se lo reactiva
- **THEN** hay exactamente tres líneas `user_lifecycle_changed`, una por acción, con sus estados, y ninguna contiene un email
- _Verificación pytest (integración):_ `test_user_lifecycle_audit_lines_carry_ids_and_statuses_only` — a crear

#### Scenario: un rechazo no se audita

- **GIVEN** la configuración real de logging leída en el logger raíz
- **WHEN** se intenta borrar un `active` (409) y desactivarse a sí mismo (422)
- **THEN** no hay ninguna línea `user_lifecycle_changed`
- _Verificación pytest (integración):_ `test_rejected_lifecycle_actions_emit_no_audit_line` — a crear

#### Scenario: un renombre efectivo emite una línea sin nombres

- **GIVEN** la configuración real de logging leída en el **logger raíz** (no solo `caplog`), y un usuario `active` llamado "Ana Viejo"
- **WHEN** se lo renombra a "Ana Nuevo"
- **THEN** hay exactamente una línea `user_lifecycle_changed` en `INFO` con `action=renamed`, `org_id`, `actor_id`, `target_id` y `before_status=active after_status=active`, y no contiene "Ana Viejo", "Ana Nuevo" ni el email
- _Verificación pytest (integración):_ `test_put_display_name_emits_one_renamed_audit_line_without_names` (`tests/integration/test_users_rename.py`) (mutante obligatorio: `.info` → `.debug`; `caplog` sobrevive a ese mutante)

#### Scenario: un renombre rechazado no se audita

- **GIVEN** la configuración real de logging leída en el logger raíz
- **WHEN** se renombra sin permiso (403), un id inexistente (404) y con un cuerpo en blanco (422)
- **THEN** no hay ninguna línea `user_lifecycle_changed`
- _Verificación pytest (integración):_ `test_rejected_renames_emit_no_audit_line` (`tests/integration/test_users_rename.py`)

### Requirement: post-retry-reencola-una-fuente-fallida-reintentable

`POST /collections/{collection_id}/sources/{source_id}/retry` MUST existir, sin cuerpo, autorizado con
`require_admin_subject()` — el mismo sujeto que el borrado y la subida; **MUST NOT** introducir una
clave de permiso nueva. Re-encola la ingesta de una fuente `failed` cuyo código de fallo pertenece a la
lista cerrada de reintentables (`ingestion-pipeline §reintento-de-fuente-fallida-con-lista-cerrada-de-codigos`).

| Código | Cuándo |
|---|---|
| 202 | Fuente reintentable: queda `queued`, sin diagnóstico, y su job de ingesta se encoló. Cuerpo `{source_id, job_id, status: "queued"}`, la misma forma que `CreateSourceResponse` |
| 401 | Sin token o token revocado |
| 403 | El llamante no es el sujeto Admin, o la colección no está en su conjunto resuelto |
| 404 | `source_id` que no parsea como UUID (sin tocar la base, mismo criterio que el `DELETE`), fuente inexistente, borrada, de otra colección o de otra organización (RLS). El mismo 404, sin oráculo de existencia |
| 409 | La fuente no está `failed` —incluido el segundo clic sobre una ya re-encolada— o su código de fallo no es reintentable. La fuente MUST quedar exactamente como estaba y nada se encola |
| 503 | La transición se hizo pero el encolado falló: la fuente MUST volver a `failed` con su diagnóstico **previo** (mismo código de fallo que antes del pedido) |

El `source_id` de la respuesta MUST ser el id canónico leído de la fila, nunca el string del path. Por
cada reintento aceptado MUST emitirse **una** línea de log a nivel `INFO` con `org_id`,
`collection_id`, `source_id` y el código de fallo previo; MUST NOT incluir el diagnóstico crudo, el
nombre del documento ni contenido del cliente. No se persiste auditoría en base. Un borrado que llegue
después del encolado lo cubren los cercos de borrado del worker
(`ingestion-pipeline §pipeline-descarga-raw-parsea-chunk-persiste`, pasos 0 y 5); este requirement no
los re-especifica.

#### Scenario: una fuente fallida reintentable queda en cola con su job

- **GIVEN** Postgres real y una fuente `failed` con diagnóstico `embedding_throttled: …`
- **WHEN** el sujeto Admin llama al `POST .../retry`
- **THEN** responde 202 con `{source_id, job_id, status: "queued"}`, la fila queda `queued` sin `config.error`, y se encoló un job de ingesta con el payload de la fila
- _Verificación pytest:_ `test_retry_flips_a_retryable_failed_source_to_queued_and_enqueues_its_ingest_job` (`tests/integration/test_retry_source_endpoint.py`)

#### Scenario: una fuente no fallida, o un segundo clic, es 409 sin efectos

- **GIVEN** una fuente `completed`, y por separado una fuente que acaba de reintentarse
- **WHEN** se llama al `POST .../retry` sobre cada una
- **THEN** las dos responden 409, ninguna cambia de estado y no se encola ningún job
- _Verificación pytest:_ `test_retry_of_a_source_that_is_not_failed_returns_409_and_enqueues_nothing` (`tests/integration/test_retry_source_endpoint.py`; incluye dos llamadas consecutivas sobre la misma fuente)

#### Scenario: un código no reintentable es 409 y la fuente sigue fallida

- **GIVEN** una fuente `failed` por cada código de `parse_failed`, `no_text_extracted`, `drive_fetch_failed`, `drive_too_large`, `invalid_job_payload` y `unknown`
- **WHEN** se llama al `POST .../retry`
- **THEN** responde 409, la fuente sigue `failed` con el mismo diagnóstico y no se encola nada
- _Verificación pytest:_ `test_retry_of_a_non_retryable_failure_code_returns_409_and_leaves_the_source_failed` (`tests/integration/test_retry_source_endpoint.py`; parametrizado sobre los seis)

#### Scenario: id inválido, inexistente, borrado o de otra colección es 404

- **GIVEN** un `source_id` que no parsea, uno inexistente, uno soft-deleteado y uno de otra colección del mismo llamante
- **WHEN** se llama al `POST .../retry`
- **THEN** los cuatro responden 404 y ninguna fila cambia
- _Verificación pytest:_ `test_retry_returns_404_for_an_unparseable_unknown_deleted_or_foreign_collection_source` (`tests/integration/test_retry_source_endpoint.py`)

#### Scenario: una fuente de otra organización es 404

- **GIVEN** una fuente `failed` reintentable de otra organización
- **WHEN** el sujeto Admin llama al `POST .../retry` con su id
- **THEN** responde 404 y la fuente de la otra organización queda intacta
- _Verificación pytest:_ `test_retry_returns_404_for_a_source_of_another_org` (`tests/integration/test_retry_source_endpoint.py`)

#### Scenario: un encolado fallido devuelve 503 y restaura el diagnóstico previo

- **GIVEN** una fuente `failed` con diagnóstico `orphaned: …` y una cola que rechaza el encolado
- **WHEN** se llama al `POST .../retry`
- **THEN** responde 503 y la fuente vuelve a `failed` con exactamente el diagnóstico previo (su código sigue siendo `orphaned`)
- _Verificación pytest:_ `test_retry_restores_failed_with_the_previous_diagnostic_when_enqueue_fails` (`tests/integration/test_retry_source_endpoint.py`)

#### Scenario: el reintento aceptado deja una línea de auditoría sin contenido del cliente

- **GIVEN** una fuente reintentable cuyo diagnóstico y nombre contienen textos distinguibles
- **WHEN** el reintento se acepta
- **THEN** el logger raíz real recibe exactamente un registro `INFO` con `org_id`, `collection_id`, `source_id` y el código previo, y ninguno de los dos textos aparece en él
- _Verificación pytest:_ `test_an_accepted_retry_logs_ids_and_previous_code_without_customer_content` (`tests/unit/test_retry_failed_source_use_case.py`; MUST aseverar el nivel contra el logger raíz real, no solo con `caplog`, que deja pasar la mutación `.info`→`.debug`)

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
- _Verificación pytest (integración):_ `test_a_member_with_the_grant_downloads_outside_the_admin_sources_surface`

#### Scenario: la ruta usa require_content_reader

- **GIVEN** la app de producción
- **WHEN** se inspecciona la dependencia de autorización de `GET /sources/{source_id}/download`
- **THEN** es `require_content_reader()` y no `require()`, `require_admin_subject()` ni `require_scope()`
- _Verificación pytest (unit):_ `test_source_download_route_is_gated_by_require_content_reader`
