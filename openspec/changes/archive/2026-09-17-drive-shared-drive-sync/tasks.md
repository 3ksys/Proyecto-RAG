# Tasks: drive-shared-drive-sync

**Carril**: Grande. **Entrega**: `single-pr` con `size:exception` **aceptado y registrado** por el
usuario antes de esta fase. **Modo TDD estricto**: cada unidad lleva su test RED antes del código.
Runner backend: `uv run pytest` desde `apps/backend`. Frontend: `npm run test` desde `apps/frontend`.

> **Nota de tamaño**: el skill `sdd-tasks` fija un techo de 530 palabras. Este documento lo excede a
> propósito. `openspec/config.yaml` §rules.tasks exige agrupar por fase, numeración jerárquica y
> **marcar dependencias explícitamente**; el ciclo cubre 11 archivos de spec, ~60 scenarios y una
> reconciliación de vocabularios que el orquestador pidió escribir acá. La convención del repo gana
> sobre el techo genérico del skill. Deviación declarada, no omitida — mismo criterio que `design.md`.

---

## 0. Reconciliación de vocabularios (Q5) — LEER ANTES DE ESCRIBIR CÓDIGO

`spec` y `design` corrieron en paralelo. Regla de precedencia aplicada: **el `spec` es autoritativo
sobre nombres de estado; el `design` es autoritativo sobre nombres de tabla, columnas y settings.**

Los dos vocabularios **no están en conflicto: están en capas distintas**. El design describe la
máquina de estados interna (`drive_file_state.state`); el spec describe el conjunto cerrado que el
backend publica (`SyncStatus`). La reconciliación es una **proyección explícita**, no un renombre.

### 0.1 Estados de archivo — interno (design) → publicado (spec)

| Concepto | Interno: `drive_file_state.state` | Publicado: `SyncStatus` | Etiqueta accesible (UI) |
|---|---|---|---|
| Visto en el feed/listado, aún sin ingerir | `pending` | `pending` | `pendiente` |
| Ingerido y consultable | `ingested` | `synced` | `sincronizada` |
| Movido entre carpetas, fuera del retrieval | `suspended` | `suspended_by_move` | `suspendida por movimiento` |
| `files.get` → 404 (borrado en Drive, copia cruda conservada) | `removed` | `removed_in_drive` | `eliminada en Drive` |
| `files.get` → 403 | `access_lost` | `access_lost` | `acceso perdido` |
| Ingesta falló | *(sin valor propio — deriva de `sources.status='failed'`)* | `ingestion_error` | `error de ingesta` |
| Fuente que no proviene de Drive | *(sin fila)* | `not_synced` | `no sincronizada` |
| Fuente borrada por un humano | `tombstoned` | *(sin proyección: no hay fila de fuente viva que renderizar)* | — |

**Decisiones de forma tomadas bajo la regla de precedencia** (las tres primeras **aprobadas** por el
orquestador; la cuarta es nueva y queda declarada para que no pase en silencio):

1. Los valores en el cable son **identificadores en inglés snake_case**; el español del spec
   (*"suspendida por movimiento"*) es la **etiqueta accesible de la UI**, no el valor serializado.
   El spec nombra conceptos en prosa, no declara literales de enum.
2. La proyección tiene **precedencia**: `sources.status='failed'` gana sobre `state='ingested'`
   (`ingestion_error` antes que `synced`). Sin esa regla una fuente fallida se publicaría como
   sincronizada.
3. El conjunto cerrado tiene **siete** miembros: `not_synced`, `pending`, `synced`,
   `suspended_by_move`, `removed_in_drive`, `access_lost`, `ingestion_error`. `api-endpoints` dice
   *"como mínimo"* esos cinco y además exige que una fuente no-Drive reporte un valor del mismo
   conjunto cerrado (`not_synced`), nunca `null`; `removed_in_drive` es el sexto por **C1 resuelto**.
   Los tests que hablan de "cinco estados" cubren los cinco que el spec norma textualmente.
4. **Orden completo de precedencia de la proyección** (necesario desde que hay siete valores y una
   fuente puede satisfacer dos condiciones a la vez): `suspended_by_move` / `removed_in_drive` /
   `access_lost` **ganan sobre** `ingestion_error`, que gana sobre `synced` / `pending`. Motivo: los
   tres primeros describen el **estado de gobierno actual** del documento; `failed` describe el
   **último intento de ingesta**, que ya no es la información accionable. Un archivo cuya última
   ingesta falló y que después fue movido se publica como `suspended_by_move`, no como
   `ingestion_error`.

### 0.2 Estados de carpeta

| Concepto | `collections.drive_sync_state` (design) | Spec |
|---|---|---|
| Vinculada y verificada, todavía sin listar | `pendiente` | `pendiente` — **coincide**, sin conflicto |
| Listado inicial en curso | `listando` | el spec no lo nombra; el design lo agrega |
| Listado inicial completo | `activa` | el spec no lo nombra; el design lo agrega |

Mezcla de idiomas **declarada**: el estado de carpeta es español (lo nombra el spec, que es
autoritativo) y el de archivo es inglés (no lo nombra el spec). No se uniforma por decreto.

### 0.3 Tablas, columnas y settings — design autoritativo

- Tablas: `drive_sync_cursor`, `drive_folder_map`, `drive_file_state`.
- Columnas nuevas en `collections`: `drive_id`, `drive_folder_id`, `drive_link_verified_at`,
  `drive_sync_state`.
- Settings: `DRIVE_SYNC_ENABLED`, `DRIVE_SYNC_DATABASE_URL`, `DRIVE_LINK_VALIDATION_ENFORCED`,
  `DRIVE_SYNC_MAX_IN_FLIGHT`, `DRIVE_SYNC_MAX_ANCESTOR_HOPS`, `DRIVE_SYNC_LOCK_RETRIES`.
- **`DRIVE_SYNC_MAX_DISPATCH_PER_RUN` NO existe — NO lo implementes leyendo el diagrama.** Aparece
  **solo** en un comentario del diagrama 2 de `design.md` (`%% N = DRIVE_SYNC_MAX_DISPATCH_PER_RUN`),
  y es un **superviviente de la D16 previa a su propia revisión**: el design la reemplazó en prosa
  (V6, corrección contra sí mismo) y el mermaid quedó sin actualizar. El nombre vigente y la
  semántica vigente son `DRIVE_SYNC_MAX_IN_FLIGHT`, techo sobre la **profundidad de cola en vuelo**.
  Un techo por corrida **no acota nada si las corridas se apilan**, que es justo lo que D16 revisada
  corrige. Queda escrito acá para que nadie reintroduzca el setting viejo leyendo el diagrama.
- El techo por corrida que exige `drive-sync` (*"Cada corrida MUST respetar un techo configurable de
  ítems procesados"*) **se satisface con el techo de cola en vuelo**: `max(0, TECHO − profundidad)`
  nunca supera el techo. El test `test_drive_sync_run_respects_the_configured_item_ceiling` se
  escribe con profundidad de cola = 0, que es el caso donde las dos lecturas coinciden.

### 0.4 Conflictos entre spec y design — dos RESUELTOS, uno REPORTADO

#### C1 — RESUELTO: `removed_in_drive` es el sexto estado publicado

El diagrama 3 del design escribía `sources.status='suspended'` tanto para el 404 como para la
suspensión por movimiento; proyectado a un conjunto cerrado sin estado propio para el 404, un archivo
**borrado en Drive** se habría mostrado como *"suspendida por movimiento"* — **falso**.

**Resolución**: se agrega `removed_in_drive` al conjunto cerrado. Dos motivos, y el segundo es
funcional, no de honestidad:

1. Plegarlo repetiría, **en el mismo ciclo que lo arregla**, el defecto que la separación
   `Estado`/`Sincronización` existe para cerrar: un rótulo que no nombra su dato.
2. **Bajo la política R2 la copia cruda se conserva.** El Admin necesita distinguir *"esto se borró
   en Drive y nosotros conservamos la copia"* de *"alguien lo movió de carpeta"*: son situaciones
   distintas que piden acciones distintas. Con la etiqueta plegada, la primera es **indistinguible**
   de la segunda.

El *"como mínimo"* de `api-endpoints` lo permite explícitamente. Costo: un valor de enum más su
etiqueta de UI. **Test load-bearing**: `test_sync_status_distinguishes_removed_in_drive_from_suspended_by_move` (tarea 3.4).

#### C2 — RESUELTO A FAVOR DEL SPEC: `sources.status` NO recibe `suspended`

El delta de `sources-management` separa `Estado` (= estado de **ingesta**) de `Sincronización`
(= estado de **sync**) precisamente para cerrar el defecto donde un header no nombraba su dato. Meter
un hecho de sync dentro de `sources.status` **reintroduce exactamente ese defecto**.

Y el argumento del design —*"para que el badge no mienta"*— no sobrevive a mirarlo de cerca: cuando
un documento se suspende, **la ingesta sí se completó**. Los chunks se cortaron por una decisión de
nivel sync, no porque la ingesta fallara. `completed` es el valor correcto para la columna de
ingesta; el hecho de la suspensión lo lleva la columna de al lado, que es para lo que se creó.

La suspensión vive en `drive_file_state.state` y se publica por `SyncStatus`.

**Consecuencias prácticas, verificadas:**

- **La tarea 1.12 pierde la ampliación del `CHECK` de `sources.status`.** Con eso el clúster B queda
  destrabado y **no hace falta una segunda migración**.
- **El diagrama 3 de `design.md` queda desactualizado**: escribe `sources.status='suspended'` en la
  rama del 404. La rama correcta deja `sources.status` **intacto en `completed`** y escribe
  `drive_file_state.state='removed'`. Anotado acá porque el diagrama es lo que alguien va a leer.
- **Sin regresión frente al janitor**: `reconcile_orphaned_sources` solo mira
  `('queued','processing')`, así que `completed` es tan inerte para él como lo habría sido un
  `'suspended'` terminal. El motivo por el que el design quería el estado terminal se cumple igual.

#### C3 — REPORTADO (confirmado por el orquestador): dos verificadores citados no existen

`api-endpoints` manda actualizar `test_put_folder_link_links_an_unlinked_folder` y cita
`test_put_folder_link_rejects_an_unknown_sensitivity`. Grep **sin `head`** sobre todo el repo:
aparecen **solo** en markdown de specs (`openspec/specs/api-endpoints/spec.md:1510,1535` y el change
archivado), **en ningún `.py`**. Los tests reales del PUT son **cuatro**, no seis (ver 0.5).

Es una cita colgada de la familia que este repo ya midió al **10% de 1062 citas únicas**. No se
resuelve acá porque tocar un spec vigente excede el alcance declarado del ciclo; queda anotado para
que el archive lo levante.

### 0.5 Superficie real del PUT verificada en código

`apps/backend/tests/integration/test_areas_write_surface.py` — **cuatro** tests, no seis:

| Línea | Test | Acción de este ciclo |
|---|---|---|
| 791 | `test_put_folder_link_creates_link_without_previous_value` | inyectar doble de `DrivePort` accesible |
| 810 | `test_put_folder_link_changes_an_already_linked_folder` | inyectar doble de `DrivePort` accesible |
| 833 | `test_put_folder_link_invalid_sensitivity_returns_422` | doble que **asserta cero llamadas** a Drive |
| 845 | `test_put_folder_link_does_not_call_drive_to_validate_the_link` | **invertir o borrar** — está vivo |

Sin la inyección, los tres primeros quedan **probando el camino viejo y pasando en verde**.

### 0.6 Otras verificaciones contra el brief (todas confirmadas en código)

- **D22 alcanza dos rutas**: `chunk_repository.py:143-156` (`update_source_status`, escribe
  `config->'error'` y nunca lo limpia) **y** `:176-188` (`bump_source_version`, escribe
  `status='processing'` sin tocar `config`). El brief decía `:182-188`; el `execute` empieza en 182,
  la función en 176.
- **`QueuePort.depth()` no existe**: `ports/queue_port.py` expone solo `enqueue` y `get_status`.
- **`pyproject.toml` no se toca**: `boto3` (`:259`), `httpx` (`:271`) y `google` (`:297`) ya están en
  `forbidden_modules` de un contrato cuyos `source_modules` incluyen `mobeats_kb.application` y
  `mobeats_kb.ports`. El import-linter ya cubre la frontera hexagonal.
- **`SyncToggle`** vive en `apps/frontend/components/molecules/SourceTableRow.tsx:113-143`
  (`role="switch"`, `disabled`, `data-testid="sync-toggle"`). Su docstring afirma *"There is no
  sync/resync endpoint anywhere in the backend"* — **sigue siendo cierto** (este ciclo no agrega
  disparo manual), pero deja de ser la razón del `disabled`. El comentario MUST reescribirse: el
  control es indicador de solo lectura porque **la unidad de sync es la carpeta**, no el documento.

### 0.7 Q6 — listado recursivo inicial: **BFS por subcarpetas** (resuelto por el orquestador)

`'<folderId>' in parents` da un solo nivel. Se implementa **BFS nivel por nivel**, con el mismo techo
`DRIVE_SYNC_MAX_ANCESTOR_HOPS` como techo de profundidad. Escala con la cantidad de **carpetas**, no
de archivos, y es correcto en todos los casos. La alternativa —listar la unidad entera y filtrar por
ancestros— es una **optimización** que solo gana si la carpeta vinculada es la mayor parte de la
unidad, y eso no se puede afirmar sin medir. **No se construye en este ciclo**; se deja un comentario
en el punto exacto donde iría.

---

### 0.8 Qué rol escribe `sources` en el despacho (resuelto por el orquestador)

Hueco detectado por `sdd-apply` en el clúster A+B: D20 le da a `mobeats_drive_sync` un SELECT
cross-tenant sobre el cursor, y D14 dice que el despacho hace *"upsert source + state='ingested'"*,
pero **ni el design ni las tareas decían qué rol corre esa escritura**. La migración del clúster B
le otorgó DML **solo sobre las tres tablas `drive_*`**, sin inventar un grant sobre `sources`.

**Decisión: `mobeats_drive_sync` NUNCA escribe `sources`. Las escrituras por tenant van por el rol
de aplicación con `app.current_org_id` seteado.**

Es el *two-role dance* que el propio design ya nombra en `infrastructure/workers/sync_drive.py`,
explicitado: el rol de sync lee el cursor cross-tenant **solo para saber qué organizaciones tienen
trabajo**; después, por cada organización, el rol de aplicación con el GUC puesto hace las
escrituras tenant-scoped.

**Por qué no al revés.** Darle DML sobre `sources` al rol de sync ensancharía el alcance de un rol
**capaz de leer cross-tenant** hasta una tabla de tenant, que es exactamente la dirección contraria
a D20 — cuyo sentido es una policy angosta. Un rol con lectura cross-tenant y escritura sobre datos
de tenant es la combinación que este repo evita en todas las demás rutas.

**Falla ruidosa, no silenciosa**: si alguien implementa el camino equivocado, Postgres devuelve
`permission denied` y el test de integración lo ve. No hay modo de falla callado acá.

## Review Workload Forecast

| Field | Value |
|-------|-------|
| Estimated changed lines | 4.500 – 6.500 (≈14 módulos backend nuevos, 1 migración con 3 tablas + rol + policies, ~60 scenarios de spec, 4 archivos frontend) |
| 400-line budget risk | High |
| Chained PRs recommended | No |
| Suggested split | PR único con `size:exception`; los 7 clústeres son **work units de commit**, no PRs |
| Delivery strategy | single-pr |
| Chain strategy | size-exception |

Decision needed before apply: No
Chained PRs recommended: No
Chain strategy: size-exception
400-line budget risk: High

> **Excepción registrada**: `size:exception` aceptado por el usuario **antes** de esta fase. El
> forecast High **no bloquea** y no se propone partir en PRs encadenados. Los clústeres de abajo son
> la unidad de *commit* y de *batch de apply*, no de PR.

### Suggested Work Units

Cada clúster respeta el piso de ~4 unidades del `CLAUDE.md` (batchear mide 2,14× más barato por
unidad). Orden = orden de dependencia; **A y B pueden correr en paralelo**, el resto es secuencial.

| Unit | Goal | Likely PR | Focused test command | Runtime harness | Rollback boundary |
|------|------|-----------|----------------------|-----------------|-------------------|
| **A** | `DrivePort` + excepciones + adapter WIF/httpx + parseo y resolución del link | PR único | `uv run pytest tests/unit/test_drive_port.py tests/unit/test_drive_adapter.py --no-cov` | `uv run python scripts/drive_read_probe.py -n mobeats-kb-dev` (probe ya verificado en dev el 2026-09-16) | `ports/drive_port.py` + `infrastructure/adapters/drive/` — borrables sin tocar nada existente |
| **B** | Migración: 3 tablas + RLS `FORCE` + policies + FKs compuestas + columnas de `collections` + rol `mobeats_drive_sync`. **`sources.status` NO se toca** (C2) | PR único | `uv run pytest tests/integration/test_drive_sync_rls.py --no-cov` (requiere Docker) | `uv run alembic upgrade head && uv run alembic downgrade -1 && uv run alembic upgrade head` | `alembic downgrade` — aditiva, no destruye contenido ingerido |
| **C** | `PUT .../link` valida antes de persistir + persiste identidad resuelta + encola la inicial + inversión de los 4 tests de 0.5 | PR único | `uv run pytest tests/integration/test_areas_write_surface.py -k put_folder_link --no-cov` | `DRIVE_LINK_VALIDATION_ENFORCED=false` degrada a advertencia sin revertir código | `verify_drive_link.py` + el diff de `areas.py:704-744`; revertir devuelve el PUT sin validación |
| **D** | Motor: drenar/despachar (D15), `QueuePort.depth()` + techo de cola en vuelo (D16), BFS de listado inicial (Q6), ancestros con techo, dedupe por hash (D7) | PR único | `uv run pytest tests/unit/test_sync_drive_corpus.py --no-cov` | `DRIVE_SYNC_MAX_IN_FLIGHT=1` contra la unidad de prueba; medir p95 por documento | `application/use_cases/sync_drive_corpus.py` + `depth()`; el `depth()` es aditivo al port |
| **E** | Máquina de estados: 404/403/indeterminado, suspensión bidireccional, levantado con re-resolución de ancestros, retención R2 | PR único | `uv run pytest tests/unit/test_drive_file_state_machine.py --no-cov` | Consulta semántica antes/durante/después del movimiento en dev | La lógica de transición vive en un módulo propio; revertirlo deja el motor sin suspensión, no roto |
| **F** | Cron + `worker_settings` + las **tres** settings de D25 + **D22** (`config - 'error'` en toda transición no-`failed`, en las **dos** rutas) | PR único | `uv run pytest tests/unit/test_worker_settings.py tests/integration/test_chunk_repository_error_cleanup.py --no-cov` | `DRIVE_SYNC_ENABLED=false` ⇒ cron inerte **y** cero encolado en el PUT | El `cron(...)` nuevo es una línea en `worker_settings.py`; D22 es reversible por separado |
| **G** | Superficie: estado de sync + ruta relativa en `GET /sources`, recorte del primer segmento en `api/schemas/` (D19), `GoogleDriveConfig` += identidad de archivo, `types/api.ts` + `SyncStatus`, celda `Sincronización` como indicador | PR único | `uv run pytest tests/integration/test_sources_list_sync_status.py --no-cov` y `npm run test -- SourceTableRow SourcesTable` | `npm run build` + inspección manual de `/sources` en dev | `api/schemas/sources.py` + los 4 archivos frontend; revertir devuelve el Switch disabled |

---

## Phase 1: Infraestructura (clúster A + B — **paralelizables entre sí**, no comparten archivos)

- [x] 1.1 **(RED)** `tests/unit/test_drive_port.py`: `test_drive_credentials_never_accept_a_service_account_private_key` y `test_drive_credential_failure_is_not_reported_as_missing_content` (spec `drive-connector`). Fallan: no existe el módulo.
- [x] 1.2 **(GREEN)** Crear `src/mobeats_kb/ports/drive_port.py`: `DrivePort` ABC con `resolve_link`, `get_start_page_token`, `list_changes`, `get_file`, `get_parents`, `download`, `export`; excepciones `DriveError`/`DriveNotFound`/`DriveAccessDenied`/`DriveExportTooLarge` **en el mismo módulo** (patrón de `storage_port.StorageError`). La distinción 404/403 vive en el **tipo**, nunca en un flag ni en `str(exc)`.
- [x] 1.3 **(RED)** `test_drive_adapter_always_requests_shared_drive_support`: doble que captura parámetros y exige `supportsAllDrives=true` en listado, metadatos y cambios.
- [x] 1.4 **(GREEN)** Crear `infrastructure/adapters/drive/wif_credentials.py` (D12: `AwsSecurityCredentialsSupplier` con `boto3`, token cacheado, refresco por `google.auth`) portado de `scripts/drive_read_probe.py`. **Scope de solo lectura**; cero material de clave privada en config.
- [x] 1.5 **(GREEN)** Crear `infrastructure/adapters/drive/http_drive_adapter.py` con `httpx` contra la REST API (D11). **Guarda anti-SSRF obligatoria**: el adapter MUST NOT usar la URL del usuario como destino; extrae ids y llama a los hosts **fijos** (`www.googleapis.com`, `sts.googleapis.com`, `iamcredentials.googleapis.com`).
- [x] 1.6 **(RED)** Tests de parseo y accesibilidad: `test_drive_accessibility_check_returns_drive_id_and_folder_id`, `..._rejects_a_well_formed_but_unreadable_link`, `..._rejects_an_unparseable_link_without_network` (el último **sin ninguna llamada de red**).
- [x] 1.7 **(GREEN)** Implementar `resolve_link` (D5): parseo → `folderId` → `files.get(supportsAllDrives, fields=id,driveId,name)` → veredicto con **tres causas distinguibles** (no parseable / 404 / 403) + identidad resuelta.
- [x] 1.8 **(RED)** `test_drive_use_cases_depend_only_on_the_drive_port`: verifica el grafo de imports. **Depende de 0.6**: `pyproject.toml` NO se modifica — el contrato de import-linter ya lo cubre; el test lo fija desde pytest.
- [x] 1.9 **(RED)** `tests/integration/test_drive_sync_rls.py` (Docker arriba, verificado con `docker version`): `test_new_drive_sync_tables_have_rls_enabled_and_forced`, `test_new_drive_sync_tables_fail_closed_without_guc`, `test_rls_drive_file_state_filtered_by_org`, `test_new_drive_sync_foreign_keys_are_composite_with_org_id`.
- [x] 1.10 **(GREEN)** Migración Alembic `<rev>_drive_sync_state.py`, **aditiva**. Tres tablas con `org_id uuid NOT NULL REFERENCES orgs(id)`, `UNIQUE (id, org_id)`, FK compuesta `(collection_id, org_id) REFERENCES collections(id, org_id)`, `ENABLE` **y `FORCE ROW LEVEL SECURITY`**, policy `tenant_isolation_*` con `USING` **y** `WITH CHECK` sobre el GUC, GRANTs a `mobeats_app` (NOBYPASSRLS). Nombres de 0.3.
- [x] 1.11 **(GREEN)** Misma migración: `collections` += `drive_id`, `drive_folder_id`, `drive_link_verified_at`, `drive_sync_state text CHECK (... IN ('pendiente','listando','activa'))`. **Sin backfill de red** (D13): `drive_link IS NOT NULL AND drive_id IS NULL` ≡ *vinculado legacy, no sincronizable*.
- [x] 1.12 **(GREEN)** Misma migración: rol `mobeats_drive_sync` NOBYPASSRLS con **una** policy angosta — `SELECT` cross-tenant **solo** sobre `drive_sync_cursor` (D20). **El `CHECK` de `sources.status` NO se toca** (C2 resuelto a favor del spec): la suspensión es un hecho de sync y vive en `drive_file_state.state`, no en la columna de ingesta. El design pedía agregar `'suspended'`; **no se hace**, y con eso el clúster B no necesita una segunda migración.
- [x] 1.13 **(GREEN)** Verificar `downgrade`: `upgrade → downgrade → upgrade` limpio y sin pérdida de contenido ingerido.
- [x] 1.14 **(GREEN)** Crear `ports/drive_sync_repository_port.py` + `infrastructure/persistence/postgres/drive_sync_repository.py`: cursor, mapa de carpetas, estado por archivo. **Una transacción por org** con `set_config('app.current_org_id', ..., true)` (LOCAL) — patrón del reconciler.

## Phase 2: Implementación (clústeres C, D, E, F — **secuenciales**)

### 2.A Validación del link y encolado inicial (clúster C — depende de 1.7 y 1.11)

- [x] 2.1 **(RED)** `test_put_folder_link_rejects_a_link_the_service_account_cannot_read` y `test_put_folder_link_failure_preserves_the_previous_link`.
- [x] 2.2 **(GREEN)** Crear `application/use_cases/verify_drive_link.py` y cablearlo en `api/routers/areas.py:704-744`. **La llamada a Drive va ANTES del `BEGIN`** (`areas.py:722` hoy abre `async with sm() as session, session.begin()`): una llamada de red dentro de una transacción con locks es el defecto que el diagrama 1 evita. Respuesta de fallo en `application/problem+json`.
- [x] 2.3 **(RED/GREEN)** `test_put_folder_link_persists_the_resolved_drive_and_folder_identity`: persistir `drive_id`/`drive_folder_id`/`drive_link_verified_at` junto con el link.
- [x] 2.4 **INVERTIR o BORRAR** `test_put_folder_link_does_not_call_drive_to_validate_the_link` (`test_areas_write_surface.py:845`). **Dejarlo verde significa que el link sigue sin validarse.** Retirar además el scenario de `openspec/specs/api-endpoints/spec.md:1520-1526`.
- [x] 2.5 Actualizar los **tres** tests restantes de 0.5 (`:791`, `:810`, `:833`) para inyectar un doble de `DrivePort`. El de `:833` MUST assertar **cero llamadas** a Drive (la validación de `sensitivity` ocurre antes). **Sin este punto los tres pasan probando el camino viejo.**
- [x] 2.6 **(RED)** `test_put_folder_link_enqueues_the_initial_sync_on_success`, `..._enqueues_nothing_when_validation_fails`, `test_initial_sync_job_never_sees_the_folder_without_resolved_identity`, `test_put_folder_link_keeps_the_link_when_enqueueing_fails`.
- [x] 2.7 **(GREEN)** Encolar `initial_sync(collection_id)` **después** de confirmar la persistencia y **solo si** `DRIVE_SYNC_ENABLED`. Un fallo del encolado NO revierte el vínculo: deja la carpeta en `pendiente` y el cron la recoge.
- [x] 2.8 **(RED/GREEN)** `test_relinking_the_same_folder_enqueues_again_without_reingesting` y `test_relinking_to_a_different_folder_keeps_the_previously_ingested_content`.
- [x] 2.9 **(RED/GREEN)** `areas-folders-levels`: `test_no_folder_has_a_link_without_resolved_drive_identity`, `test_folders_linked_count_counts_only_verified_links`, `test_unlinking_a_folder_keeps_the_already_ingested_content`.

### 2.B Motor de sync (clúster D — depende de 1.14 y 2.3)

- [x] 2.10 **(RED)** `test_drive_sync_second_run_processes_nothing_when_no_changes` y `test_drive_sync_failed_run_does_not_advance_the_cursor`.
- [x] 2.11 **(GREEN)** Crear `application/use_cases/sync_drive_corpus.py` con las **dos etapas desacopladas de D15**: (1) *drenar* → escribe `pending` en `drive_file_state` y avanza el cursor; (2) *despachar* → encola a lo sumo N. El cursor avanza **solo** sin error irrecuperable.
- [x] 2.12 **(RED)** `ports/queue_port.py`: `test_queue_port_exposes_queue_depth`. Falla — hoy el port solo tiene `enqueue` y `get_status` (verificado en 0.6).
- [x] 2.13 **(GREEN)** Agregar `async def depth(self, queue: str = "default") -> int` a `QueuePort` **e implementarlo en `infrastructure/adapters/queue/arq_adapter.py`**. Se lee de **arq, no de Postgres**: es agnóstico del origen (cuenta también las subidas manuales, que compiten por el mismo worker) y no ensancha ninguna policy cross-tenant.
- [x] 2.14 **(RED)** `test_drive_sync_dispatches_zero_when_the_queue_is_already_at_the_ceiling` (doble de `depth()` devolviendo el techo) y `test_drive_sync_run_respects_the_configured_item_ceiling` — este último **con profundidad de cola = 0**, per 0.3.
- [x] 2.15 **(GREEN)** Techo de D16 **sobre la profundidad de cola en vuelo**, no sobre lo despachado por corrida: `max(0, DRIVE_SYNC_MAX_IN_FLIGHT − profundidad_actual)`. Un techo por corrida **no acota nada si las corridas se apilan** — con `max_jobs = 1` (`worker_settings.py:606`) el tick siguiente agrega más sobre una cola que no drenó, y R5 vuelve por la puerta de atrás.
- [x] 2.16 **(RED/GREEN)** **Invariante de D16**: `test_drive_sync_in_flight_ceiling_stays_below_the_janitor_staleness_window` — lee `DRIVE_SYNC_MAX_IN_FLIGHT` y `reconcile_stale_after_seconds` (`api/settings.py:329`, hoy 7200) y falla si alguien mueve una sola. **El test fija la invariante `N · p95 < 0,5 · reconcile_stale_after_seconds`, NO el valor correcto de N**: el default 20 es **sin medición** y se calibra en 4.6.
- [x] 2.17 **(RED)** `test_drive_sync_ignores_files_outside_any_linked_folder` y `test_drive_sync_attributes_a_nested_file_to_its_linked_ancestor_folder`.
- [x] 2.18 **(GREEN)** Resolución de ancestros con `drive_folder_map` cacheado, techo `DRIVE_SYNC_MAX_ANCESTOR_HOPS` (default 10), cacheo de `parent_folder_id` por salto, e invalidación de descendientes cuando el feed reporta el movimiento de una carpeta.
- [x] 2.19 **(RED)** `test_initial_sync_ingests_content_that_predates_the_link`, `test_initial_sync_does_not_touch_the_corpus_cursor`, `test_drive_initial_sync_lists_subfolders_breadth_first` (Q6).
- [x] 2.20 **(GREEN)** Sincronización inicial como **variante de drenar** (D23), con **BFS por subcarpetas** (Q6): `'<folderId>' in parents` nivel por nivel, techo de profundidad `DRIVE_SYNC_MAX_ANCESTOR_HOPS`. Dejar un comentario en el punto exacto donde iría la optimización de "listar la unidad entera y filtrar por ancestros", **sin construirla**.
- [x] 2.21 **(RED/GREEN)** `test_initial_sync_takes_the_start_page_token_before_listing` (D23): doble que **ordena las llamadas y falla si se invierten**. Listar primero pierde para siempre todo cambio ocurrido durante el listado. `INSERT ... ON CONFLICT DO NOTHING` sobre el cursor, **antes** del listado, y el lock se suelta antes de listar.
- [x] 2.22 **(RED/GREEN)** `test_initial_sync_retries_instead_of_skipping_when_the_corpus_lock_is_held` y `test_initial_sync_leaves_the_folder_pending_after_exhausting_retries`: 5 intentos, backoff exponencial con jitter (~31 s, `DRIVE_SYNC_LOCK_RETRIES`); agotados ⇒ carpeta `pendiente` y **el cron la retoma** (backstop, no error).
- [x] 2.23 **(RED/GREEN)** `test_initial_sync_and_cron_run_produce_a_single_source_for_the_same_file`: concurrencia inicial/cron ⇒ **una sola fuente**.
- [x] 2.24 **(RED/GREEN)** Dedupe por hash (D7): `test_drive_sync_does_not_reingest_when_exported_content_hash_is_unchanged` y `..._reingests_when_exported_content_hash_changes`. **Nunca por `modifiedTime`**.
- [x] 2.25 **(GREEN)** Materialización D14: descargar/exportar, `put_object` bajo `build_raw_storage_key(...)`, encolar `ingest_source`. **`ingest.py` e `IngestDocumentUseCase` NO cambian** — la red de Drive queda *aguas arriba* de las dos delete-fences.
- [x] 2.26 **(RED/GREEN)** Export de nativos (D18): Docs→DOCX, Sheets→XLSX, Slides→PDF; el resto `unsupported`. `test_google_native_file_is_exported_not_downloaded`, `test_unmapped_native_mime_fails_the_source_instead_of_ingesting_empty`. **⚠ R3: ver 4.4 antes de marcar esta unidad como hecha.**
- [x] 2.27 **(RED/GREEN)** `reingestion`: `test_drive_sync_content_change_reingests_the_same_source_id`, `test_drive_rename_updates_the_existing_source_instead_of_creating_one`, `test_drive_sync_reingestion_performs_no_physical_delete`. Correspondencia por **`file_id`**, nunca por nombre.
- [x] 2.28 **(RED/GREEN)** `source-duplicate-detection`: `test_sync_matches_by_file_id_and_skips_name_duplicate_detection`, `test_sync_name_collision_resolves_by_suffix_without_confirmation`, `test_sync_never_overwrites_a_manual_source`. **Sobrescritura prohibida en todos los casos.**
- [x] 2.29 **(RED/GREEN)** `test_manual_source_survives_a_full_drive_sync_run` y `test_manual_upload_still_works_in_a_drive_linked_collection`. El motor opera **solo** sobre filas de origen Drive.

### 2.C Máquina de estados y retención (clúster E — depende de 2.11 y 2.18)

- [x] 2.30 **(RED)** `test_removed_signal_with_403_is_classified_as_access_lost_not_deleted`, `..._with_404_is_classified_as_gone`, `..._with_transient_error_stays_undetermined`.
- [x] 2.31 **(GREEN)** Desambiguación D10: ante `removed` del feed, `files.get` → 404 `removed` / 403 `access_lost` / 5xx-timeout-cuota **indeterminado**. Un indeterminado **NO habilita ninguna acción sobre el contenido**; la decisión se pospone a la corrida siguiente.
- [x] 2.32 **(RED/GREEN)** `test_drive_sync_soft_deletes_chunks_on_404_and_keeps_the_raw_copy` y `test_drive_sync_403_deletes_nothing`. El 403 **no escribe nada**: se assertar la *ausencia* de escritura, no un status.
- [x] 2.32b **(RED/GREEN)** `test_404_writes_removed_state_without_touching_sources_status` (**C2**). La rama del 404 escribe `drive_file_state.state='removed'` + `soft_delete_active_chunks` + `delete_by_term`, y deja `sources.status` **intacto en `completed`**: la ingesta sí se completó, los chunks se cortaron por una decisión de nivel sync. **El diagrama 3 de `design.md` escribe `sources.status='suspended'` acá y está desactualizado** — no seguirlo. Sin regresión frente al janitor: `reconcile_orphaned_sources` solo mira `('queued','processing')`.
- [x] 2.33 **(RED/GREEN)** `test_drive_sync_never_invokes_the_destructive_source_delete`: cero invocaciones del `DELETE` destructivo (`sources.py:1108`) en cualquier combinación de señales. La purga sigue siendo **exclusivamente** acción humana.
- [x] 2.34 **(RED)** `test_drive_sync_suspends_a_document_moved_to_a_more_restrictive_folder`, `..._to_a_less_restrictive_folder`, `test_suspension_by_move_preserves_the_raw_copy`.
- [x] 2.35 **(GREEN)** Suspensión (D9/D17): **cualquier** cambio del `collection_id` atribuido suspende — no solo un cambio de sensibilidad; dos Áreas de la misma sensibilidad son audiencias distintas. Corte por `soft_delete_active_chunks` + `delete_by_term` en OpenSearch (mecanismo existente, cero superficie nueva). **Una suspensión NUNCA muta `sources.collection_id`** (sería M2, fuera de alcance) **ni `sources.status`** (C2): escribe `drive_file_state.state='suspended'` y nada más en la fila de la fuente.
- [x] 2.36 **(RED/GREEN)** `test_losing_folder_attribution_suspends_an_already_ingested_file`: un archivo **ya `ingested`** que pierde su atribución **suspende**; la regla de "se ignora" vale **solo** para archivos nunca trackeados.
- [x] 2.37 **(RED)** `test_suspension_lift_re_resolves_ancestors_against_the_api_not_the_cache`: `drive_folder_map` sembrado con una entrada **rancia** que apunta a la sensibilidad equivocada.
- [x] 2.38 **(GREEN)** Levantado (D26) como **reingesta por el camino existente**, nunca como undelete: la fila vuelve a `pending` y se despacha normal. Re-resolver la cadena de ancestros **contra la API en esa misma corrida** es **precondición del auto-levantado**, no un extra — es la única forma de sobre-exponer que existe.
- [x] 2.39 **(RED/GREEN)** `test_tombstoned_file_is_not_resurrected_by_the_feed`: una fuente borrada por un humano no vuelve con el siguiente evento del feed.

### 2.D Cron, settings y limpieza de diagnóstico (clúster F — depende de 2.15)

- [x] 2.40 **(RED)** `test_worker_settings_registers_the_drive_sync_cron`, `test_drive_sync_cron_is_a_noop_when_disabled`, `test_drive_sync_cron_skips_when_another_run_holds_the_corpus_lock`, `test_drive_sync_cron_exception_does_not_crash_the_worker`.
- [x] 2.41 **(GREEN)** Crear `infrastructure/workers/sync_drive.py` (entry point + two-role dance del reconciler) y registrar el segundo `cron(..., unique=True)` en `worker_settings.py:625-634`.
- [x] 2.42 **(GREEN)** Concurrencia D21: `SELECT ... FOR UPDATE` sobre la fila del cursor, con `lock_timeout`. **El lock cubre SOLO la etapa de drenar**; el despacho (descargas, exports, `put_object` — minutos) NO lo toma, o la ventana de espera de D24 pasaría de segundos a minutos.
- [x] 2.43 **(RED)** `test_disabled_sync_flag_also_disables_the_enqueue_on_link`: con el sync apagado, el `PUT` **sigue validando y persistiendo** y la carpeta queda `pendiente`, y se encolan **cero** jobs.
- [x] 2.44 **(GREEN)** **Tres settings separadas** en `api/settings.py` (D25), una por propósito: `DRIVE_SYNC_ENABLED` (**política** — gatea el cron **y** el encolado del `PUT`), `DRIVE_SYNC_DATABASE_URL` (**capacidad** — sin él el cron se auto-deshabilita), `DRIVE_LINK_VALIDATION_ENFORCED` (degrada la validación a advertencia). Más `wif_*`, `DRIVE_SYNC_MAX_IN_FLIGHT`, `DRIVE_SYNC_MAX_ANCESTOR_HOPS`, `DRIVE_SYNC_LOCK_RETRIES`. **Usar la ausencia del DSN como palanca era medio flag**: el `PUT` encola por `ArqQueueAdapter` (Redis, `arq_adapter.py:35`) y no consulta ningún DSN de Postgres.
- [x] 2.45 **(RED)** `test_update_source_status_clears_the_stale_error_on_recovery` y `test_bump_source_version_clears_the_stale_error`. **Assert sobre el jsonb, no sobre el status**: tras `failed → completed` la clave `error` **ya no está**.
- [x] 2.46 **(GREEN)** **D22, las DOS rutas** (verificado en 0.6): `chunk_repository.py:143-156` (`update_source_status`) **y** `:176-188` (`bump_source_version`). Limpiar `config - 'error'` en **toda** transición a un status distinto de `failed`, no solo en `'completed'` — si no, una reingesta en vuelo (`processing`) sigue mostrando el error de la corrida anterior.

## Phase 3: Superficie de API y UI (clúster G — depende de 2.11 y 2.35)

- [x] 3.1 **(RED)** `test_google_drive_config_accepts_file_identity` y `test_sync_created_source_config_carries_file_identity`.
- [x] 3.2 **(GREEN)** `api/schemas/source_config.py:37-46`: `GoogleDriveConfig` += `file_id: str | None`, `drive_id: str | None`, `relative_path: str | None`. **`folder_id` sigue requerido** (el alta manual ya lo pide y no se rompe); los tres nuevos son opcionales en el schema pero **toda fuente creada por el sync los trae poblados**.
- [x] 3.3 **(RED)** `test_list_sources_reports_a_closed_set_sync_status_for_every_source` y `test_list_sources_never_leaks_drive_diagnostics_or_credential_config`.
- [x] 3.4 **(GREEN)** `GET /collections/{id}/sources` publica el `SyncStatus` de **0.1** — **siete valores**: `not_synced`, `pending`, `synced`, `suspended_by_move`, `removed_in_drive`, `access_lost`, `ingestion_error` — más la ruta relativa. Proyección con el orden de precedencia completo de 0.1 nota 4. La respuesta **MUST NOT** incluir diagnóstico crudo de Drive, identificadores de credencial ni configuración de la service account.
- [x] 3.4b **(RED/GREEN)** `test_sync_status_distinguishes_removed_in_drive_from_suspended_by_move` (**C1, load-bearing**): un archivo con `files.get` → 404 publica `removed_in_drive` y uno movido de carpeta publica `suspended_by_move`; **nunca el mismo valor**. Bajo R2 la copia cruda se conserva en los dos casos, y son situaciones que piden acciones distintas del Admin.
- [x] 3.4c **(RED/GREEN)** `test_sync_status_projection_prefers_the_governance_state_over_a_stale_ingestion_failure`: una fuente con `sources.status='failed'` que después fue movida publica `suspended_by_move`, no `ingestion_error` (0.1 nota 4).
- [x] 3.5 **(RED/GREEN)** `test_openapi_exposes_no_manual_sync_trigger_endpoint`: **no se agrega ningún endpoint de disparo manual** (decisión del usuario).
- [x] 3.6 **(RED)** `test_drive_sync_stores_the_full_relative_path_including_the_first_segment` (backend) y `test_relative_path_response_strips_the_sensitivity_first_segment` (serializador).
- [x] 3.7 **(GREEN)** **D19: el recorte vive en `api/schemas/sources.py`, NO en el frontend.** Si se recorta en el cliente, el segmento clasificado **igual viaja en el JSON** y no recorta nada donde importa. El valor almacenado en `drive_file_state.relative_path` queda **completo**.
- [x] 3.8 **(RED)** Vitest: `test_sincronizacion_cell_shows_the_state_and_exposes_no_interactive_control`, `test_sincronizacion_cell_renders_a_distinct_accessible_label_per_state` (**los siete valores**, una fila por valor — el test es per-state, así que escala sin renombrarse), `test_sync_state_refreshes_by_query_invalidation_not_by_mutation_callback`. Etiqueta de `removed_in_drive`: **`eliminada en Drive`**, distinta de `suspendida por movimiento`.
- [x] 3.9 **(GREEN)** `components/molecules/SourceTableRow.tsx:113-143`: reemplazar `SyncToggle` por un **indicador de solo lectura** (sin `switch`, sin `button`, sin `checkbox`). El estado se lee **del servidor** por invalidación de query o polling; **nunca** de un `onSuccess` de mutación (sobrevive al desmontaje — ya costó un CRITICAL en este repo) ni por navegar a la misma URL.
- [x] 3.10 **RENOMBRAR** `test_source_table_row_estado_cell_holds_the_status_chip_and_sincronizacion_cell_holds_the_switch` (`SourceTableRow.test.tsx:121`). **Al dejar de haber Switch, el nombre del test es lo que miente primero.**
- [x] 3.11 **(GREEN)** Reescribir el docstring de `SyncToggle` y los de `SourcesTable.tsx`/`SourceTableRow.tsx`: la desviación respecto de Figma es **deliberada y ahora mayor** (frame de 5 columnas, tabla de 7 u 8), y el motivo del control no accionable es que **la unidad de sync es la carpeta**, no el documento (per 0.6).
- [x] 3.12 **(GREEN)** `types/api.ts`: `GoogleDriveConfig` += `file_id?`, `drive_id?`, `relative_path?` y `SyncStatus` como **union literal de los siete valores** de 0.1. **`SyncStatus` MUST NOT ser `string`** — un `string` no obliga a la UI a contemplar todos los casos, que es exactamente lo que haría falta para que `removed_in_drive` no termine renderizado como otra cosa. Test: `test_sync_status_type_rejects_a_value_outside_the_closed_set`.
- [x] 3.13 **(GREEN)** Actualizar el comentario de `Sincronización` en `orden-de-columna-solo-donde-ordenar-significa-algo`: sin control de orden **por decisión de alcance, no por falta de campo**. `test_sources_table_exposes_no_sort_control_on_project_sync_or_actions` sigue verde.
- [x] 3.14 **(RED/GREEN)** `ingestion-pipeline`: `test_ingest_pipeline_downloads_and_ingests_a_google_drive_source`, `..._never_completes_a_google_drive_source_without_calling_drive`, `..._drive_fetch_failure_writes_no_empty_raw_or_chunks`, `..._distinguishes_drive_credential_failure_from_missing_file`. **Depende de 2.25** — el camino real lo provee el sync aguas arriba (D14), no una rama nueva dentro de `ingest.py`.

## Phase 4: Testing transversal, gates y calibración

- [x] 4.1 **(Integración, Docker arriba)** `test_drive_sync_status_is_readable_from_the_backend_after_the_client_disconnects` y `test_drive_sync_status_distinguishes_the_five_normed_states` — **el nombre se conserva**: verifica los cinco estados que el spec norma textualmente. Los dos agregados (`not_synced`, `removed_in_drive`) los cubren 3.4 y 3.4b, así que ningún nombre de test miente.
- [x] 4.2 **(Integración)** Levantado en **ambas direcciones** (`P→C→P` y `C→P→C`) con consulta semántica en los **tres** momentos: los chunks vuelven al retrieval con la sensibilidad de la carpeta real.
- [x] 4.3 **(Integración)** `put_folder_link` con link inaccesible **no deja la fila vinculada** — `pytest-httpx` contra el host de Drive.
- [x] 4.4 **⚠ R3 — `files.export` SIN EVIDENCIA REAL.** La unidad de prueba de Tekiio **no tenía nativos de Google**. Los scenarios de 2.26 se entregan contra un **doble de contrato** y esta unidad queda **rotulada como NO EJERCITADA contra la API real** hasta que Tekiio suba un Google Doc. **NO marcar 2.26 como hecha con un test de doble como si fuera evidencia de integración.** Escribir el rótulo en el spec de `drive-connector` y en el reporte de verify.
- [x] 4.5 **(Mutación, AL FINAL, contra el código que se embarca)** Obligatoria en la guarda 403/404 (2.31) y en la decisión de suspender (2.35) — son **fronteras de seguridad**. Backup re-tomado **inmediatamente antes** de cada ronda y verificado por hash las dos veces; revertir con `cp`, **nunca** `git checkout --`.
- [x] 4.6 **Calibración de `DRIVE_SYNC_MAX_IN_FLIGHT`.** El default **20 es sin medición**. Primera corrida contra la unidad de prueba con el techo bajo, midiendo el tiempo por documento; recalcular contra la invariante de 2.16 y registrar el p95 medido. **Declarar el número medido, no estimarlo.** **RESUELTO EN LA FASE 4: NO SE MIDIÓ, y el 20 sigue sin medición.** El número que hace falta es el p95 de la cadena completa —bajada real de Drive, parseo, chunking y embedding—, y ahí el costo lo domina el embedding, no el sync; medirlo exige la unidad de prueba con un corpus representativo y un servicio de embeddings real, y ninguno de los dos existió. Medirlo contra `FakeDrive` habría dado un número que no describe nada. Lo único fijado sigue siendo la invariante contra `reconcile_stale_after_seconds`, sobre un p95 **supuesto** de 60 s con margen 2×.
- [x] 4.7 **Suite completa UNA vez**, no negociable: `docker version` primero (nunca puertos), backend partido por lista ordenada de archivos (no entra en una llamada de 10 min), `--no-cov` en local. **Leer `${PIPESTATUS[0]}`** o redirigir a archivo — pipear le roba el exit code al runner. Frontend **en background** (con coverage tarda ~15 min) y **nunca concurrente** con la del backend.
- [x] 4.8 Gates estáticos completos: `ruff check`, `ruff format --check`, mypy, `lint-imports`, `task ci:validate`. **Verificar que ningún `# type: ignore` quedó desplazado** por el formateo. Guards transversales del set dirigido: `token-ledger`, `text-field`, contraste, `no-light-mode`, `no-viewport-height-in-app-shell-pages`.

## Phase 5: Cierre documental y MUSTs colgados

- [x] 5.1 Retirar del encabezado de `openspec/specs/areas-folders-levels/spec.md:6-8` las **cuatro** exclusiones ("adapter de Drive, validación del link de UC-A2, detección de cambios, ruta relativa §7.1") y reemplazarlas por un puntero a `drive-connector`, `drive-sync` y `put-carpetas-vincula-o-cambia-el-link-de-drive`. **Conservar** la frase *"Las 3 carpetas se crean sin vincular"*: sigue siendo verdadera.
- [x] 5.2 Grep **sin `head`** de cada nombre de test citado en los 11 deltas contra el código. Un grep truncado se ve **exactamente igual** que uno completo; contar con `| wc -l` antes de mirar la lista. Correr el barrido **después** de las ediciones, no antes.
- [x] 5.3 Re-grepear las citas por **número de línea** de todo archivo al que se le insertó un bloque: agregar un comentario corre las líneas de abajo e invalida en silencio toda cita posterior. Preferir citar por **nombre de símbolo**. Afecta especialmente `test_areas_write_surface.py` (2.4 y 2.5 mueven líneas) y `chunk_repository.py` (2.46).
- [x] 5.4 Documentar en el runbook (`docs/setup/service-account-drive-unidad-compartida.md`) las tres settings de D25 y el orden de magnitud declarado: con el techo en 20 y el cron cada 15 min el piso es ~80 documentos/hora **si el worker drena**; el limitante real es `max_jobs = 1`. **Una carpeta de cientos de documentos tarda horas, y eso es correcto, no un cuelgue.**
- [x] 5.5 Dejar anotado en el spec de `drive-sync` el estado de **R9**: R2 asume que **no existe** obligación de eliminación a pedido de Tekiio — pregunta abierta en §8.1 del documento de solicitud. **Si responden que existe, R2 deja de ser válida** y la política MUST revisarse antes de producción.
- [x] 5.6 Verificar `git diff --stat` con conteo **proporcional** al cambio en cada archivo tocado: este repo mezcla finales de línea **por archivo** y una herramienta que no preserva el EOL convierte el archivo entero y deja el diff irrevisable.
- [x] 5.7 ~~**Corregir las dos derivas de `design.md`**~~ **HECHO por el orquestador antes del clúster C**, y **eran TRES, no dos**. La deriva C2 vivía en `:97` (prosa del modelo de datos: *"el `CHECK` … se amplía con `'suspended'`"*), `:273` (diagrama 3) y `:399` (tabla de cambios de archivos: *"… + `CHECK` de `sources.status`"*). Esta tarea nombraba solo el diagrama, así que corregirla como estaba escrita habría dejado **dos instrucciones vivas** para ampliar el `CHECK`. La tercera se escapa a un grep por `suspended` porque `:399` **no contiene esa palabra** — lo encontró `sdd-apply` barriendo por `CHECK`. C4 sí era de ocurrencia única (`:245`), verificado. Barrido posterior: cero instrucciones vivas. *(Texto original abajo, para trazabilidad.)*
  > (a) el comentario `%% N = DRIVE_SYNC_MAX_DISPATCH_PER_RUN` que este documento detectó, para que nadie las implemente leyendo los diagramas: (a) el comentario `%% N = DRIVE_SYNC_MAX_DISPATCH_PER_RUN` del diagrama 2 → `DRIVE_SYNC_MAX_IN_FLIGHT` (C4); (b) la rama 404 del diagrama 3 escribe `sources.status='suspended'` → debe dejar `sources.status` intacto y escribir solo `drive_file_state.state='removed'` (C2). **Los dos son prosa del design refutada por una decisión posterior del propio design o del orquestador**, no errores de transcripción.
- [x] 5.9 **Cablear las settings de Drive en el chart de Helm** — hueco detectado por `sdd-apply` en el clúster A+B: **ninguna de las 82 unidades tocaba `charts/mobeats-kb/`**, y 2.44 se detiene en `api/settings.py`. Hoy el hueco está cubierto **solo negativamente** (un test barre `worker-deployment.yaml` + `secrets.yaml` y falla si aparece material de clave de Drive). Sin la mitad positiva, **el sync es inconfigurable con todos los tests en verde** — el peor modo de falla posible. Agregar a `configmaps.yaml` las settings no secretas de D25 (`DRIVE_SYNC_ENABLED`, `DRIVE_SYNC_MAX_IN_FLIGHT`, `DRIVE_SYNC_MAX_ANCESTOR_HOPS`, `DRIVE_SYNC_LOCK_RETRIES`, `DRIVE_LINK_VALIDATION_ENFORCED`, `wif_*`) y `DRIVE_SYNC_DATABASE_URL` por External Secrets como los demás DSN. **Recordar que la credencial de Drive NO es una clave**: la federación no monta ningún secreto nuevo, que es justamente lo que el test negativo protege. **Va en la FASE 5, no en el clúster F** *(corregido: la versión previa de esta tarea decía "clúster F, junto con 2.44" y contradecía el brief que el orquestador le dio a F; el agente de F lo reportó en vez de elegir en silencio).*

**Y el alcance CRECIÓ respecto de lo que esta tarea decía**: `RECONCILER_DATABASE_URL` **tampoco está en el chart** — verificado, `grep -rn "reconciler" charts/` no devuelve nada. Eso **no es un bug**: `api/settings.py:300` lo deja vacío a propósito porque el rol nace `NOLOGIN` y el cron sale con `{"status": "disabled"}` en vez de fallar. Pero significa que **no existe ningún patrón de DSN de cron en el chart que se pueda copiar**: 5.9 tiene que **crearlo**, no replicarlo.

Consecuencia concreta y ya conocida: hoy un deploy de este chart produce un worker cuyo cron de Drive **se auto-deshabilita en cada tick con la suite en verde**. Es una falla silenciosa que ya sabemos que va a ocurrir, no una hipótesis.
- [x] 5.8 Registrar en el delta de `sources-management` que `getStatusConfig` (`components/molecules/SourceList`) **no necesita ninguna entrada nueva**: al no agregarse `'suspended'` a `sources.status` (C2), el chip de `Estado` conserva su conjunto de valores actual. Es una simplificación que cae de C2 y conviene que quede escrita para que no se redescubra como omisión.

---

## Fuera de alcance (no crear unidades para esto)

| Ítem | Por qué |
|---|---|
| Endpoint de disparo manual de sync | Decisión del usuario. `test_openapi_exposes_no_manual_sync_trigger_endpoint` lo fija. |
| Reclasificación automática M2 | La suspensión **nunca** muta `sources.collection_id`. |
| Purga automática de la copia cruda en S3 | Política R2 (D8). |
| Control accionable en la celda `Sincronización` | Es **indicador de solo lectura** (R8 resuelto). |
| Optimización "listar la unidad entera y filtrar por ancestros" | Q6: solo gana si la carpeta vinculada es la mayor parte de la unidad, y eso no se puede afirmar sin medir. |
| Webhooks push (`changes.watch`), PPTX/OCR, DWD/OAuth por usuario | Fuera de alcance por proposal. |
| `pyproject.toml` | Sin cambios — verificado en 0.6. |
