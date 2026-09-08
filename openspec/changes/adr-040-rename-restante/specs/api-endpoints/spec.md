# Delta for api-endpoints

> Rename mecánico: todo segmento `/projects/{project_id}/...` referido a una COLECCIÓN pasa a
> `/collections/{collection_id}/...`. Salvo nota en contrario, cada scenario copiado abajo sufre
> **únicamente** esa sustitución literal en GIVEN/WHEN/THEN — nombres de verificador, status codes y
> el resto del comportamiento NO cambian. `project_identifier`/`api_url` del conector `openproject`
> MUST NOT tocarse (otro campo, mismo prefijo por coincidencia léxica).

## RENAMED Requirements

### Requirement: post-projects-sources → post-collections-sources

(Reason: el requirement fija el contrato de `POST /projects/{project_id}/sources`; tras el rename
la ruta es `POST /collections/{collection_id}/sources`, y el nombre del requirement encodeaba el
segmento viejo — es uno de los dos IDs señalados explícitamente en el brief de este cambio.)
(Migration: los 4 escenarios existentes (201/401/403/422) se copian con la sustitución mecánica de
arriba. Verificadores sin cambio de nombre: `test_post_sources_analyst_returns_201`,
`test_post_sources_no_auth_returns_401`, `test_post_sources_viewer_returns_403`,
`test_post_sources_invalid_config_returns_422`.)

### Requirement: proyecto-invisible-retorna-403 → coleccion-invisible-retorna-403

(Reason: **contradicción con el brief encontrada en el árbol** — el brief afirma que solo DOS IDs de
requirement encodean la palabra vieja; este es un TERCERO, y su propio cuerpo ya habla de
"colección" en prosa mientras el ID sigue en español "proyecto". Se lo trata igual que los dos
señalados: es un rename de ID, no solo de prosa.)
(Migration: mismo comportamiento — un `collection_id` fuera del conjunto resuelto del sujeto MUST
seguir devolviendo 403 sin distinguir "no existe" de "existe pero no sos miembro". Escenario
`POST /collections/{id}/sources con collection_id no visible retorna 403`, verificador sin cambio
de nombre: `test_post_sources_invisible_project_returns_403` — **a reapuntar en tasks**, el nombre
sobrevive la migración de ID solo si se decide no renombrarlo también; si se renombra, usar
`test_post_sources_invisible_collection_returns_403`.)

## MODIFIED Requirements

### Requirement: dependency-require-action

MUST existir una dependency de autorización parametrizada `require(permission: str | None = None)`
(`api/dependencies/rbac.py:167`) que:
1. Extrae los `Claims` via `Depends(get_current_claims)`.
2. Extrae `collection_id` del path o body de la request — leído por un resolver que MUST NOT
   compartir nombre de path-param con ninguna ruta que no sea de colección (ver
   `rbac-authorization §el-resolver-de-collection-id-no-comparte-clave-de-path-con-otra-ruta`, este
   mismo cambio).
3. Resuelve la autorización contra el `AccessProfile` del sujeto: pertenencia de la colección al
   conjunto resuelto y, cuando se pasó un permiso nombrado, tenencia de ese permiso. **Nunca** lee
   `claims.roles` — lo prohíbe un guard AST.
4. Si autorizado: retorna los `Claims` al handler.
5. Si no autenticado: propaga `AuthError` → 401.
6. Si no autorizado: propaga `ForbiddenError` → 403.

`collection_id is None` MUST lanzar `ForbiddenError` incondicionalmente. La dependency MUST ser
fail-closed.
(Previously: el paso 2 decía `project_id`, sin la restricción de la nota 2 — la restricción es
nueva, agregada por el hazard de este cambio, no una mera renombrada de palabra.)

#### Scenario: dependency `require("permiso")` con el permiso concedido retorna claims

- **GIVEN** un sujeto con `gestionar_fuentes_propias` concedido y `col-1` en su conjunto resuelto
- **WHEN** se invoca `require("gestionar_fuentes_propias")` con esos claims
- **THEN** la dependency retorna los `Claims` sin lanzar excepción
- _Verificación pytest:_ `test_require_write_with_sufficient_role_returns_claims`

#### Scenario: require con collection_id ausente rechaza incondicionalmente

- **GIVEN** un `collection_id` que resuelve a `None` (path ausente y sin campo requerido en el body)
- **WHEN** se invoca `require()` **sin permiso nombrado**
- **THEN** se lanza `ForbiddenError`, nunca los claims sin autorizar
- _Verificación pytest:_ `test_require_with_project_id_none_raises_forbidden_unconditionally` — **a
  renombrar** en tasks a `test_require_with_collection_id_none_raises_forbidden_unconditionally`

---

### Requirement: post-documents-generate

`POST /documents/generate` MUST validar el payload, autorizar exigiendo el **sujeto Admin** sobre
la colección del `collection_id` (`require_admin_subject()`), encolar el job de generación, y
retornar HTTP 202 con `{"job_id": "...", "status_url": "/jobs/{job_id}"}`.
(Previously: el campo del wire era `GenerateDocumentRequest.project_id`; pasa a `collection_id`
— campo nombrado explícitamente en el brief del cambio, NO el `project_ids` de la cola ARQ, que
queda intacto por decisión.)

#### Scenario: POST /documents/generate con el sujeto Admin retorna 202 con job_id

- **GIVEN** un JWT cuyo sujeto resuelto es **Admin**
- **AND** la colección `col-1` está en su conjunto resuelto
- **AND** body `{"collection_id": "col-1", "template": "report", "parameters": {}}`
- **WHEN** se hace `POST /documents/generate`
- **THEN** la response es HTTP 202 con `job_id` y `status_url`
- _Verificación pytest:_ `test_post_documents_generate_admin_subject_returns_202`

#### Scenario: POST /documents/generate con un Miembro con capacidad de escritura retorna 403

- **GIVEN** un JWT cuyo sujeto resuelto es un Miembro (no Admin) con los 5 permisos de plataforma
- **AND** la colección `col-1` está en su conjunto resuelto
- **WHEN** se hace `POST /documents/generate`
- **THEN** HTTP 403 problem+json, sin nombrar sujeto/rol/permiso
- _Verificación pytest:_ `test_post_documents_generate_member_with_write_capability_returns_403`

---

### Requirement: post-validate-test-case

`POST /validate/test-case` MUST validar el payload, autorizar exigiendo el **sujeto Admin** sobre
la colección del `collection_id` (`require_admin_subject()`), y retornar HTTP 200 con
`{"is_valid": bool, "issues": [...], "status": "ok"}`.
(Previously: `ValidateTestCaseRequest.project_id` — pasa a `collection_id`, campo nombrado
explícitamente en el brief.)

#### Scenario: POST /validate/test-case con el sujeto Admin retorna 200 con contrato

- **GIVEN** un JWT cuyo sujeto resuelto es Admin, colección `col-1` en su conjunto resuelto
- **AND** body `{"collection_id": "col-1", "test_case": {"steps": []}}`
- **WHEN** se hace `POST /validate/test-case`
- **THEN** HTTP 200 con `is_valid`, `issues` lista, `status: "ok"`
- _Verificación pytest:_ `test_post_validate_test_case_admin_subject_returns_200_contract`

#### Scenario: POST /validate/test-case con un Miembro con capacidad de escritura retorna 403

- **GIVEN** Miembro (no Admin) con los 5 permisos de plataforma, colección en su conjunto
- **WHEN** `POST /validate/test-case`
- **THEN** HTTP 403 problem+json
- _Verificación pytest:_ `test_validate_endpoint_returns_403_for_member_with_write_capability`

---

### Requirement: multipart-upload-manual-source

`POST /collections/{collection_id}/sources/upload` MUST accept a `multipart/form-data` body para
el tipo `manual`, autorizando con `require("gestionar_fuentes_propias")`. Resto del contrato sin
cambio (cap de tamaño por lectura acotada, `content_type` contra el registry, 201/413/415/401/403,
detección de duplicados 409, confirmación de overwrite/suffix).
(Previously: ruta `POST /projects/{project_id}/sources/upload`.)

| Scenario (sin cambio de comportamiento) | Sustitución aplicada |
|---|---|
| supported file type uploads and enqueues successfully | ruta → `/collections/{collection_id}/sources/upload` |
| oversize body is rejected without buffering it whole | ídem |
| unsupported content_type is rejected against the registry | ídem |
| no auth returns 401, WRITE-insufficient role returns 403 | ídem |
| storage failure leaves no partial source | ídem |
| enqueue failure after commit marks the source failed | ídem |
| the 4 JSON source types and JSON manual remain unaffected | GIVEN pasa a `POST /collections/{collection_id}/sources` |
| a name conflict is detected before any file byte is read | sin cambio de ruta relativa, prefijo actualizado |
| confirming overwrite uploads the new bytes reusing the existing source_id | ídem |
| confirming suffix uploads the file under the transformed name | ídem |

Verificadores citados (`test_upload_source_duplicate_conflict_detected_before_reading_bytes`,
`test_upload_source_overwrite_confirmation_reuses_existing_source_id`,
`test_upload_source_suffix_confirmation_creates_with_transformed_name`) sin cambio de nombre.

---

### Requirement: delete-source-action-delete-tier

`DELETE /collections/{collection_id}/sources/{source_id}` MUST exigir el sujeto Admin
(`require_admin_subject()`); resto del contrato (soft-delete, purga OpenSearch+S3, 204 idempotente,
404 por id no visible, error no-2xx si la purga posterior al commit falla) sin cambio.
(Previously: ruta `DELETE /projects/{project_id}/sources/{source_id}`.)

---

### Requirement: markdown-uploads-accepted

`POST /collections/{collection_id}/sources/upload` MUST aceptar `text/markdown` como cualquier otro
content-type registrado, y `GET /collections/{collection_id}/sources/formats` MUST listarlo — cero
cambio de código en ninguno de los dos endpoints.
(Previously: rutas bajo `/projects/{project_id}/...`.)

---

### Requirement: supported-formats-endpoint

`GET /collections/{collection_id}/sources/formats` MUST autorizar con `require()` plano (membresía
de la colección, sin permiso nombrado) y devolver `200 {formats: [...], max_bytes}` derivado del
parser registry.
(Previously: `GET /projects/{project_id}/sources/formats`.)

---

### Requirement: list-sources-response-exposes-id

Los items de `GET /collections/{collection_id}/sources` MUST incluir el identificador único de la
fuente.
(Previously: `GET /projects/{project_id}/sources`.)

---

### Requirement: list-sources-response-exposes-failure-code

Los items de `GET /collections/{collection_id}/sources` MUST incluir una clasificación de falla de
un conjunto cerrado de códigos para fuentes en `status: "failed"`; el diagnóstico crudo y cualquier
credencial NUNCA aparecen en la respuesta.
(Previously: `GET /projects/{project_id}/sources`.)

## ADDED Requirements

### Requirement: las-rutas-de-proyecto-personal-no-viven-bajo-el-namespace-de-coleccion

Ninguna ruta de `api/routers/personal_projects.py` (prefijo `/personal-projects/`) MUST coincidir
con, ni quedar anidada bajo, el prefijo `/collections/` que este cambio introduce para el recurso de
colección. Es la propiedad que un rename ingenuo pondría en riesgo de volverse trivial: antes del
rename, "proyecto personal" y "colección" ya usaban palabras distintas en el path
(`/personal-projects/` vs `/projects/`) por construcción; ESTE requirement existe para que, tras
mover la colección a `/collections/`, alguien no reintroduzca sin querer un alias o una ruta de
colección bajo `/projects/` que vuelva a coincidir con el prefijo de proyecto personal.

#### Scenario: ninguna ruta de colección usa el prefijo de proyecto personal

- **GIVEN** la app FastAPI después de este cambio
- **WHEN** se enumeran las rutas cuyo path empieza con `/personal-projects/`
- **THEN** las 7 rutas son exactamente las de `personal_projects.py`, ninguna es de `sources` ni de
  ningún otro recurso de colección
- _Verificación pytest:_ `test_personal_projects_do_not_live_under_the_collection_namespace` — test
  a escribir en este cambio (no existía antes: el brief que originó este cambio ya lo señalaba como
  guard a crear, y el grep de este spec confirma que no hay ningún `def` con ese nombre hoy)

#### Scenario: el path-param de proyecto personal no resuelve como collection_id

Control cruzado con `rbac-authorization
§el-resolver-de-collection-id-no-comparte-clave-de-path-con-otra-ruta` (este mismo cambio): la
propiedad de namespace de arriba no alcanza sola si el resolver de autorización lee por nombre de
parámetro en vez de por prefijo de ruta.

- **GIVEN** una request a `/personal-projects/{project_id}`
- **WHEN** se resuelve qué valor extraería el resolver de `collection_id`
- **THEN** ningún valor se extrae — el path-param se llama `project_id`, no `collection_id`
- _Verificación pytest:_ ver `rbac-authorization §el-resolver-de-collection-id-no-comparte-clave-de-path-con-otra-ruta`, mismo verificador, no se duplica

## Notas para tasks

- `require-org-para-endpoints-de-alcance-organizacion` NO se modifica: su verificador
  (`test_require_org_authorizes_without_project_id`) prueba una propiedad de `require_org()` que no
  depende de ningún path-param de colección — queda como está, con una nota en tasks para decidir si
  vale la pena renombrar el nombre del test.
- El "HUECO DE CONTRATO" ya documentado en `api-endpoints:1820` (`GET /projects/{project_id}/sources`
  sin spec propio) sobrevive el rename como `GET /collections/{collection_id}/sources` sin spec
  propio — no es un defecto nuevo de este cambio, se deja igual de huérfano y anotado para tasks.
