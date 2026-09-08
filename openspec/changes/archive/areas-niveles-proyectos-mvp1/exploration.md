Artefacto generado en la fase `explore` del cambio `areas-niveles-proyectos-mvp1` el 2026-09-02. Copia canónica en Engram topic `sdd/areas-niveles-proyectos-mvp1/explore`.

# Exploración: areas-niveles-proyectos-mvp1 — tres huecos

Read-only. Toda afirmación sobre código lleva `file:line`. Nada fue ejecutado: las conclusiones
sobre comportamiento en runtime son derivadas de lectura y están marcadas como tales.

---

## Hueco 1 — Integración real con Google Drive

### Qué hay hoy, exactamente

| Pieza | Ubicación | Qué es |
|---|---|---|
| Valor de enum | `apps/backend/src/mobeats_kb/domain/value_objects/enums.py:14` | `GOOGLE_DRIVE = "google_drive"` dentro de `SourceType` |
| Config schema | `apps/backend/src/mobeats_kb/api/schemas/source_config.py:37-46` | `GoogleDriveConfig(type: Literal["google_drive"], folder_id: str)` — **un solo campo** |
| Union discriminada | `source_config.py:117-120` | `SourceConfig` con `Field(discriminator="type")` |
| Alta de source | `apps/backend/src/mobeats_kb/api/routers/sources.py:183-248` | Persiste + encola `ingest_source` con `storage_key: None` (`sources.py:244`) |
| Worker | `apps/backend/src/mobeats_kb/infrastructure/workers/ingest.py:20-21` | `SCOPE: B3 only — no real google_drive/openproject download` |
| UI | `apps/frontend/components/atoms/SourceTypeSelector.tsx:18,26`; `apps/frontend/components/molecules/SourceConfigFields.tsx:129-135` | El tipo **es seleccionable** y pide `folder_id` |

**Hallazgo verificado, y contradice el "no existe" en sentido peligroso**: `google_drive` no es
inerte — es *alcanzable y roto*. El camino, leído de punta a punta:

1. `POST /projects/{id}/sources` acepta `config.type = "google_drive"` (`sources.py:197`), persiste
   la `Source` y encola con `storage_key: None` (`sources.py:244`).
2. `run_ingest_source` deriva un `storage_key` inventado: `build_raw_storage_key(org_id, source_id,
   filename)` con `filename` = `config.get("filename", "document")` (`ingest.py:121,167-172`).
   `GoogleDriveConfig` no tiene `filename`, así que la clave es `{org}/{sid}/document`.
3. `IngestDocumentUseCase.execute` cortocircuita solo `transcript`/`video`
   (`ingest_document.py:50,239-241`); `google_drive` **no** está en ese frozenset, así que cae al
   `get_object` de S3/MinIO (`ingest_document.py:245`) contra una clave que nunca se escribió.
4. `StorageError` → rama de `ingest.py:347-378` → `status='failed'` con prefijo
   `STORAGE_FAILURE_PREFIX`.

Es decir: hoy una fuente de Drive se puede crear desde la UI y termina en `failed` con un
diagnóstico que le dice al operador que revise permisos de bucket. **No verificado por ejecución** —
derivado de lectura; conviene confirmarlo con un test antes de tratarlo como hecho.

### Dónde engancharía una implementación real

- **Puerto nuevo**: no existe un `DriveClientPort`. El patrón del repo es `ports/*.py` + adapter en
  `infrastructure/adapters/`. `ports/storage_port.py` es el molde más cercano (`StorageError` como
  excepción de puerto, ver su uso en `ingest.py:347`).
- **Punto de fan-out**: `ingest_document.py:243-245` (Step 2, "download raw from storage") es el
  único lugar donde hoy se obtiene el byte stream. Una carpeta de Drive no es *un* documento: es N,
  así que el enganche natural no es "otro `get_object`" sino un **job de descubrimiento** que enumere
  la carpeta y encole N `ingest_source` de tipo parseable — el pipeline por documento no cambia.
- **Ruta relativa (§7.1)**: el único campo de procedencia por chunk hoy es `chunks.source_url`
  (`chunk_repository.py:100-102`, `ports/retrieval_port.py:46`, indexado en OpenSearch como
  `keyword` en `opensearch_adapter.py:73`). **No hay `relative_path` en ninguna parte.** Guardar la
  ruta completa y recortar el primer segmento en presentación (§7.1) exige columna nueva o sobrecargar
  `source_url`; sobrecargarlo rompe la semántica que `generator.py:31,58` le da al LLM ("cita la
  fuente (source_url)").

### Decisiones abiertas

1. **Autenticación.** El repo **ya tiene** `google.oauth2.service_account` en producción
   (`vertex_gemini_adapter.py:38,74-76`, scopes en `:44`), y `pyproject.toml:297` confina el prefijo
   `google` a infra vía import-linter. Service account es el camino de menor fricción **y** el que
   §5.5 del requerimiento señala como el único que evita que la ingesta falle después. OAuth de
   usuario obligaría a almacenar y refrescar tokens por usuario — infraestructura que hoy no existe.
   **No decidido, pero el sesgo del repo es claro.**
2. **Detección de cambios.** No hay nada: ni polling, ni webhooks, ni scheduler recurrente. El único
   worker periódico del repo es `reconcile_orphaned_sources.py`. Push notifications de Drive exigen
   un endpoint público con verificación de canal y renovación cada ≤7 días. Polling exige un
   scheduler. Manual (re-sincronizar con un botón) es lo único que no agrega infraestructura.
3. **Documento que se mueve entre carpetas de distinta sensibilidad.** Sin resolver, y es un agujero
   de **seguridad**, no de UX: si un doc pasa de `Confidencial` a `Público interno` y la ingesta no
   lo detecta, sus chunks siguen clasificados como confidenciales (o peor, al revés). Como el
   retrieval hoy no filtra por sensibilidad en absoluto (`retrieval_adapter.py:44-53` filtra solo
   `project_id` + `deleted_at`), el modo de falla es silencioso.
4. **§5.4 sin resolver**: "fuentes propias" que un Miembro agrega — no se sabe con qué sensibilidad
   quedan ni dónde viven si el contenido del área viene de Drive.

### Dependencias nuevas

- `google-api-python-client` (o llamadas HTTP directas a la API de Drive v3 con `httpx`, ya presente
  en `pyproject.toml:20`). **No está**: la única mención de `googleapiclient` en el árbol es en
  `uv.lock` como transitiva.
- `google-auth` **sí está** (transitivo de `google-genai>=2.8.0`, `pyproject.toml:60`) y ya se usa.
- El allowlist de mypy `pyproject.toml:294-297` ya cubre el prefijo `google`.

### Estimación de incertidumbre

| Parte | Clase | Confianza |
|---|---|---|
| Adapter de Drive (listar carpeta, descargar archivo, service account) | escribir código conocido | Alta |
| Validación del link en el alta (UC-A2) | escribir código conocido, **una vez decidido §5.5** | Alta |
| Almacenar y mostrar la ruta relativa recortada (§7.1) | código conocido + **1 decisión de schema** | Media-alta |
| Detección de cambios | **no sabemos qué hacer** — tres opciones con infraestructura distinta | Baja |
| Documento que cambia de sensibilidad | **no sabemos qué hacer** — ni siquiera está planteado en el requerimiento | Baja |
| Fuentes propias vs. las 3 carpetas (§5.4) | **no definido en el requerimiento** | Baja |

Lectura: ~60% es código conocido; el ~40% restante son tres preguntas de producto sin respuesta, y
dos de las tres tienen consecuencias de clasificación de acceso, no solo de refresco.

---

## Hueco 2 — Dónde vive "General" en el path de retrieval

### Cómo se resuelve hoy el scope, de punta a punta

1. **Auth/RBAC** — `api/dependencies/rbac.py:248-261`. `_resolve_project_id` saca `project_id` del
   path param o del body JSON (`rbac.py:102-142`). Si es `None`:
   **`raise ForbiddenError("Forbidden")` INCONDICIONAL** (`rbac.py:249-261`). Un valor falsy (`""`)
   también revienta antes, en `rbac.py:135`.
2. **Endpoint** — `api/routers/query.py:283-294`: `SELECT 1 FROM projects WHERE id = :project_id AND
   org_id = :org_id`; ausente → 403.
3. **Conversación** — `query.py:306-316` construye `Conversation(project_id=ProjectId(body.project_id))`;
   la tabla tiene `project_id uuid NOT NULL` con FK compuesta
   (`20260820_0001:126,132`) y el índice de actividad keyeado ahí (`:178-179`).
4. **Use case** — `query_knowledge.py:105-112` mete `project_id` en el estado del grafo.
5. **Filtro SQL** — dos ramas, ambas de un solo proyecto:
   - semántica: `retrieval_adapter.py:44-53` — `WHERE deleted_at IS NULL AND project_id = :pid AND
     embedding IS NOT NULL`, pasado en `:98`.
   - léxica: `rag/nodes/retriever.py:80-83` — `filters={"org_id": ..., "project_id": ...}`, y el
     docstring de `:8` dice **"Filters for lexical search contain EXACTLY {org_id, project_id} (no
     extras)"**.

**La cadena es escalar de punta a punta.** No hay ni un punto donde el scope sea una lista.

### Dónde tendría que representarse "General", y qué se rompe

| Opción | Qué se rompe |
|---|---|
| **`project_id = NULL`** | `rbac.py:249-261` responde **403 antes de llegar al handler** (fail-closed incondicional, agregado deliberadamente en S3 y con guardrail `test_no_protected_endpoint_allows_optional_project_id`). Además `conversations.project_id` es `NOT NULL` (`20260820_0001:126`) y el índice de actividad lo tiene adentro (`:179`). Rompe tres capas. |
| **Centinela (`project_id = "general"` o un UUID reservado)** | Pasa RBAC solo si el centinela está en `claims.project_ids` — o sea que hay que fabricar un grant. Y falla en `query.py:283-287` (`SELECT 1 FROM projects`) salvo que exista una fila real. Una fila real de `projects`/`collections` llamada "General" sería exactamente el tipo de estructura mentirosa que ADR-040 rechaza al descartar `subareas`. |
| **Eje nuevo separado del de autorización** (`scope_kind ∈ {area, general}` + `area_id` nullable, con el eje de colección resuelto **derivado** de los grants del usuario) | Es el único que no miente. Cuesta: `require()` deja de servir para `/query` tal como está (o necesita un `require_scope()` hermano de `require_org()`, `rbac.py:269-318`, que ya es el precedente de "endpoint sin project_id en scope"); el filtro SQL pasa de `project_id = :pid` a `project_id = ANY(:pids)` en `retrieval_adapter.py:48` y el filtro léxico de `retriever.py:80-83` pasa a `terms`; y `conversations` necesita el `project_id` nullable + el `collection_id` que ADR-040 ya prevé. |

**El costo real de "General" no es el filtro SQL — es que el eje de autorización y el eje de scope de
consulta hoy son el mismo objeto, y "General" los separa.** Esto es coherente con ADR-040 (que ya
separa `collections` de `projects`) pero lo extiende: ADR-040 no dice nada sobre que el *scope de una
consulta* pase de escalar a conjunto.

### Interacción con "solo ves áreas donde tu Nivel tiene ≥1 carpeta"

- La expansión de grants a colecciones ya existe y es pura: `permission_resolution.py:54-101`
  (`org > area > collection`, most-specific-wins). Un scope "General" = las claves de
  `resolve_effective_grants(...)`, que es literalmente lo que hoy alimenta `claims.project_ids`
  (`permission_resolution.py:72-74`).
- **Pero esa función resuelve `(colección → rol)`, no `(área × sensibilidad → visible)`.** El eje de
  sensibilidad no existe en ninguna parte del modelo de permisos: `role_grants` tiene
  `scope_type ∈ ('org','area','collection')` (`20260824_0003:127-137`) y un `role` del enum viejo de
  5 valores. La regla "≥1 carpeta habilitada" **no se puede evaluar hoy** — falta la tabla de accesos
  por `(sujeto, área, sensibilidad)` que §7.2 del requerimiento pide.
- Caso borde §5.3 (usuario sin ninguna carpeta en ninguna área) cae solo si "General" se computa
  como conjunto: el conjunto es vacío y el retrieval devuelve 0 chunks. Con `project_id = ANY('{}')` 
  Postgres devuelve 0 filas sin error. Es la degradación correcta, pero hay que decidir si la UI
  muestra vacío o bloquea (el requerimiento lo deja abierto).

---

## Hueco 3 — `project_roles`: la afirmación es medio verdadera, y la mitad falsa es la cara

**Verificado**: no hay ningún consumidor en código de producción. Grep sobre `**/*.{py,ts,tsx}`
por `project_roles|ProjectRole` (47 coincidencias, listado completo) devuelve:

### Sin consumidores — confirmado
- **Ningún** repositorio, servicio, router, adapter ni caso de uso la lee o escribe.
- **Ninguna** referencia en el frontend.
- La entidad de dominio `ProjectRole` (`domain/entities/project_role.py:12-23`) está exportada en
  `domain/entities/__init__.py:6,16` y **nunca se instancia** en ninguna parte del árbol. Depende del
  enum `Role` (`project_role.py:8`), que ADR-040 decide retirar.
- `domain/entities/user.py:15` solo la menciona en un docstring.

### CON consumidores — y esto contradice el ADR
1. **Migraciones**: `20260603_0001:47,64,92-109,186,198,201` la crean, le ponten RLS ENABLE+FORCE y
   la incluyen en `_TENANT_TABLES`. Es una de las 4 tablas de ese tuple, así que quitarla toca los
   loops de `:186` y `:198`.
2. **Tests de integración VIVOS**: `apps/backend/tests/integration/test_rls_multitenancy.py` la
   ejercita en **~20 sitios**, incluidos **6 tests dedicados**:
   `test_project_roles_table_schema` (`:267`), `test_rls_project_roles_filtered_by_org` (`:421`),
   `test_project_roles_cross_tenant_project_id_rejected` (`:516`),
   `test_project_roles_org_a_user_cross_org_project_rejected` (`:564`), más
   `test_cross_tenant_join_isolation` (`:459-464`) y las aserciones de conjunto en `:246`, `:322`,
   `:339`, `:376`. Dos de esos tests están rotulados como **vector de integridad CRITICAL** (`:520-524`).
3. **`openspec/specs/rls-multitenancy/spec.md` la nombra NORMATIVAMENTE en 4 requirements vivos**:

| Requirement | Líneas | Qué MUST dice |
|---|---|---|
| `tablas-usuarios-roles-proyectos` | `:40`, `:46`, `:56-61` | "MUST existir las tablas `users`, `projects`, y `project_roles`" + un scenario que exige que `pg_tables` devuelva **exactamente 3 filas** |
| `politicas-rls-por-org-y-proyecto` | `:67`, `:73`, `:92-98` | "MUST habilitarse RLS en `users`, `projects`, y `project_roles`" + política por `project_id`/`org_id` |
| `app-conecta-sin-bypassrls` | `:117` | scenario que consulta `tableowner` de las tres tablas |
| `aislamiento-cross-tenant` | `:155-161` | scenario "JOIN entre users y project_roles no filtra datos de otra org" |

**Esta es la séptima instancia de la clase MUST-colgado del repo, y a diferencia de las anteriores
todavía no ocurrió** — se puede prevenir. Borrar `project_roles` sin un delta
`MODIFIED`/`REMOVED` sobre esos 4 requirements deja un spec que exige tablas que no existen, y el
scenario de "exactamente 3 filas" pasa a ser falso de forma verificable.

**Corrección al ADR-040**: `ADR-040:32` la rotula "(legado, sin consumidores)" y `:111` dice "es
legado sin consumidores. Se retira en el mismo ciclo en vez de renombrarse". La afirmación es
correcta para código de producción y **falsa para specs y tests**. El costo del retiro no es cero:
son 4 requirements a modificar, 6 tests a borrar o reapuntar (dos de ellos CRITICAL de integridad
cross-tenant), y la entidad de dominio + su export. `ADR-040:118-121` **ya anticipa** la obligación
de grepear `openspec/specs/` antes de borrar — esta exploración es el resultado de ese grep, y
confirma que hace falta.

**Recomendación**: los dos tests cross-tenant CRITICAL (`:516`, `:564`) prueban una propiedad de la
**FK compuesta**, no de `project_roles` en particular. Reapuntarlos a `role_grants` —que tiene las
mismas FKs compuestas `(user_id, org_id)` / `(collection_id, org_id)`, `20260824_0003:113-119`—
preserva la cobertura de seguridad en vez de borrarla. Borrarlos sin reemplazo perdería un vector de
integridad que el repo declaró crítico.

---

## Riesgos

1. **`google_drive` es alcanzable y roto hoy** — la UI lo ofrece, el backend lo acepta y la ingesta
   termina en `failed` con un diagnóstico engañoso (habla de bucket/permisos S3). Derivado de
   lectura, no ejecutado.
2. **El retrieval no tiene eje de sensibilidad** — `retrieval_adapter.py:48` filtra solo
   `project_id`. Cualquier regla de acceso por carpeta que se dibuje en la UI y no llegue a esa
   línea es exactamente la "estructura inerte" que ADR-040 y `20260824_0003:22-31` prohíben.
3. **"General" rompe `require()`** — `rbac.py:249-261` es fail-closed incondicional sin `project_id`,
   con guardrail de test. No es un detalle a resolver en apply; es una decisión de diseño.
4. **Retirar `project_roles` deja 4 MUSTs colgados** si no va con delta de spec.
5. **Tres preguntas de producto sin respuesta** bloquean el diseño de Drive: §5.3 (usuario sin
   accesos), §5.4 (fuentes propias), §5.5 (qué valida el link) + detección de cambios y movimiento
   entre sensibilidades, que ni siquiera están planteadas en el requerimiento.
