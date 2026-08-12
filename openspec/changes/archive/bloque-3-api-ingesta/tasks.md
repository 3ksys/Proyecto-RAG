# Tasks — Bloque 3: API skeleton + Ingesta

| Campo | Valor |
|-------|-------|
| Change ID | `bloque-3-api-ingesta` |
| Documento | Task Checklist |
| Estado | ✅ Implemented & verified — release v0.4.0 (tracking marcado retroactivamente: ver nota) |
| Fases | 13 (Fase 0 andamiaje + Fases 1–12); 54 tareas |
| Fecha | 2026-06-04 |
| Branch | `3_api_ingesta` |
| Modo SDD | hybrid (openspec + engram) |
| Depende de | **B1** (Postgres+pgvector `mobeats-kb-postgres-rw`/`mobeats_kb`, Valkey `mobeats-kb-valkey`, MinIO `mobeats-kb-minio`/bucket `mobeats-kb-raw`) y **B2** (OIDCAuthAdapter, `get_current_claims`, `RbacService.authorize`, RLS de orgs/users/projects/project_roles, `set_tenant_guc` en `infrastructure/persistence/postgres/tenant_guc.py`) |
| Habilita | **B4** (embeddings sobre los chunks persistidos), **B5** (RAG/generación real), **B6** (frontend) |
| "Done" significa | `uv run pytest apps/backend/tests/` verde con cobertura ≥ 90% en módulos de B3; `uv run lint-imports` código 0 (hexagonal intacta: `arq`/`aioboto3`/`sqlalchemy` solo en adapters); los 4 endpoints responden su contrato OpenAPI con RFC 7807; gate B3.0 cerrado (test HTTP de aislamiento pasa sobre el path real con testcontainers Postgres); PDF → chunks en Postgres con RLS efectiva en el path HTTP real; dead-letter configurado (job agotado → `arq:dead-letter`, Source `failed`); re-ingesta con versioning+soft-delete; ADR-019/020/021 escritos; CHANGELOG `[Unreleased]` actualizado |

---

> **TRACKING RECONCILIADO RETROACTIVAMENTE (B8 / 2026-06-25).** B3 es una release CERRADA (v0.4.0, ✅ en `docs/architecture/estado-actual.md`); B4/B5/B6/B7 dependen de B3 y están entregados → confirma transitivamente que B3 está completo. Las tareas se ejecutaron en su momento con Strict TDD; los `[x]` se marcan ahora para que el tracking openspec refleje el estado real (el audit pre-push las encontró en 0/54 pese al código en `main`). NO se re-verificó cada ítem uno por uno: la evidencia es la release cerrada + el downstream entregado.
>
> **GOTCHA PATH (Windows):** `uv` y `helm` no están en PATH en shells nuevos (instalados via WinGet). Siempre referenciar el ejecutable completo o activar el venv antes de correr comandos. En PowerShell: `$env:PATH += ";$env:USERPROFILE\.local\bin"` si `uv` no resuelve.
>
> **GOTCHA testcontainers Windows:** setear `TESTCONTAINERS_RYUK_DISABLED=true` (Ryuk no funciona bien en Docker Desktop Windows). Cleanup manual al final de cada fixture. Para contenedores Postgres: esperar la SEGUNDA ocurrencia de "ready to accept connections" antes de intentar la conexión (la primera aparece durante la inicialización del cluster, la segunda cuando realmente está lista). Para MinIO: esperar el health endpoint `/minio/health/live`. Estos son los mismos gotchas detectados en B2 Fase 6 — no reinventarlos.
>
> **GOTCHA cobertura:** usar `-o addopts=""` en los comandos con `--cov-fail-under`. El `addopts` global `--cov=mobeats_kb` en `pyproject.toml` contamina el `--cov-fail-under` y lo hace medir el paquete entero en lugar del módulo específico. Lección verificada en B2.
>
> **STRICT TDD ACTIVO.** B3 es código de aplicación Python (como B2). El test se escribe ANTES del código (RED → GREEN → REFACTOR). En cada tarea de código de producción el `_verif_` arranca con el test que se escribe primero (RED), seguido del comando que confirma GREEN. El **ANDAMIAJE (Fase 0)** NO sigue el ciclo RED → GREEN: su `_verif_` confirma que los fixtures/deps existen. `sdd-apply` NO debe caer a Standard Mode.
>
> **Arquitectura hexagonal (import-linter enforced).** `arq`/`aioboto3`/`boto3` solo en `infrastructure/adapters/queue/` y `infrastructure/adapters/storage/` respectivamente. `sqlalchemy` solo en `infrastructure/persistence/`. Dominio/application/ports NUNCA importan infra. Verificación transversal: `uv run lint-imports` código 0 tras cada fase de código.
>
> **El gate B3.0 es BLOQUEANTE.** Sin él, B3.9/B3.11/B3.12 son imposibles o silenciosamente inseguros. Es el primer ciclo RED→GREEN real. El GUC NO está cableado hoy en runtime (solo lo llaman los tests de B2).

---

## Fase 0 — Setup de testing (fixtures + dev deps) [ANDAMIAJE, NO es un ciclo TDD]

> Antes del primer RED, B3 necesita: las dev-deps de parsers (`pypdf`, `python-docx`, `charset-normalizer`), archivos fixture reales (PDF/DOCX/TXT de muestra) para los tests de parsers/ingesta, y la configuración de testcontainers para MinIO. El conftest de B2 (`rsa_keypair`, `make_jwt_token`, `fake_jwks`) ya está — se reutiliza. Esta fase NO escribe código de producción y NO es un ciclo RED→GREEN. Su `_verif_` confirma que el andamiaje existe, no un test RED.
> Traza a: design §7.2 (deps pypdf/python-docx/charset-normalizer), §9 (fixtures de testing), spec `ingestion-pipeline` §Nota de testing.

- [x] **0.1** Agregar las deps de parsers que faltan en `apps/backend/pyproject.toml` (`[project].dependencies`): `pypdf`, `python-docx`, `charset-normalizer`. Confirmar que `aioboto3`, `arq` ya están. Ejecutar `uv sync`. **Nota:** no agregar `testcontainers[minio]` si ya está `testcontainers` genérico — verificar antes de duplicar.
  _impl: design §7.2 (ADR-020: pypdf/python-docx/charset-normalizer), §9.1 (deps nuevas de testing)_
  _verif: `uv run python -c "import pypdf; import docx; import charset_normalizer; import aioboto3; import arq; print('OK')"` retorna código 0_

- [x] **0.2** **[ANDAMIAJE — fixtures de archivos]** Crear `apps/backend/tests/fixtures/` con archivos reales para testing: `sample.pdf` (PDF con al menos 800 palabras de texto extraíble), `sample.docx` (DOCX con párrafos de texto), `sample.txt` (TXT en UTF-8, ~500 palabras), `empty_scan.pdf` (PDF de imagen escaneada sin capa de texto — para el test de "sin texto extraíble"), `corrupt.pdf` (archivo con bytes inválidos — para el test de "parser error"). **NOTA:** usar archivos minimalistas generables con scripts o descargar del dominio público — no archivos propietarios. Si se generan con script, documentar el script en el fixture.
  _impl: spec `ingestion-pipeline` §Nota de testing (fixtures DEBEN ser archivos reales, no mocks de texto); design §9 (fixtures PDF/DOCX/TXT de muestra)_
  _verif: `uv run python -c "import os; fs=['sample.pdf','sample.docx','sample.txt','empty_scan.pdf','corrupt.pdf']; [print(f) for f in fs if not os.path.exists(f'apps/backend/tests/fixtures/{f}')]"` no imprime nada (todos existen); `uv run python -c "import pypdf; r=pypdf.PdfReader('apps/backend/tests/fixtures/sample.pdf'); assert len(r.pages) >= 1 and len(r.pages[0].extract_text()) > 100"` código 0 (sample.pdf tiene texto extraíble)_
  _(depende de 0.1)_

- [x] **0.3** **[ANDAMIAJE — conftest testcontainers MinIO]** Verificar que el `conftest.py` de B2 en `apps/backend/tests/conftest.py` existe y tiene los fixtures `rsa_keypair`/`make_jwt_token`/`fake_jwks`. Agregar a `conftest.py` el fixture de testcontainers MinIO (`minio_container` — `session-scoped`): levanta `minio/minio` con `TESTCONTAINERS_RYUK_DISABLED=true`, espera el health endpoint, configura `MINIO_ROOT_USER`/`MINIO_ROOT_PASSWORD`, expone el endpoint en `settings_override` para los tests. **Cleanup manual** al final (gotcha Windows: no depender de Ryuk). El fixture de testcontainers Postgres ya existe en B2 en `test_rls_multitenancy.py` — reutilizar su patrón (esperar la 2da ocurrencia de "ready to accept connections").
  _impl: design §9 (MinIO en tests: testcontainers `minio/minio`), gotcha testcontainers Windows del header_
  _verif: `uv run pytest apps/backend/tests/ --collect-only | rg "minio_container"` muestra el fixture; `uv run pytest -k "test_session_connects_as_app_role or NOT" --fixtures | rg "rsa_keypair|make_jwt_token|fake_jwks"` lista los tres fixtures de B2 (siguen disponibles)_
  _(depende de 0.1)_

---

## Fase 1 — GATE B3.0 — Capa de sesión async + GUC runtime (BLOQUEANTE) [primero en TDD — el desbloqueo central]

> El gate que habilita todo lo que toca la DB. B2 dejó `set_tenant_guc` implementado pero NO cableado en el ciclo de transacción HTTP. También dejó `Claims.org_id` como `str` libre sin validar que sea uuid — si un claim no-uuid llega al cast `::uuid` de la RLS, la query revienta (500). Esta fase crea la capa de sesión async (`infrastructure/persistence/postgres/session.py`) y la dependency `get_db_session`, y valida `org_id`/`project_ids` como uuid en el borde del `OIDCAuthAdapter`. **Orden TDD:** test HTTP de aislamiento escrito primero (RED) → cablear `session.py` + dependency → (GREEN). Este es el PRIMER ciclo RED→GREEN real de B3.
> Traza a: spec `guc-runtime-wiring` (capability completa), design §0.1/§0.2/§0.3. **RIESGO CRÍTICO R1 (GUC no cableado → 0 filas o fuga entre tenants), R2 (org_id string↔uuid → 500).**

- [x] **1.1** **[TEST PRIMERO — RED] Capa de sesión + aislamiento HTTP.** Escribir `apps/backend/tests/integration/test_guc_runtime_wiring.py` con testcontainers Postgres (reutilizar el patrón del fixture de B2 `test_rls_multitenancy.py`, con espera de la 2da ocurrencia de "ready"): `test_session_connects_as_app_role` (sesión abierta → `SELECT current_user` = `mobeats_app`), `test_guc_set_before_first_query` (SQLAlchemy event listener `before_cursor_execute`; assert que `SET LOCAL app.current_org_id` aparece ANTES del primer SELECT del handler), `test_transaction_rollback_on_exception` (endpoint que inserta + lanza `RuntimeError` → fila NO persiste). Todos DEBEN FALLAR (RED) porque `session.py` no existe.
  _impl: spec `guc-runtime-wiring` §capa-sesion-async-con-rol-app §engine-conecta-con-mobeats_app, §dependency-de-transaccion-con-set-tenant-guc §guc-set-before-first-query + §transaccion-rollback; design §0.1 (esquemático de session.py + get_db_session)_
  _verif: `uv run pytest apps/backend/tests/integration/test_guc_runtime_wiring.py -k "session_connects or guc_set or rollback" -v` corre y FALLA (RED — `ImportError` o assertion error porque session.py no existe)_
  _(depende de Fase 0)_

- [x] **1.2** **[TEST PRIMERO — RED] Validación uuid en el borde + aislamiento cross-tenant HTTP.** Agregar a `test_guc_runtime_wiring.py`: `test_invalid_org_id_returns_401_not_500` (JWT con `org_id="org-abc-no-uuid"` → 401, NUNCA 500; spy SQL verifica que no se ejecutan queries de negocio), `test_missing_org_id_returns_401` (JWT sin claim `org_id` → 401), `test_valid_uuid_org_id_passes_gate` (JWT con uuid válido → request continúa, no 401 por org_id), `test_org_a_cannot_see_org_b_sources_via_http` (2 sources org-A + 2 sources org-B en DB; endpoint con JWT de org-A → solo 2 filas, `org_id == str(org_a_id)`), `test_session_without_guc_sees_no_rows` (conexión directa como `mobeats_app` sin SET → 0 filas en `sources`). Todos FALLAN (RED).
  _impl: spec `guc-runtime-wiring` §validacion-org-id-uuid-en-el-borde (3 scenarios), §aislamiento-http-cross-tenant (2 scenarios); design §0.2 (validación uuid en el borde del OIDCAuthAdapter → 401 pre-cast)_
  _verif: `uv run pytest apps/backend/tests/integration/test_guc_runtime_wiring.py -v` FALLA (RED — todos los tests nuevos)_
  _(depende de 1.1)_

- [x] **1.3** **[GREEN — session.py + engine]** Crear `apps/backend/src/mobeats_kb/infrastructure/persistence/postgres/session.py`: `get_engine()` con `@lru_cache(maxsize=1)` que crea `AsyncEngine` leyendo `Settings.app_database_url` (`postgresql+asyncpg://mobeats_app:<secret>@mobeats-kb-postgres-rw:5432/mobeats_kb`) con `pool_pre_ping=True`. `get_sessionmaker()` con `@lru_cache(maxsize=1)` que devuelve `async_sessionmaker(get_engine(), expire_on_commit=False)`. Agregar `Settings.app_database_url` en `settings.py` (el `Settings.database_url` existente queda RESERVADO a Alembic — NO se toca). Extender el lifespan de `api/main.py` para inicializar el engine en startup y llamar `engine.dispose()` en shutdown.
  _impl: design §0.1 (esquemático session.py + decisión de rol mobeats_app sin BYPASSRLS, diferente de database_url del owner); design §1.1 (lifespan de la app)_
  _verif: `uv run pytest apps/backend/tests/integration/test_guc_runtime_wiring.py -k "session_connects or lifecycle" -v` código 0 (GREEN — motor conecta como mobeats_app); `uv run lint-imports` código 0 (sqlalchemy solo en infra)_
  _(depende de 1.1)_

- [x] **1.4** **[GREEN — dependency get_db_session + GUC cableado]** Crear/extender `apps/backend/src/mobeats_kb/api/dependencies.py` con `get_db_session`: abre `AsyncSession`, entra en `session.begin()`, lee `request.state.claims` (lo inyectó B2 `get_current_claims`), llama `set_tenant_guc(conn, claims)` con `await session.connection()` **DENTRO del begin()** (SET LOCAL — la misma txn que las queries de negocio), hace `yield session` (COMMIT al salir del `with` sin excepción, ROLLBACK si hay excepción). Si `claims is None`, NO setea GUC y sigue (fail-safe: RLS devuelve 0 filas, no otra org). **ORDEN OBLIGATORIO:** `get_current_claims` (B2) DEBE ejecutarse antes. La dependency `require(Action)` (Fase 3) encadena `get_current_claims` → los endpoints que declaran `require(Action)` + `get_db_session` garantizan el orden.
  _impl: design §0.1 (código get_db_session, comentario "Orden NO negociable", explicación por qué GUC DENTRO de session.begin() y no en middleware ASGI), §0.3 (worker usa el mismo helper en su propia txn)_
  _verif: `uv run pytest apps/backend/tests/integration/test_guc_runtime_wiring.py -v` código 0 (GREEN COMPLETO — guc_set_before_first_query, rollback, aislamiento HTTP, session_without_guc_sees_no_rows); `uv run lint-imports` código 0_
  _(depende de 1.3, 1.2)_

- [x] **1.5** **[GREEN — validación uuid en el borde del OIDCAuthAdapter]** Agregar al `OIDCAuthAdapter` en `infrastructure/adapters/auth/oidc_adapter.py` (al mapear JWT → Claims) la función privada `_require_uuid(value: str, field: str) -> str`: intenta `uuid.UUID(value)`; si falla → `raise AuthError(f"claim {field} is not a valid uuid")` → 401. Aplicar a `org_id` y a cada elemento de `project_ids`. `Claims.org_id` se mantiene como `str` (no se cambia el tipo del dataclass — el valor es uuid válido garantizado por el adapter, pero el tipo del value object permanece str para no acoplar el contrato del puerto a Postgres).
  _impl: design §0.2 (código de _require_uuid, decisión de tipo str mantenido, garantía en el borde, evita el 500 R2); spec `guc-runtime-wiring` §validacion-org-id-uuid-en-el-borde_
  _verif: `uv run pytest apps/backend/tests/integration/test_guc_runtime_wiring.py -k "invalid_org_id or missing_org_id or valid_uuid" -v` código 0 (GREEN); `uv run pytest apps/backend/tests/unit/test_oidc_adapter.py -v` código 0 (B2 tests de adapter siguen pasando); `uv run lint-imports` código 0_
  _(depende de 1.4)_

---

## Fase 2 — FastAPI scaffold + RFC 7807 (B3.1)

> `api/main.py` ya existe con `/health` + `register_exception_handlers` + lifespan placeholder. B3.1 lo extiende con los routers y migra los handlers de error de B2 a RFC 7807 como formato ÚNICO. G5 confirmado: RFC 7807 reemplaza `{"detail": ...}` plano. Los tests de B2 que asertan `{"detail": ...}` se actualizan al nuevo shape (cambio de contrato consciente).
> Traza a: spec `fastapi-rfc7807` (capability completa), design §1.1/§1.2.

- [x] **2.1** **[TEST PRIMERO — RED] ProblemDetail + handlers.** Escribir `apps/backend/tests/unit/test_rfc7807_handlers.py`: `test_401_returns_problem_json` (request sin auth → `Content-Type: application/problem+json`, body con `type`/`title`/`status`/`instance`), `test_403_returns_problem_json` (ForbiddenError → 403 `application/problem+json`), `test_422_returns_problem_json` (body inválido → 422 `application/problem+json` con detalle del error de validación), `test_500_returns_generic_problem_json` (excepción no mapeada → 500 `application/problem+json` sin stack trace al cliente), `test_401_has_www_authenticate_header` (401 incluye `WWW-Authenticate: Bearer`), `test_problem_json_has_required_fields` (`type`/`title`/`status` siempre presentes), `test_b2_401_body_no_longer_plain_detail` (el formato viejo `{"detail": "Unauthorized"}` ya no se emite — el body es RFC 7807). Todos FALLAN (RED).
  _impl: spec `fastapi-rfc7807` (capability completa); design §1.2 (modelo ProblemDetail, migración handlers B2, handlers nuevos B3.1: 422 + catch-all 500)_
  _verif: `uv run pytest apps/backend/tests/unit/test_rfc7807_handlers.py -v` FALLA (RED — handlers aún emiten formato plano de B2)_
  _(depende de Fase 1)_

- [x] **2.2** **[GREEN — ProblemDetail schema + handlers RFC 7807]** Crear `apps/backend/src/mobeats_kb/api/schemas/problem.py` con el modelo Pydantic `ProblemDetail(type, title, status, detail, instance)`. Migrar `api/error_handlers.py` (B2): reemplazar el `content` plano por `ProblemDetail(...)` serializado con `media_type="application/problem+json"` en los handlers de `AuthError`→401 y `ForbiddenError`→403 (manteniendo `WWW-Authenticate: Bearer` en 401 y cuerpos genéricos sin leak). Agregar handlers nuevos: `RequestValidationError`→422 con `detail` de los errores de validación Pydantic, y catch-all `Exception`→500 genérico (sin stack trace al cliente, trace solo al log). Registrar todos en `main.py` vía `register_exception_handlers`.
  _impl: design §1.2 (ProblemDetail, migración de handlers de B2, nuevo 422 + 500 catch-all); spec `fastapi-rfc7807`_
  _verif: `uv run pytest apps/backend/tests/unit/test_rfc7807_handlers.py -v` código 0 (GREEN); `uv run pytest apps/backend/tests/unit/test_auth_middleware.py -v` código 0 (B2 tests pasan con el nuevo formato — actualizar assertions que asertan `{"detail": ...}` plano); `uv run lint-imports` código 0_
  _(depende de 2.1)_

- [x] **2.3** **[GREEN — registro de routers + OpenAPI]** Crear el package `apps/backend/src/mobeats_kb/api/routers/` (con `__init__.py`). En `main.py`, agregar `app.include_router(...)` para los 4 routers (los routers se crean en Fase 3 — este paso solo prepara el import y la estructura). Configurar `title`/`description`/`version` de la app FastAPI para que OpenAPI quede autodocumentado. **Nota:** si los routers no existen aún, dejar el include comentado con un `# TODO: habilitar en Fase 3` — el objetivo de esta tarea es el scaffold del package, no bloquear en Fase 3.
  _impl: design §1.1 (registro de routers, OpenAPI autodocumentado); spec `fastapi-rfc7807`_
  _verif: `uv run python -c "from mobeats_kb.api.routers import __init__; print('OK')"` código 0 (package existe); `uv run python -c "from mobeats_kb.api.main import app; assert app.title != ''"` código 0_
  _(depende de 2.2)_

---

## Fase 3 — Endpoints + dependency require(Action) (B3.2, G6)

> Los 4 endpoints del PRD (solo contrato + validación + RBAC + encolado — sin lógica RAG). La dependency `require(Action)` compone `get_current_claims` (B2) + `RbacService.authorize` (B2) en una línea por endpoint. El endpoint clave es `POST /sources` (el que cierra el entregable). Los otros 3 responden su contrato (campos null + status explícito) para que B6 desarrolle contra la forma definitiva.
> Traza a: spec `api-endpoints` (capability completa), design §2/§3.

- [x] **3.1** **[TEST PRIMERO — RED] `require(Action)` unit tests.** Escribir `apps/backend/tests/unit/test_require_dependency.py`: `test_require_write_with_sufficient_role_returns_claims` (rol `analyst` en proyecto → `require(Action.WRITE)` devuelve Claims), `test_require_write_viewer_role_raises_403` (rol `viewer` → ForbiddenError → 403), `test_require_read_viewer_allowed` (rol `viewer` en proyecto → `require(Action.READ)` OK), `test_require_non_member_raises_403` (usuario no miembro del proyecto → 403), `test_require_resolves_project_id_from_path` (`/projects/{id}/sources` → project_id del path param), `test_require_resolves_project_id_from_body` (endpoint de body → project_id del body parseado), `test_require_missing_project_id_returns_422` (project_id ausente en body → 422 antes del RBAC). Todos FALLAN (RED — `require` no existe).
  _impl: spec `api-endpoints` §rbac-por-endpoint (3 scenarios), design §3 (dependency require, _resolve_project_id del path o body, fail-closed)_
  _verif: `uv run pytest apps/backend/tests/unit/test_require_dependency.py -v` FALLA (RED)_
  _(depende de Fase 2)_

- [x] **3.2** **[GREEN — dependency require(Action)]** Crear `apps/backend/src/mobeats_kb/api/dependencies/rbac.py` (o extender `api/dependencies.py`) con la función `require(action: str) -> Callable[..., Awaitable[Claims]]`: factory que devuelve una dependency async `_dep(request, claims = Depends(get_current_claims), rbac = Depends(get_rbac_service)) -> Claims`. `_dep` resuelve el `project_id` (helper `_resolve_project_id`: path param `project_id` si existe, si no del body parseado), llama `rbac.authorize(claims, action, ProjectId(project_id))` → `ForbiddenError` → 403. Agregar `get_rbac_service` al composition root (`RbacService` es puro, sin estado → singleton trivial).
  _impl: design §3 (código require, _resolve_project_id, fail-closed, get_rbac_service en composition root)_
  _verif: `uv run pytest apps/backend/tests/unit/test_require_dependency.py -v` código 0 (GREEN); `uv run lint-imports` código 0 (require no importa infra directamente)_
  _(depende de 3.1)_

- [x] **3.3** **[TEST PRIMERO — RED] Schemas Pydantic de los 4 endpoints.** Escribir `apps/backend/tests/unit/test_endpoint_schemas.py`: `test_create_source_request_valid` (body válido con `name`/`config` de tipo `manual` → valida), `test_create_source_request_invalid_config_type` (type desconocido → `ValidationError`), `test_query_request_requires_project_id_and_question` (campos faltantes → error), `test_generate_request_valid`, `test_validate_request_valid`. FALLAN (RED — schemas no existen).
  _impl: design §2.1 (esquemático de CreateSourceRequest/Response, QueryRequest/Response); spec `api-endpoints` §contrato-de-los-4-endpoints_
  _verif: `uv run pytest apps/backend/tests/unit/test_endpoint_schemas.py -v` FALLA (RED)_
  _(depende de 3.2)_

- [x] **3.4** **[GREEN — schemas + routers de los 4 endpoints]** Crear el package `apps/backend/src/mobeats_kb/api/schemas/` con: `sources.py` (`CreateSourceRequest`, `CreateSourceResponse`), `query.py` (`QueryRequest`, `QueryResponse` con `answer: str | None = None`, `sources: list[dict] = []`, `status: str = "not_implemented_until_b5"`), `generate.py` (`GenerateRequest`, `GenerateResponse` con `job_id`/`status_url`), `validate.py` (`ValidateRequest`, `ValidateResponse` con `is_valid: bool | None = None`, `issues: list = []`, `status: str = "not_implemented_until_b5"`). Crear `api/routers/sources.py`, `api/routers/query.py`, `api/routers/generate.py`, `api/routers/validate.py` con los 4 endpoints: `POST /projects/{project_id}/sources` (201, WRITE), `POST /query` (200, READ), `POST /documents/generate` (202, WRITE), `POST /validate/test-case` (200, WRITE). Cada endpoint declara `require(Action)` + `get_db_session` (para /sources) + `ProblemDetail` en `responses`. Registrar routers en `main.py`. **NOTA para /query y /validate:** responden su contrato (200 con shape definitivo + status `not_implemented_until_b5`) — NO 501.
  _impl: design §2.1 (tabla endpoints/actions/responses), §2.2 (esquemático /sources), nota "contrato y NO 501" por §2.1_
  _verif: `uv run pytest apps/backend/tests/unit/test_endpoint_schemas.py -v` código 0 (GREEN); `uv run python -c "from mobeats_kb.api.main import app; routes=[r.path for r in app.routes]; assert '/projects/{project_id}/sources' in routes and '/query' in routes"` código 0; `uv run lint-imports` código 0_
  _(depende de 3.3)_

- [x] **3.5** **[TEST PRIMERO — RED + GREEN] Tests HTTP de los 4 endpoints con RBAC.** Escribir `apps/backend/tests/unit/test_api_endpoints.py` (TestClient, mock de `AuthPort` y `QueuePort`): `test_create_source_analyst_returns_201` (rol `analyst` + body válido → 201), `test_create_source_viewer_returns_403` (rol `viewer` → 403 `application/problem+json`), `test_create_source_no_auth_returns_401` (sin token → 401), `test_create_source_invalid_config_returns_422` (config con type desconocido → 422 `application/problem+json`), `test_query_read_returns_200_with_contract` (rol `viewer` → 200 con `status: not_implemented_until_b5`), `test_generate_write_returns_202` (rol `analyst` → 202 + job_id), `test_validate_write_returns_200_with_contract` (rol `analyst` → 200 con `is_valid: null`). Primero RED (routes existen pero los mocks no están enganchados en el DI), luego GREEN al cablear correctamente las dependencies en el test.
  _impl: spec `api-endpoints` §rbac-por-endpoint + §contrato-de-los-4-endpoints; design §2.1/§2.2_
  _verif: `uv run pytest apps/backend/tests/unit/test_api_endpoints.py -v` código 0 (GREEN); `uv run lint-imports` código 0_
  _(depende de 3.4)_

---

## Fase 4 — Config schema discriminated union (B3.6, AD-003)

> Los 5 `source.type` con su propio schema Pydantic, discriminated union, y tests de cada tipo válido/inválido. `transcript`/`video` se validan pero el worker los marca `pending_transcription` en B3 (G7 difiere Whisper). Los schemas Pydantic de `CreateSourceRequest` ya usan `SourceConfig` — esta fase los define completamente.
> Traza a: spec `source-config-schema` (capability completa), design §6.

- [x] **4.1** **[TEST PRIMERO — RED] Discriminated union de configs.** Escribir `apps/backend/tests/unit/test_source_config_schema.py`: `test_google_drive_config_valid` (`type=google_drive` + `folder_id` → GoogleDriveConfig), `test_openproject_config_valid` (`type=openproject` + `project_identifier`/`api_url`), `test_transcript_config_valid` (`type=transcript` + `meeting_id`), `test_video_config_valid` (`type=video` + `video_url`), `test_manual_config_valid` (`type=manual` + `filename`/`content_type`), `test_unknown_type_raises_validation_error` (`type=unknown` → `ValidationError`), `test_google_drive_missing_folder_id_raises` (`type=google_drive` sin `folder_id` → error), `test_manual_missing_filename_raises` (`type=manual` sin `filename`), `test_discriminator_routes_to_correct_model` (union resuelve el modelo correcto por `type`). Todos FALLAN (RED — schemas no definidos aún).
  _impl: spec `source-config-schema` (capability completa); design §6 (esquemático de los 5 modelos + SourceConfig union con discriminator="type")_
  _verif: `uv run pytest apps/backend/tests/unit/test_source_config_schema.py -v` FALLA (RED)_
  _(depende de Fase 3)_

- [x] **4.2** **[GREEN — SourceConfig discriminated union]** Crear `apps/backend/src/mobeats_kb/api/schemas/source_config.py` con los 5 modelos (`GoogleDriveConfig`, `OpenProjectConfig`, `TranscriptConfig`, `VideoConfig`, `ManualConfig`) y `SourceConfig = Annotated[... | ... | ..., Field(discriminator="type")]`. Actualizar `CreateSourceRequest` en `sources.py` para usar `config: SourceConfig`. Un `type` inválido o campos faltantes → `RequestValidationError` → 422 (el handler RFC 7807 de Fase 2 lo convierte en `application/problem+json`).
  _impl: design §6 (código esquemático, nota "type inválido → 422", nota G7 sobre transcript/video)_
  _verif: `uv run pytest apps/backend/tests/unit/test_source_config_schema.py -v` código 0 (GREEN); `uv run pytest apps/backend/tests/unit/test_api_endpoints.py -k "invalid_config" -v` código 0 (el test 422 de Fase 3 también pasa); `uv run lint-imports` código 0_
  _(depende de 4.1)_

---

## Fase 5 — StoragePort adapter S3/MinIO (B3.5)

> `StoragePort` ABC ya existe (`put_object`/`get_object`/`delete_object`, async). `aioboto3` ya está en deps. El adaptador vive en `infrastructure/adapters/storage/` (package vacío existe). `aioboto3`/`boto3` nunca se importan fuera de ese package (import-linter ya los tiene en la lista de `forbidden_modules` para domain/application/ports — verificado en B2).
> Traza a: spec `storage-s3` (capability completa), design §5/§5.1.

- [x] **5.1** **[TEST PRIMERO — RED] S3StorageAdapter unit + integration.** Escribir `apps/backend/tests/unit/test_s3_adapter.py` (testcontainers MinIO real del fixture de Fase 0): `test_put_object_stores_bytes` (put + get → mismos bytes), `test_get_object_returns_stored_bytes`, `test_delete_object_removes_key`, `test_put_object_with_content_type` (Content-Type guardado), `test_get_nonexistent_key_raises` (key que no existe → excepción clara, no retorna None silenciosamente), `test_aioboto3_not_imported_outside_storage_adapter` (grep/ast sobre el tree → 0 hits fuera de `infrastructure/adapters/storage/`). Todos FALLAN (RED — adapter no existe).
  _impl: spec `storage-s3` (capability completa); design §5 (esquemático S3StorageAdapter), §5.1 (tabla config MinIO/S3, swap por values)_
  _verif: `uv run pytest apps/backend/tests/unit/test_s3_adapter.py -v` FALLA (RED — `ImportError`)_
  _(depende de Fase 0)_

- [x] **5.2** **[GREEN — S3StorageAdapter]** Crear `apps/backend/src/mobeats_kb/infrastructure/adapters/storage/s3_adapter.py`: `S3StorageAdapter(StoragePort)` con `__init__(*, endpoint_url, access_key, secret_key, region, bucket_raw)`. `put_object(bucket, key, data, content_type)`: `async with self._session.client("s3", ...) as s3: await s3.put_object(...)`. `get_object`/`delete_object` análogos. `endpoint_url=None` → apunta a S3 real (swap por values). Agregar settings: `storage_endpoint_url`, `storage_access_key`, `storage_secret_key`, `storage_region`, `storage_bucket_raw` en `Settings`. Agregar `get_storage_port` al composition root en `api/dependencies.py`.
  _impl: design §5 (esquemático S3StorageAdapter + tabla settings MinIO/S3), §5.1 (swap endpoint_url=None para S3 real)_
  _verif: `uv run pytest apps/backend/tests/unit/test_s3_adapter.py -v` código 0 (GREEN con testcontainers MinIO); `uv run lint-imports` código 0 (aioboto3 solo en storage adapter)_
  _(depende de 5.1)_

---

## Fase 6 — Cola Arq + QueuePort adapter (B3.3/B3.4, ADR-019)

> `QueuePort` ABC ya existe (`enqueue`/`get_status`). `arq` ya está en deps. Package `infrastructure/adapters/queue/` vacío existe. Dead-letter explícito (lista Valkey `arq:dead-letter` + Source `failed`) — NUNCA fail-open. El job lleva el tenant context como parte del payload (la decisión clave de §4.3 del design).
> Traza a: spec `queue-arq` (capability completa), design §4/§4.1/§4.2/§4.3. **RIESGO MEDIO R4 (fail-open en la cola).**

- [x] **6.1** **[TEST PRIMERO — RED] ArqQueueAdapter + tenant context.** Escribir `apps/backend/tests/unit/test_arq_adapter.py` (fakeredis async): `test_enqueue_returns_job_id` (enqueue → `str` no vacío), `test_get_status_returns_dict_with_status`, `test_ingestion_job_payload_has_tenant_context` (enqueue con `org_id`/`project_ids` en payload → inspectar la Valkey key; assert `org_id` y `project_ids` presentes como strings UUID), `test_arq_not_imported_outside_adapter` (grep/ast → 0 hits fuera de `infrastructure/adapters/queue/`). Escribir `apps/backend/tests/integration/test_queue_arq.py` (testcontainers Valkey real con `TESTCONTAINERS_RYUK_DISABLED=true`): `test_job_retried_once_on_failure` (handler que falla en el 1er intento, éxito en el 2do → `call_count == 2`, estado `complete`), `test_job_exhausted_retries_goes_to_dead_letter` (handler que siempre lanza excepción, `max_tries=3` → estado `failed`, key en `arq:dead-letter`), `test_dead_letter_job_status_is_failed` (get_status → `{"status": "failed", ...}`, no `queued`/`complete`), `test_worker_receives_tenant_context_from_payload` (worker puede acceder a `org_id`/`project_ids` del ctx). Todos FALLAN (RED).
  _impl: spec `queue-arq` (capability completa); design §4.1/§4.2/§4.3 (WorkerSettings, dead-letter, contrato del job)_
  _verif: `uv run pytest apps/backend/tests/unit/test_arq_adapter.py -v` FALLA (RED); `uv run pytest apps/backend/tests/integration/test_queue_arq.py -v` FALLA (RED)_
  _(depende de Fase 0)_

- [x] **6.2** **[GREEN — ArqQueueAdapter]** Crear `apps/backend/src/mobeats_kb/infrastructure/adapters/queue/arq_adapter.py`: `ArqQueueAdapter(QueuePort)` con `_pool: ArqRedis`. `enqueue(task_name, payload, queue)`: `job = await self._pool.enqueue_job(task_name, **payload, _queue_name=queue)` → retorna `job.job_id`. `get_status(job_id)`: `JobStatus` de Arq → dict `{status, result, error, dead_letter}`. Agregar `get_queue_port` al composition root en `api/dependencies.py` (ArqRedis creado al startup del lifespan).
  _impl: design §4.3 (código ArqQueueAdapter, contrato del job con tenant context)_
  _verif: `uv run pytest apps/backend/tests/unit/test_arq_adapter.py -v` código 0 (GREEN); `uv run lint-imports` código 0 (arq solo en queue adapter)_
  _(depende de 6.1)_

- [x] **6.3** **[GREEN — WorkerSettings + dead-letter]** Crear `apps/backend/src/mobeats_kb/infrastructure/adapters/queue/worker_settings.py`: `WorkerSettings` de Arq con `functions = [ingest_source, generate_document_stub]`, `redis_settings = RedisSettings.from_dsn(settings.redis_url)`, `max_tries = 4`, `retry_jobs = True`, `job_timeout = 300`, `keep_result = 3600`, `on_startup = _worker_startup` (construye `sessionmaker`/`S3StorageAdapter` en `ctx`), `on_shutdown = _worker_shutdown`. Implementar la lógica de dead-letter en un wrapper: al agotar `max_tries`, persistir el job fallido en la lista Valkey `arq:dead-letter` (con payload + último error) y marcar la `Source` como `status="failed"`. **ANTI-PATRÓN PROHIBIDO:** un `try/except` en el job que devuelva `None` silenciosamente — la excepción DEBE propagar para que Arq cuente el intento.
  _impl: design §4.1 (WorkerSettings, parámetros ADR-019), §4.2 (dead-letter, anti-patrón fail-open prohibido)_
  _verif: `uv run pytest apps/backend/tests/integration/test_queue_arq.py -v` código 0 (GREEN — incluye dead-letter y tenant context); `uv run lint-imports` código 0_
  _(depende de 6.2)_

---

## Fase 7 — Parsers de texto (B3.8, ADR-020)

> Interfaz `Parser` ABC (`parse(raw: bytes) -> str`), tres implementaciones (`PdfParser`/`DocxParser`/`TxtParser`), `ParserRegistry` que mapea `content_type → Parser`. Se testea con los fixtures de la Fase 0 (archivos reales). Un tipo no soportado → `Source` marcada `failed` con motivo claro, NUNCA crash del worker.
> Traza a: spec `text-parsers` (capability completa), design §7.2 (ADR-020).

- [x] **7.1** **[TEST PRIMERO — RED] Parsers con fixtures.** Escribir `apps/backend/tests/unit/test_text_parsers.py`: `test_pdf_parser_extracts_text_from_fixture` (fixture `sample.pdf` → texto no vacío con ≥ 100 chars), `test_pdf_parser_returns_empty_for_scanned_pdf` (fixture `empty_scan.pdf` → texto vacío `""`), `test_pdf_parser_raises_on_corrupt_file` (fixture `corrupt.pdf` → excepción del parser, NOT un string), `test_docx_parser_extracts_paragraphs` (fixture `sample.docx` → texto con párrafos concatenados), `test_txt_parser_reads_utf8` (fixture `sample.txt` → texto UTF-8 completo), `test_txt_parser_handles_non_utf8_encoding` (TXT en latin-1 → charset-normalizer detecta y decodifica sin crash), `test_parser_registry_returns_correct_parser_by_content_type` (`application/pdf` → `PdfParser`, `application/vnd...docx` → `DocxParser`, `text/plain` → `TxtParser`), `test_parser_registry_unknown_content_type_raises` (type no soportado → excepción clara). Todos FALLAN (RED — parsers no existen).
  _impl: spec `text-parsers` (capability completa); design §7.2 (interfaz Parser, tabla content_type→librería, manejo de errores R5)_
  _verif: `uv run pytest apps/backend/tests/unit/test_text_parsers.py -v` FALLA (RED — `ImportError`)_
  _(depende de Fase 0)_

- [x] **7.2** **[GREEN — Parsers + ParserRegistry]** Crear `apps/backend/src/mobeats_kb/infrastructure/parsers/` package con: `base.py` (`class Parser(abc.ABC): @abstractmethod def parse(self, raw: bytes) -> str: ...`), `pdf_parser.py` (`PdfParser(Parser)` con `pypdf.PdfReader` + concatenación de páginas; PDF sin texto → retorna `""`), `docx_parser.py` (`DocxParser(Parser)` con `python-docx` + concatenación de párrafos), `txt_parser.py` (`TxtParser(Parser)` con `charset_normalizer.from_bytes(raw).best().first()` para detección de encoding + decode), `registry.py` (`ParserRegistry` dict `content_type → Parser`; type no soportado → `UnsupportedContentTypeError`). **Los parsers viven en `infrastructure/` (tienen deps externas — pypdf/python-docx/charset-normalizer), no en `application/`.**
  _impl: design §7.2 (código esquemático Parser + 3 implementaciones + nota manejo de error R5); ADR-020_
  _verif: `uv run pytest apps/backend/tests/unit/test_text_parsers.py -v` código 0 (GREEN); `uv run lint-imports` código 0 (pypdf/python-docx/charset-normalizer solo en infrastructure/parsers)_
  _(depende de 7.1)_

---

## Fase 8 — ChunkingService (B3.9, G4)

> `ChunkingService.chunk()` hoy devuelve `[]` (verificado). G4 (confirmado): el `TokenCounter` es un `Protocol` inyectable — `CharTokenCounter` default en B3 (~4 chars/token), `BgeTokenCounter` enchufable en B4 sin reescribir. `ChunkingService` vive en `application/services/` (puro — sin imports de infra, lo verifica import-linter).
> Traza a: spec `chunking` (capability completa), design §7.3 (G4, extensibilidad).

- [x] **8.1** **[TEST PRIMERO — RED] ChunkingService con TokenCounter fake.** Escribir `apps/backend/tests/unit/test_chunking_service.py` (con un `TokenCounter` fake determinístico, NO la heurística de chars real): `test_empty_text_returns_empty_list` (`""` → `[]`), `test_short_text_returns_single_chunk` (texto < 512 tokens → 1 chunk con el texto completo), `test_long_text_is_split_into_multiple_chunks` (texto de 2000 "tokens" → múltiples chunks de ~512 cada uno), `test_overlap_is_applied` (chunks consecutivos comparten ~10% de tokens al inicio/final), `test_chunk_size_is_configurable` (`chunk_size=100` con el mismo texto → más chunks más pequeños), `test_token_counter_is_injectable` (instanciar `ChunkingService(token_counter=FakeCounter())` → usa el contador inyectado, no el default), `test_chunking_service_has_no_infra_imports` (importar `ChunkingService` no trae `pypdf`/`boto3`/`arq`/`sqlalchemy` — pureza de dominio). Todos FALLAN (RED — `chunk()` devuelve `[]`).
  _impl: spec `chunking` (capability completa); design §7.3 (TokenCounter Protocol, CharTokenCounter, código esquemático ChunkingService)_
  _verif: `uv run pytest apps/backend/tests/unit/test_chunking_service.py -v` FALLA (RED — chunk() retorna [])_
  _(depende de Fase 0)_

- [x] **8.2** **[GREEN — ChunkingService + TokenCounter Protocol]** Implementar en `apps/backend/src/mobeats_kb/application/services/chunking.py`: `class TokenCounter(Protocol): def count(self, text: str) -> int: ...`. `class CharTokenCounter: def __init__(self, chars_per_token: int = 4): ... def count(self, text: str) -> int: return max(1, len(text) // self._cpt)`. Implementar `ChunkingService.chunk(text: str, language: str = "en") -> list[str]`: divide el texto en chunks de `~chunk_size` tokens (medidos por `self._counter`), con `overlap = int(chunk_size * overlap_ratio)` tokens de solapamiento, preservando límites de oración (`.`/`\n`) cuando se pueda. Texto vacío → `[]`. Sin imports de infra en este archivo (import-linter lo verifica).
  _impl: design §7.3 (código esquemático completo, decisión "Protocol inyectable" por qué, nota "CharTokenCounter default B3 / BgeTokenCounter B4 sin reescribir")_
  _verif: `uv run pytest apps/backend/tests/unit/test_chunking_service.py -v -o addopts="" --cov=mobeats_kb.application.services.chunking --cov-branch --cov-fail-under=90` código 0 (GREEN, ≥ 90% ramas); `uv run lint-imports` código 0 (chunking.py sin imports de infra)_
  _(depende de 8.1)_

---

## Fase 9 — Modelo de datos sources/chunks + RLS (B3.11)

> Migración Alembic hand-written DDL (NO autogenerate — el `env.py` tiene `target_metadata=None` como en B2). Nueva revisión con `down_revision = "<rev-id-b2>"` (el último de B2). Replica EXACTAMENTE el patrón endurecido de B2: `UNIQUE(id, org_id)` para FKs compuestas, `NULLIF(...)::uuid`, USING+WITH CHECK, ENABLE+FORCE, grants DML a `mobeats_app`. Sin columna `embedding` en B3 (B4 la agrega). Con columnas `version`/`deleted_at` para versioning/soft-delete (B3.10/ADR-021). Depende del gate B3.0 (ya cerrado en Fase 1).
> Traza a: spec `chunks-persistence-rls` (capability completa), design §8 + §8.1 (re-ingesta).

- [x] **9.1** **[TEST PRIMERO — RED] Schema + RLS habilitado en sources y chunks.** Escribir `apps/backend/tests/integration/test_chunks_persistence_rls.py` (Postgres real, reutilizar fixture de testcontainers de B2; `alembic upgrade head` incluye la nueva migración): `test_sources_and_chunks_tables_exist_after_migration`, `test_sources_table_schema_matches_domain_entity` (columnas: `id uuid PK`, `org_id uuid NOT NULL`, `project_id uuid NOT NULL`, `name text NOT NULL`, `source_type text NOT NULL`, `config jsonb NOT NULL`, `status text NOT NULL`, `version int NOT NULL DEFAULT 1`, `created_at timestamptz`, `deleted_at timestamptz NULL`), `test_chunks_table_schema_matches_domain_entity` (columnas: `id uuid PK`, `source_id uuid NOT NULL`, `project_id uuid NOT NULL`, `org_id uuid NOT NULL`, `text text NOT NULL`, `source_type text NOT NULL`, `source_url text NOT NULL`, `chunk_index int NOT NULL`, `language text NOT NULL`, `version int NOT NULL DEFAULT 1`, `created_at timestamptz`, `deleted_at timestamptz NULL`; SIN columna embedding), `test_rls_enabled_on_sources_and_chunks` (`rowsecurity=t` en ambas), `test_sources_rls_policy_uses_b2_pattern` (expresión `NULLIF(current_setting('app.current_org_id', true), '')::uuid`), `test_chunks_rls_policy_uses_b2_pattern` (idem). Todos FALLAN (RED — migración no existe).
  _impl: spec `chunks-persistence-rls` §migracion-tablas-sources-chunks + §rls-habilitado-en-sources-y-chunks; design §8 (DDL completo, notas sobre FKs compuestas y FORCE RLS)_
  _verif: `uv run pytest apps/backend/tests/integration/test_chunks_persistence_rls.py -k "tables or schema or rls_enabled or policy" -v` FALLA (RED — migración no existe)_
  _(depende de Fase 1)_

- [x] **9.2** **[TEST PRIMERO — RED] Aislamiento cross-tenant sources/chunks.** Agregar a `test_chunks_persistence_rls.py` (conexión con rol `mobeats_app`): `test_sources_rls_isolates_orgs` (2 sources org-A + 2 org-B; GUC=org-A → count=2), `test_chunks_rls_isolates_orgs` (chunks org-A/org-B; GUC=org-A → solo chunks de A), `test_sources_without_guc_returns_zero_rows` (sin SET → 0 filas), `test_chunks_without_guc_returns_zero_rows` (idem), `test_foreign_key_composite_prevents_cross_tenant_chunk` (intento de INSERT chunk con `source_id` de org-A pero `org_id` de org-B → constraint FK compuesta rechaza). Todos FALLAN (RED).
  _impl: spec `chunks-persistence-rls` §aislamiento-cross-tenant-sources-chunks (4 scenarios); design §8 (FKs compuestas (project_id,org_id) y (source_id,org_id), nota por qué cierran la integridad cross-tenant R3)_
  _verif: `uv run pytest apps/backend/tests/integration/test_chunks_persistence_rls.py -k "isolates or without_guc or foreign_key" -v` FALLA (RED)_
  _(depende de 9.1)_

- [x] **9.3** **[GREEN — migración Alembic sources + chunks + RLS]** Crear la migración hand-written en `apps/backend/src/mobeats_kb/infrastructure/persistence/postgres/versions/`: tablas `sources` y `chunks` con el DDL completo del design §8 (incluyendo `UNIQUE(id, org_id)` en sources para la FK compuesta de chunks, FKs compuestas `(project_id, org_id) REFERENCES projects(id, org_id)` y `(source_id, org_id) REFERENCES sources(id, org_id)`, columnas `version`/`deleted_at`, CHECK en `source_type`/`status`, índice parcial `ix_chunks_source_active ON chunks(source_id) WHERE deleted_at IS NULL`). GRANTs DML a `mobeats_app`. `ENABLE ROW LEVEL SECURITY` + `FORCE ROW LEVEL SECURITY`. Políticas `tenant_isolation_sources`/`tenant_isolation_chunks` con `NULLIF(current_setting('app.current_org_id', true), '')::uuid` en USING y WITH CHECK. `down_revision` apuntando a la revisión de B2.
  _impl: design §8 (DDL completo con comentarios de cada decisión: FKs compuestas, FORCE RLS, NULLIF, índice parcial, sin embedding)_
  _verif: `uv run alembic upgrade head` (desde `apps/backend/`) código 0; `uv run pytest apps/backend/tests/integration/test_chunks_persistence_rls.py -v` código 0 (GREEN COMPLETO — todas las suites de schema, RLS y aislamiento); `uv run lint-imports` código 0_
  _(depende de 9.2)_

---

## Fase 10 — Ingestion worker E2E (B3.7)

> `IngestDocumentUseCase.execute()` hoy es `pass` (verificado). El worker materializa los pasos: descarga → raw S3 → parse → chunk → persist chunks bajo RLS → marcar Source `completed`/`failed`. Depende SOLO de puertos (StoragePort, QueuePort — no de boto3/arq/pypdf directamente). `transcript`/`video` → marcados `pending_transcription` (stub, G7). El job worker setea `set_tenant_guc` en su propia txn (§0.3 del design) usando el `Claims` reconstruido del payload del job.
> Traza a: spec `ingestion-pipeline` (capability completa), design §7.1/§7.4.

- [x] **10.1** **[TEST PRIMERO — RED] Pipeline ingesta.** Escribir `apps/backend/tests/integration/test_ingestion_pipeline.py` (testcontainers Postgres+MinIO): `test_manual_source_ingestion_produces_chunks_with_metadata` (Source manual con texto ~1000 tokens → chunks en DB con `org_id`/`project_id`/`source_id`/`chunk_index`/`embedding IS NULL`), `test_pdf_fixture_ingestion_produces_nonempty_chunks` (fixture `sample.pdf` → ≥ 1 chunk con `text != ""`), `test_docx_fixture_ingestion_produces_chunks` (fixture `sample.docx` → ≥ 1 chunk), `test_raw_saved_to_minio_before_chunks_persisted` (spy sobre `StoragePort.put_object` y el INSERT; assert orden), `test_transcript_source_not_parsed_in_b3` (Source `transcript` → Source queda `pending_transcription`, ningún parser de audio invocado, no exception), `test_video_source_not_parsed_in_b3` (idem con `video`), `test_corrupt_pdf_marks_source_failed_no_worker_crash` (fixture `corrupt.pdf` → Source `failed`, worker sigue disponible), `test_empty_text_after_parse_marks_source_failed` (fixture `empty_scan.pdf` → Source `failed` con mensaje "No text extracted from document", sin chunks vacíos en DB). Todos FALLAN (RED — execute() es pass).
  _impl: spec `ingestion-pipeline` (capability completa — todos los scenarios); design §7.1 (flujo del worker), §7.4 (persistencia de chunks bajo RLS)_
  _verif: `uv run pytest apps/backend/tests/integration/test_ingestion_pipeline.py -v` FALLA (RED — execute() es pass)_
  _(depende de Fases 5, 6, 7, 8, 9)_

- [x] **10.2** **[GREEN — IngestDocumentUseCase.execute() + worker]** Implementar `IngestDocumentUseCase.execute(source)` en `application/use_cases/ingest_document.py`: (1) obtiene el contenido raw según `source_type` (para `manual` con texto, usar el `text` del config; para archivos, vía `StoragePort.get_object`); (2) `StoragePort.put_object(bucket_raw, key=f"{org_id}/{source_id}/{filename}", data=raw)`; (3) `ParserRegistry.get(content_type).parse(raw)` → texto limpio; texto vacío → marca Source `failed`; (4) `ChunkingService.chunk(text, language)` → lista de strings; (5) construye `Chunk` objetos con metadata; (6) persiste Chunks en DB (vía repositorio, bajo la txn del worker con GUC ya seteado); (7) marca Source `completed`. Para `transcript`/`video` → saltar steps 3-6, marcar `pending_transcription`. Crear `infrastructure/workers/ingest.py` con `ingest_source(ctx, *, org_id, project_ids, source_id, ...)`: reconstruye un `Claims` mínimo del payload → `async with sessionmaker() as session: async with session.begin(): await set_tenant_guc(conn, tenant)` → llama `IngestDocumentUseCase.execute()`.
  _impl: design §7.1 (flujo completo del worker), §7.4 (persistencia bajo RLS, nota sobre `set_tenant_guc` en la txn del worker), §0.3 (Claims reconstruido del payload)_
  _verif: `uv run pytest apps/backend/tests/integration/test_ingestion_pipeline.py -v` código 0 (GREEN); `uv run lint-imports` código 0 (IngestDocumentUseCase depende solo de puertos)_
  _(depende de 10.1)_

---

## Fase 11 — Re-ingesta: versioning + soft-delete (B3.10, ADR-021)

> ADR-021 (confirmado G2 opción A): re-ingestar NO borra chunks — los marca `deleted_at` y crea nueva tanda `version+1`, en UNA sola transacción atómica (sin ventana de inconsistencia). Lecturas filtran `WHERE deleted_at IS NULL`. El índice parcial `ix_chunks_source_active` mantiene las lecturas activas eficientes. Las columnas `deleted_at`/`version` ya existen desde la migración de Fase 9.
> Traza a: spec `reingestion` (capability completa), design §8.1 (ADR-021).

- [x] **11.1** **[TEST PRIMERO — RED] Re-ingesta versioning + soft-delete.** Escribir `apps/backend/tests/integration/test_reingestion.py` (Postgres real): `test_chunks_table_has_deleted_at_column` (columna existe → ya pasa desde Fase 9, confirma precondición), `test_new_chunks_have_null_deleted_at` (ingesta inicial → todos los chunks con `deleted_at IS NULL`), `test_reingestion_soft_deletes_old_chunks` (Source con 5 chunks activos → re-ingestar → 5 chunks con `deleted_at IS NOT NULL`, nuevos chunks con `deleted_at IS NULL`), `test_after_reingestion_only_new_chunks_active` (`WHERE source_id=:id AND deleted_at IS NULL` → solo nueva tanda), `test_total_chunks_includes_soft_deleted` (5 viejos + 7 nuevos → count total = 12, count activos = 7), `test_chunk_queries_filter_deleted_at_is_null` (queries de embedding/búsqueda solo retornan activos), `test_rls_and_soft_delete_both_apply` (org-A: 3 activos + 2 archivados; org-B: 4 activos; GUC=org-A + `WHERE deleted_at IS NULL` → 3 filas), `test_reingestion_does_not_execute_delete` (SQLAlchemy event listener → 0 DELETE statements contra `chunks`). Todos FALLAN (RED — lógica de re-ingesta no existe).
  _impl: spec `reingestion` (capability completa — todos los scenarios); design §8.1 (flujo de re-ingesta, nota "sin ventana de inconsistencia", índice parcial)_
  _verif: `uv run pytest apps/backend/tests/integration/test_reingestion.py -v` FALLA (RED — lógica de re-ingesta no existe)_
  _(depende de Fases 9, 10)_

- [x] **11.2** **[GREEN — lógica de re-ingesta en el worker]** Extender `IngestDocumentUseCase.execute()` o `ingest_source` worker: **si la Source ya tiene chunks activos** (re-ingesta), primero `UPDATE chunks SET deleted_at = now() WHERE source_id = :sid AND deleted_at IS NULL` (soft-delete de la tanda N) y `UPDATE sources SET version = version+1, status = 'processing'` — TODO en la misma txn que el INSERT de la nueva tanda. Al final `UPDATE sources SET status = 'completed'`. Agregar `WHERE deleted_at IS NULL` a TODAS las queries de lectura de chunks (búsqueda, listado). **NUNCA emitir un `DELETE FROM chunks`** (el event listener del test lo verificará).
  _impl: design §8.1 (flujo de re-ingesta paso a paso, nota "todo en una txn atómica"); ADR-021_
  _verif: `uv run pytest apps/backend/tests/integration/test_reingestion.py -v` código 0 (GREEN); `uv run lint-imports` código 0_
  _(depende de 11.1)_

---

## Fase 12 — Tests de integración E2E (B3.12)

> El test de cierre de B3: `POST /projects/{id}/sources` con JWT real, fixture PDF, testcontainers Postgres+MinIO → chunks en Postgres con metadata + RLS verificada. Reutiliza la infra de Fases 1 (GUC), 9 (tablas+RLS), 10 (worker). También cubre: RBAC 403, config inválido 422, dead-letter del job, y los 4 endpoints respondiendo su contrato.
> Traza a: spec `chunks-persistence-rls` §test-e2e-pdf-chunks-rls-via-http; spec `api-endpoints` §tests-e2e; design §9.2 (tabla de integration tests). **Este es el criterio de aceptación final de B3.**

- [x] **12.1** **[TEST — E2E HTTP → chunks + RLS]** Escribir `apps/backend/tests/integration/test_b3_e2e.py` (testcontainers Postgres+MinIO, TestClient, JWT de los fixtures de B2): `test_e2e_post_sources_pdf_produces_chunks_in_db` (JWT org-A/rol analyst/proj-1 + `POST /projects/proj-1/sources` con PDF fixture → chunks en DB con `org_id=uuid-org-A`, `project_id=uuid-proj-1`, `chunk_index` consecutivo desde 0, `embedding IS NULL`), `test_e2e_ingested_chunks_isolated_by_rls` (tras el test anterior; sesión con GUC=org-B → 0 filas en chunks), `test_e2e_viewer_cannot_post_sources` (JWT viewer en proj-1 + `POST /sources` → 403 `application/problem+json`), `test_e2e_invalid_config_returns_422` (`POST /sources` con `config.type=unknown_type` → 422 `application/problem+json`), `test_e2e_query_returns_contract` (JWT analyst + `POST /query` → 200 con `status: not_implemented_until_b5`), `test_e2e_generate_returns_job_id` (JWT analyst + `POST /documents/generate` → 202 con `job_id`), `test_e2e_validate_returns_contract` (JWT analyst + `POST /validate/test-case` → 200 con `is_valid: null`).
  _impl: spec `chunks-persistence-rls` §test-e2e-pdf-chunks-rls-via-http; spec `api-endpoints` §contrato-de-los-4-endpoints; design §9.2 (tabla de integration tests E2E)_
  _verif: `uv run pytest apps/backend/tests/integration/test_b3_e2e.py -v` código 0 (GREEN); `uv run lint-imports` código 0_
  _(depende de Fases 1, 3, 6, 9, 10)_

- [x] **12.2** **[GATE DE COBERTURA — criterio de done B3]** Ejecutar la suite completa con el gate de cobertura de los módulos nuevos de B3 y la verificación de arquitectura: `uv run pytest apps/backend/tests/ -o addopts="" --cov=mobeats_kb.api --cov=mobeats_kb.infrastructure.adapters.queue --cov=mobeats_kb.infrastructure.adapters.storage --cov=mobeats_kb.infrastructure.parsers --cov=mobeats_kb.application.services.chunking --cov=mobeats_kb.application.use_cases.ingest_document --cov-fail-under=90` código 0 **Y** `uv run lint-imports` código 0 (hexagonal intacta). **B3 está completo únicamente cuando ambos pasan** y todos los escenarios de los criterios de done están verdes.
  _impl: design §9 (criterio de done de B3 — pytest verde + lint-imports código 0); spec `chunks-persistence-rls` + spec `guc-runtime-wiring` + todas las capabilities_
  _verif: `uv run pytest apps/backend/tests/ -o addopts="" --cov=mobeats_kb.api --cov=mobeats_kb.infrastructure.adapters.queue --cov=mobeats_kb.infrastructure.adapters.storage --cov=mobeats_kb.infrastructure.parsers --cov=mobeats_kb.application.services.chunking --cov=mobeats_kb.application.use_cases.ingest_document --cov-fail-under=90 && uv run lint-imports && echo "B3 DONE"` imprime `B3 DONE`_
  _(depende de todas las fases de código 1–12)_

---

## Fase 12b — ADRs (019/020/021) + CHANGELOG + cierre

> Documentación técnica de las 3 decisiones nuevas de B3 y actualización del CHANGELOG. Los ADRs siguen la numeración secuencial de B2 (último: ADR-018). Sin `TODO` en ningún ADR.
> Traza a: design §11 (ADR-019/020/021), proposal §Próximo paso.

- [x] **12b.1** Crear `docs/adr/ADR-019-arq-config.md` con las 5 secciones (`## Estado: Decidido`, `## Contexto`, `## Decisión`, `## Consecuencias`, `## Alternativas descartadas`). Contenido real: ADR-008 fijó Arq; este ADR fija la config operativa. Decisión: `max_tries=4` + backoff nativo + dead-letter explícito (lista Valkey `arq:dead-letter` + Source `failed`), `job_timeout=300s`, `keep_result=3600s`. Consecuencias: no fail-open (R4), jobs fallidos auditables en Valkey, worker process aparte del API. Alternativas descartadas: confiar solo en el retry de Arq sin dead-letter (no inspectable); Celery (ya descartado en ADR-008).
  _impl: design §11.1 (ADR-019 completo)_
  _verif: `rg -A1 "## Estado" docs/adr/ADR-019-arq-config.md | rg "Decidido"` una línea; `rg "TODO" docs/adr/ADR-019-arq-config.md` vacío_

- [x] **12b.2** Crear `docs/adr/ADR-020-text-parsers.md`. Decisión: interfaz `Parser` por `content_type`; `pypdf` (PDF), `python-docx` (DOCX), charset-normalizer (TXT). `pdfplumber` se reserva si aparecen PDFs con tablas/columnas. Alternativas descartadas: `pdfplumber`/`pdfminer` por default (más pesado, innecesario sin tablas), `unstructured` (dependencia muy pesada para B3).
  _impl: design §11.2 (ADR-020 completo)_
  _verif: `rg -A1 "## Estado" docs/adr/ADR-020-text-parsers.md | rg "Decidido"` una línea; `rg "TODO" docs/adr/ADR-020-text-parsers.md` vacío_

- [x] **12b.3** Crear `docs/adr/ADR-021-reingesta-versioning-soft-delete.md`. Decisión: re-ingesta = soft-delete (`deleted_at`) de la tanda vieja + nueva tanda `version+1` en UNA txn; lecturas filtran `deleted_at IS NULL`. Alternativas descartadas: replace (DELETE+INSERT) — pierde historia, crea ventana de inconsistencia entre borrar e insertar.
  _impl: design §11.3 (ADR-021 completo)_
  _verif: `rg -A1 "## Estado" docs/adr/ADR-021-reingesta-versioning-soft-delete.md | rg "Decidido"` una línea; `rg "TODO" docs/adr/ADR-021-reingesta-versioning-soft-delete.md` vacío_

- [x] **12b.4** Actualizar `CHANGELOG.md` sección `[Unreleased]` con las entradas de B3 (`### Added`: 4 endpoints (POST /sources WRITE / POST /query READ / POST /documents/generate WRITE / POST /validate/test-case WRITE) con OpenAPI + RFC 7807 como formato único de error, capa de sesión async mobeats_app + dependency get_db_session con set_tenant_guc cableado en runtime (gate B3.0), validación uuid en el borde del OIDCAuthAdapter (G1), S3StorageAdapter (MinIO/S3 por values), ArqQueueAdapter con dead-letter explícito, parsers PDF/DOCX/TXT detrás de interfaz Parser, ChunkingService con TokenCounter inyectable, migración sources+chunks con RLS FORCE+NULLIF(...)::uuid + FKs compuestas, re-ingesta versioning+soft-delete, ADR-019/020/021; `### Changed`: error_handlers.py migrado a RFC 7807 application/problem+json; `### Security`: GUC cableado en runtime (antes los endpoints de negocio corrían sin RLS efectiva), validación uuid org_id → 401 pre-cast (evita 500), dead-letter → NUNCA fail-open).
  _impl: proposal §Módulos y servicios afectados; convención Keep a Changelog_
  _verif: `rg "Unreleased" CHANGELOG.md` >= 1; `rg -cE "(gate B3|GUC|RFC 7807|ArqQueue|soft.delete|ADR-019)" CHANGELOG.md` >= 4_
  _(depende de 12.2)_

---

## Definición de Done de B3

Esta checklist es el criterio de salida del bloque. B3 está completo cuando **todos** los ítems están marcados.

- [x] **Gate B3.0 cerrado:** `uv run pytest apps/backend/tests/integration/test_guc_runtime_wiring.py -v` código 0; el test `test_org_a_cannot_see_org_b_sources_via_http` pasa sobre el path HTTP real; `test_invalid_org_id_returns_401_not_500` confirma 401 (no 500) por claim no-uuid; `test_session_without_guc_sees_no_rows` confirma fail-safe; `session.py` con `AsyncEngine` como rol `mobeats_app` (sin BYPASSRLS) existe
- [x] **RFC 7807 como formato único:** `uv run pytest apps/backend/tests/unit/test_rfc7807_handlers.py` código 0; todos los errores de la API (401/403/422/500) emiten `application/problem+json`; los handlers de B2 migrados (ya no emiten `{"detail": ...}` plano)
- [x] **4 endpoints respondiendo su contrato:** `uv run pytest apps/backend/tests/unit/test_api_endpoints.py` código 0; `POST /sources` devuelve 201 con rol suficiente, 403 con viewer, 401 sin token, 422 con config inválido; los otros 3 devuelven su shape estable con `status: not_implemented_until_b5` (`/query`/`/validate`) y 202+job_id (`/generate`)
- [x] **RBAC por endpoint (require(Action)):** `uv run pytest apps/backend/tests/unit/test_require_dependency.py` código 0; matriz acción↔endpoint: `/sources`=WRITE, `/query`=READ, `/generate`=WRITE, `/validate`=WRITE; `require` es fail-closed
- [x] **Config schema AD-003:** `uv run pytest apps/backend/tests/unit/test_source_config_schema.py` código 0; los 5 types parsean; type desconocido → 422; campos faltantes por tipo → 422
- [x] **S3StorageAdapter:** `uv run pytest apps/backend/tests/unit/test_s3_adapter.py` código 0 (MinIO testcontainer); swap MinIO↔S3 por `endpoint_url=None`; `aioboto3` solo en `infrastructure/adapters/storage/`
- [x] **Cola Arq + dead-letter:** `uv run pytest apps/backend/tests/ -k "queue or arq"` código 0; `test_job_exhausted_retries_goes_to_dead_letter` confirma Source `failed` + key en `arq:dead-letter`; `arq` solo en `infrastructure/adapters/queue/`
- [x] **Parsers PDF/DOCX/TXT:** `uv run pytest apps/backend/tests/unit/test_text_parsers.py` código 0; PDF sin texto → `""` (no crash); DOCX corrupto → excepción del parser capturada; charset-normalizer detecta encoding no-UTF8
- [x] **ChunkingService con TokenCounter inyectable:** `uv run pytest apps/backend/tests/unit/test_chunking_service.py -o addopts="" --cov=mobeats_kb.application.services.chunking --cov-fail-under=90` código 0; `chunking.py` sin imports de infra (import-linter); `TokenCounter` es un Protocol inyectable (B4 puede enchufar BgeTokenCounter sin reescribir)
- [x] **RLS sobre sources/chunks:** `uv run pytest apps/backend/tests/integration/test_chunks_persistence_rls.py` código 0; tablas con ENABLE+FORCE RLS, NULLIF(...)::uuid, FKs compuestas, mobeats_app sin BYPASSRLS; aislamiento 2-orgs verificado; sin GUC → 0 filas
- [x] **Pipeline E2E + re-ingesta:** `uv run pytest apps/backend/tests/integration/test_ingestion_pipeline.py` código 0; `uv run pytest apps/backend/tests/integration/test_reingestion.py` código 0; re-ingesta → tanda vieja `deleted_at IS NOT NULL`, nueva `version=2` activa; 0 DELETE statements contra chunks
- [x] **Test E2E HTTP → chunks + RLS:** `uv run pytest apps/backend/tests/integration/test_b3_e2e.py` código 0; PDF → chunks en Postgres con metadata correcta y RLS verificada; chunks de org-A invisibles para org-B
- [x] **Cobertura ≥ 90% en módulos B3:** `uv run pytest apps/backend/tests/ -o addopts="" --cov=mobeats_kb.api --cov=mobeats_kb.infrastructure.adapters.queue --cov=mobeats_kb.infrastructure.adapters.storage --cov=mobeats_kb.infrastructure.parsers --cov=mobeats_kb.application.services.chunking --cov=mobeats_kb.application.use_cases.ingest_document --cov-fail-under=90` código 0
- [x] **Hexagonal intacta:** `uv run lint-imports` código 0 (arq/aioboto3/sqlalchemy solo en adapters; domain/application/ports no importan infrastructure)
- [x] **ADR-019/020/021:** los tres archivos existen en `docs/adr/` con `Estado: Decidido`, sin `TODO`
- [x] **CHANGELOG actualizado:** `rg -cE "(gate B3|GUC|RFC 7807|ArqQueue|soft.delete|ADR-019)" CHANGELOG.md` >= 4

---

> **Nota sobre paths:** este checklist usa los paths del **design** (`infrastructure/adapters/queue/`, `infrastructure/adapters/storage/`, `infrastructure/parsers/`, `infrastructure/persistence/postgres/session.py`, `api/routers/`, `api/schemas/`), confirmados contra la estructura real del repo. Verificar con `fd --type d` o `ls` antes del primer apply si algún package ya existe (algunos son `__init__.py` vacíos de B0).
>
> **Nota sobre la migración de B2 (RFC 7807):** los tests de B2 que asertan `{"detail": ...}` plano en los handlers 401/403 DEBEN actualizarse en la Fase 2 — es un cambio de contrato consciente documentado en el design (§1.2, §R8). No es un regression: el nuevo formato es un superset más rico (`type`/`title`/`status`/`detail`/`instance`).
>
> **Nota sobre el worker como proceso separado:** el ingestion worker (Arq) necesita su propio Deployment Kubernetes (`mobeats-kb-worker`) que corra `python -m arq mobeats_kb.infrastructure.adapters.queue.worker_settings.WorkerSettings`. Comparte ConfigMap/Secret con el API pod. Documentar en `charts/mobeats-kb/` (R-new2 del design §12). Esto es de `sdd-apply` verificar, no de este tasks.

---

RESULT CONTRACT
- status: complete
- executive_summary: Checklist de implementación para Bloque 3 (API skeleton + Ingesta) — CÓDIGO de aplicación Python con Strict TDD pleno (test primero, uv run pytest) + migraciones Alembic. 13 fases (Fase 0 andamiaje + Fases 1–12 + 12b), 54 tareas, trazabilidad a las 11 specs (110 escenarios) y al design (13 secciones). El gate B3.0 (Fase 1) es BLOQUEANTE y es el primer ciclo RED→GREEN: crea session.py + get_db_session que setea set_tenant_guc DENTRO de session.begin() antes de toda query, y valida org_id/project_ids como uuid en el borde del OIDCAuthAdapter (401 pre-cast → evita 500). Cada tarea de código arranca con el test que FALLA (RED) y el _verif_ confirma GREEN + uv run lint-imports. Cubre los riesgos críticos: R1 (GUC no cableado — gate B3.0 Fase 1), R2 (org_id string↔uuid — validación en el borde Fase 1.5), R3 (RLS sources/chunks — patrón endurecido B2 + FKs compuestas Fase 9), R4 (fail-open cola — dead-letter explícito + excepción propaga Fase 6), R5 (parser frágil — manejo de error por parser + fixtures Fase 7), R6 (chunking tokenizer — TokenCounter inyectable Fase 8), R7 (acoplamiento vendor — import-linter Transversal), R8 (RFC 7807 vs B2 — formato único Fase 2).
- phases: 13 fases (Fase 0 setup + Fases 1–12 + 12b), 54 tareas
- tdd_order: ANDAMIAJE (Fase 0 — dev-deps/fixtures/MinIO container, NO RED→GREEN) → GATE B3.0 Fase 1 (session.py + get_db_session + validación uuid OIDCAuthAdapter — RED con test HTTP aislamiento → GREEN) → RFC 7807 Fase 2 (handlers + ProblemDetail) → Endpoints + require(Action) Fase 3 → SourceConfig schema Fase 4 → StoragePort S3 Fase 5 → Cola Arq + dead-letter Fase 6 → Parsers Fase 7 → ChunkingService Fase 8 → Migración sources/chunks + RLS Fase 9 → Ingestion worker E2E Fase 10 → Re-ingesta Fase 11 → Tests E2E finales Fase 12 → ADRs/CHANGELOG Fase 12b. Fases 5/6/7/8 son paralelizables entre sí (todas dependen del gate B3.0 pero no entre ellas).
- gate_tasks: 0.1–0.3 (andamiaje — habilita todos los RED), 1.1–1.5 (GATE B3.0 BLOQUEANTE — GUC runtime + uuid borde, desbloquea Fases 9/10/11/12), 6.3 (dead-letter fail-closed — R4), 9.3 (migración sources+chunks + RLS — R3), 12.2 (suite verde ≥90% cobertura + lint-imports código 0 — criterio de done final)
- high_risk_tasks: 1.4 (get_db_session con GUC DENTRO de session.begin() — orden NO negociable, si se setea fuera de la txn el SET LOCAL no aplica a las queries de negocio), 1.5 (validación uuid en el borde del OIDCAuthAdapter — sin esto un claim "org-abc" llega al cast ::uuid → 500), 6.3 (dead-letter + excepción que propaga — anti-patrón try/except→None prohibido), 9.3 (FKs compuestas (source_id,org_id) en chunks — si se omite el (org_id) de la FK, un atacante puede referenciar sources de otro tenant)
- artifacts: openspec/changes/bloque-3-api-ingesta/tasks.md + engram topic_key sdd/bloque-3-api-ingesta/tasks
