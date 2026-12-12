# Diseño: Inventario de documentos por cliente

Carril **Grande** (migración + RLS). Insumo de la fase spec. Las 4 decisiones de producto de
`proposal.md` no se reabren.

## Enfoque técnico

Dos mitades desacopladas por la base de datos:

1. **Escritura (worker):** un job arq `extract_source_clients` atribuye clientes a una fuente con
   `fast_llm` (tool call forzada) y una **guarda determinística** que exige evidencia verificable.
   Lo encola, best-effort, el éxito de `ingest_source`; el backfill lo ejecuta un comando de ops.
2. **Lectura (grafo):** el intent nuevo `inventory` sale de la barrera del reranker hacia un nodo
   `client_inventory` que lee SQL (bajo RLS, conexión de T1) **solo** sobre fuentes vivas dentro de
   `state["collection_ids"]`, y produce una respuesta markdown determinística.
3. **Descarga (enmienda 2026-12-11):** `GET /sources/{source_id}/download` entrega el original
   del bucket raw por streaming. Autoriza con los permisos vigentes del usuario y responde un
   404 idéntico ante cualquier denegación. Cada ítem del inventario enlaza ahí mediante un token
   `#kb-source/<id>` que el chat intercepta.

## Decisiones de arquitectura (ADR)

| # | Tema | Opciones | Decisión y por qué |
|---|---|---|---|
| D1 | Punto de ruteo | A: barrera del reranker (precedente `aggregate_guard`). B: arista condicional desde el analyzer | **A.** El MUST de `rag-graph` (spec :288-293, :410-414) existe porque en primera pregunta `semantic_retrieval` arranca desde `START` en paralelo al analyzer (BSP): no se puede cancelar, así que B **no ahorra el embedding ni pgvector**; solo ahorraría BM25 + RRF. Medido en dev (Engram #3292, n=12): `lexical_search` P50 113 ms / P95 1,5 s (frío); RRF sin I/O. En seguimientos B ahorraría ~max(embed 219, BM25 113) ≈ 0,2 s P50. B además reintroduce un segundo punto de ruteo (lo que `query-latency-baseline` eliminó) y deja la barrera del reranker sin disparar en esa rama. Costo aceptado: +0,1–0,2 s P50 sobre una respuesta sin generador (~1,2 s total vs ~4,8 s P50 de `/query/stream`). Reabrir solo si el P95 medido del intent molesta. |
| D2 | Clasificación | LLM solo / reglas solo / LLM + guarda | **LLM + guarda.** El analyzer agrega `inventory` al enum y un campo `client_mention` (≤100 chars). Definición en el prompt: *el usuario pide QUÉ documentos existen (un listado), de clientes en general o de un cliente/proyecto de cliente nombrado; no pregunta por su contenido*. Desempate obligatorio: en duda → `query` (mismo criterio que `aggregate`). Existencia por **tema** ("¿tenemos algo sobre conciliación bancaria?") es `query`. `client_mention` pasa la misma guarda que `search_terms`: cada token debe estar en el texto recuperado (la reescritura en seguimientos). |
| D3 | Kill switch | `Settings` (como `aggregate_guard_enabled`) / `QueryTuning` | **`QueryTuning.inventory_enabled`** (env `INVENTORY_INTENT_ENABLED`, default `true`). Es la costura documentada para tunables del turno, por org y resuelta una vez (D7 de `query_tuning_port.py`); `aggregate_guard_enabled` es anterior a ella. Apagado: el *mapeo* de la arista envía `client_inventory` → `generator` (comportamiento de hoy, idéntico patrón D6). `validate_test_case` lo pasa en `false`. |
| D4 | Filtro por cliente | LLM resuelve el cliente / match determinístico | **Determinístico.** `normalize_client_name` (dominio, puro): NFKC → casefold → quitar diacríticos → `&→y` → no alfanumérico a espacio → `hnos→hermanos`, `cia→compania` → quitar sufijos societarios finales (`s a`, `sa`, `s a u`, `srl`, `s r l`, `sas`, `ltda`, `inc`, `llc`, `corp`, `ltd`). Coincide si la mención normalizada es subsecuencia contigua de tokens de un alias, o al revés ("lopez" ↔ "lopez hermanos"). Varias coincidencias → se listan todas. El match corre **solo** contra `source_clients.mention` de vínculos de fuentes vivas y autorizadas (procedencia por fuente), nunca contra `client_aliases`. |
| D5 | Esquema | columnas en `sources` / tablas nuevas | **4 tablas nuevas** (ninguna existente cambia): `clients`, `client_aliases`, `source_clients`, `client_extractions`. FKs compuestas `(x, org_id)`, `ENABLE`+`FORCE` RLS, policy `tenant_isolation_*` con `NULLIF(current_setting('app.current_org_id', true), '')::uuid`, `GRANT` DML a `mobeats_app`. Ver Interfaces. |
| D6 | Disparo de la extracción | en la transacción de ingesta / job posterior / cron cross-tenant | **Job posterior, encolado best-effort** tras `ingest_source OK` (`infrastructure/workers/ingest.py`, después del log de éxito; `try/except Exception` → warning). La ingesta no puede fallar por esto: el encolado ocurre después del commit y no propaga. Un cron cross-tenant se descarta: `orgs` tiene RLS y exigiría un rol nuevo `BYPASS`-like (precedente: reconciler, que sigue inerte en dev). |
| D7 | Carrera con borrado / re-sync | verificar al inicio / verificar al escribir | **Valla al escribir.** Tx R (lee nombre, `version`, `relative_path`, primeros chunks vivos) → cierra conexión → LLM → Tx W: `SELECT version, deleted_at FROM sources WHERE id=:id FOR SHARE` (choca con el `UPDATE` del soft-delete y con `bump_source_version`); si borrada o `version` ≠ la leída en R → **no escribe nada**. Si sigue viva: `DELETE` + `INSERT` de `source_clients` de esa fuente y upsert de `client_extractions` a `done` con la versión, atómico. Además, toda lectura une con `sources.deleted_at IS NULL`. |
| D8 | Entrada al LLM | documento completo / primeros N chunks | `sources.name` + `drive_file_state.relative_path` completo (incluye el segmento de sensibilidad: el LLM lo ve, el usuario nunca) + **primeros 4 chunks** vivos de la versión vigente (chunk = 300 tokens bge, ≤2048 chars; tope duro 8000 chars). Catálogo acotado: solo clientes cuyo alias normalizado aparece como subsecuencia de tokens en la entrada normalizada, **máx. 50** (independiente del tamaño del catálogo). ≈3,5k tokens in / ~150 out por fuente. |
| D9 | Guarda de atribución | confiar en el LLM / guarda determinística | **Guarda** (mismo espíritu que `_lexical_query`: el LLM puede quitar, nunca agregar). Por ítem `{mention, evidence, location, catalog_client_id?}`: (1) `evidence` normalizada ⊂ entrada normalizada; (2) `mention` normalizada ⊂ `evidence` normalizada; (3) rechazo por denylist (`tekiio`, `oracle`, `netsuite`, `oracle netsuite`, `mobeats`) y por placeholder (`[`, `<`, `{`, `xxx`, mención == `cliente`); (4) `catalog_client_id` fuera de los candidatos enviados → se ignora. Sin ítems válidos → `done` con 0 vínculos. |
| D10 | Consolidación de alias | pasada periódica / al extraer | **Al extraer, determinístico primero:** mención normalizada == alias existente → ese cliente, sin decisión del LLM. Si no, `catalog_client_id` válido → alias nuevo para ese cliente. Si no → cliente nuevo (canónico = mención tal como aparece). `UNIQUE (org_id, alias_normalized)` + `ON CONFLICT DO NOTHING` y relectura. **Sin pasada periódica** en este cambio (curaduría excluida); duplicados residuales se reportan en la medición. |
| D11 | Reintentos | — | `LLMUnavailableError` (throttling/timeout) → `arq.Retry` con defer exponencial (patrón `_embedding_throttled_retry_defer_s`) hasta `max_tries=4`; último intento → `failed` con `last_error_code='llm_unavailable'`. `LLMResponseError` → `failed` `llm_response`. Kill switch del job: `CLIENT_EXTRACTION_ENABLED` (Settings del worker; apagado = no encola y el job es no-op). |
| D12 | Backfill | 3050 jobs en arq / comando que ejecuta directo | **Comando de ops que ejecuta en su proceso** (`python -m mobeats_kb.infrastructure.ops.backfill_client_catalog --org-id <uuid> [--collection-id] [--limit] [--max-rpm 20] [--include-failed] [--dry-run]`), mismo use case que el job, rol `mobeats_app` + GUC por transacción (precedente `reenqueue_failed_sources`). Encolar 3050 jobs con `max_jobs=1` dejaría la ingesta ~2 h detrás. Reanudable por construcción: elige fuentes vivas sin fila `done` en su versión vigente. Throttling propio (`--max-rpm`) + backoff ante `LLMUnavailableError`: comparte cuota de `fast_llm` con `/query`. |
| D13 | Contrato de respuesta | payload estructurado / markdown determinístico | **Markdown en `answer`.** Fluye sin cambios por `/query`, `final` de `/query/stream`, persistencia e historial. Estructurado exigiría columna en `conversation_messages` (tabla caliente), protocolo SSE nuevo y componente nuevo. `sources=[]` (no hay fragmentos: sin pill ni panel), `confidence=None` (evita el aviso "Sin contexto de fuentes", que exige `0`), `usage=None`. Camino de stream: solo `Completed` → `final`, igual que `aggregate_decline`; T1 dura hasta el fin del grafo (solo SQL). |
| D14 | Destino del enlace (**enmendado 2026-12-11**) | Drive / endpoint de descarga propio / sin enlace | **Endpoint de descarga autenticado** (D16–D21). Drive queda invalidado: los usuarios del RAG no tienen ACL en las carpetas (solo la cuenta de servicio del sync), así que `open?id=` daría 403 a todos. No existía contrato a reutilizar: el panel y los chips NO son enlaces a propósito (`SourceGroupList.tsx:24`, `MessageBubble.tsx:10`). El markdown persiste un **token interno** `[nombre](#kb-source/<source_id>)`, no una URL de API: el frontend lo traduce al endpoint, así la ruta del API puede cambiar sin romper respuestas ya persistidas, y sin el interceptor el `href` es un fragmento inerte. Todo ítem listado lleva enlace: una fuente solo llega al inventario si se ingirió, y la ingesta descarga el objeto crudo antes de parsear (`ingest_document.py:256`). |
| D16 | Forma y autorización de la descarga | `GET /collections/{cid}/sources/{sid}/download` con `require()` / `GET /sources/{sid}/download` con chequeo en el handler | **`GET /sources/{source_id}/download`** con una dependencia nueva `require_content_reader()` (devuelve `claims` + `profile.collection_ids` resueltos de Postgres por request, ADR-038; guarda de `sub` vacío). La variante con `collection_id` en la ruta responde **403** si la colección no está concedida (`require()`) y **404** si la fuente no existe: eso distingue ambos casos y además congela el `collection_id` en la respuesta persistida. En el handler, una transacción con GUC lee la fila (RLS por org) y exige `deleted_at IS NULL` **y** `collection_id ∈ profile.collection_ids`. Hay un **404 idéntico** (status y cuerpo) para: id que no parsea como UUID (mismo criterio que `delete_source`), fuente inexistente, de otra org, borrada, de colección no concedida, o sin objeto crudo. Es la convención de `conversations` ("no existe" e "inaccesible" no se distinguen). El guardrail `test_require_dependency.py` suma la factory nueva. |
| D17 | ¿Scope de la conversación o permisos completos? | scope seleccionado del turno / permisos vigentes del usuario | **Permisos vigentes completos** (`profile.collection_ids`). Es la decisión de producto ("cualquier fuente que esté autorizado a ver"). El scope seleccionado filtra la recuperación por relevancia y no es una frontera de autorización. Además, el enlace solo nace para fuentes del scope del turno, que es un subconjunto de los permisos. Se re-chequea **en cada clic**: un permiso revocado da 404 aunque el enlace siga en una respuesta vieja. Quien recibe una conversación compartida descarga con **sus propios** permisos. |
| D18 | Entrega | redirect a URL prefirmada / stream a través del API | **Stream a través del API.** Una URL prefirmada es una capacidad al portador: queda en el historial del navegador, en logs y en `Referer`, y cualquiera que la tenga puede descargar durante su vida útil. La auditoría solo vería la emisión, no la descarga. En local el endpoint de MinIO (`http://mobeats-kb-minio:9000`) no es alcanzable desde el navegador. Además, `fetch` siguiendo un redirect a S3 necesitaría CORS en el bucket (hoy con `block_public_*`, `infra/terraform/modules/data/s3.tf:17`). Costo aceptado: ancho de banda del pod API. Queda acotado porque todo objeto crudo pasó el techo de ingesta (`upload_max_bytes` = 25 MiB y menores por formato) y porque se hace streaming por bloques de 64 KiB, nunca `get_object` a memoria (el pod tiene límite de 1Gi). `StoragePort` suma `open_object(bucket, key) -> StoredObject(chunks: AsyncIterator[bytes], content_length)` y `StoredObject.close()` (idempotente; libera el cuerpo aunque `chunks` no se haya iterado, que es justo el caso que un cierre ligado al generador filtraría; el consumidor MUST llamarlo en su `finally`). **Errores de storage tras autorizar:** `StorageKeyNotFoundError` al abrir sigue siendo el mismo 404; `StorageUnavailableError` al abrir es un **503 problem+json genérico** (sin clave, bucket ni causa, con CORS; span `outcome=storage_unavailable`; sin línea de auditoría) — se levanta desde la ruta como `HTTPException(503)` y se enmascara con la lista blanca de `_http_exception_handler`, no con un handler global, para no cambiar el status de las demás rutas que usan storage; `StoragePermanentError` sigue siendo 500. Un fallo **a mitad del stream** no puede cambiar el status (cabeceras ya enviadas): se cierra el cuerpo y span y auditoría quedan en `aborted`, nunca `complete`. **La conexión a Postgres se cierra antes de abrir S3** (misma regla que T1: nunca retener una conexión del pool durante I/O largo). |
| D19 | Cabeceras | — | `Content-Disposition: attachment; filename="<fallback ASCII>"; filename*=UTF-8''<pct-encoded>` (RFC 6266/5987). El nombre sale del basename de la clave cruda efectiva (`storage_key`, o la derivación legacy `build_raw_storage_key(org, id, config->>'filename')`, la **misma** función que usa `delete_source`), re-saneado: sin CR/LF, comillas, `\`, `/` ni caracteres de control. `Content-Type` = `config->>'content_type'` solo si pertenece al conjunto cerrado de formatos soportados (`_FORMAT_META`); si no, `application/octet-stream`. También `Content-Length` (de S3), `X-Content-Type-Options: nosniff` y `Cache-Control: private, no-store`. CORS: exponer `Content-Disposition` (`Access-Control-Expose-Headers`) para que el frontend lea el nombre. Un 503 por storage caído (D18) es problem+json genérico y lleva las cabeceras CORS. |
| D20 | Auditoría | tabla persistente / línea de log | **Línea `source_downloaded`** en el logger `mobeats_kb.audit`, nivel INFO, al **terminar** el stream: `org_id`, `actor_id` (= `claims.sub`), `source_id`, `collection_id`, `bytes`, `outcome` (`complete`/`aborted`). Sigue el precedente de `admin_role_changed`, cuya tabla persistente es un no-goal declarado. Nunca lleva nombre de archivo, ruta ni sensibilidad. Span `source.download` solo con `outcome` y bytes (los ids de colección y el actor no van a spans, regla de `query_turn.py`). Los 404 no se auditan uno por uno: se cuentan en el span (`source.download.denied=true`) sin motivo, para no reintroducir la distinción en la telemetría. |
| D21 | Abuso | sin límite + auditoría / límite en proceso / límite en Valkey | **Ventana fija en Valkey por `(org_id, sub)`: 30/min y 300/h → 429** problem+json con `Retry-After`. **CORS expone `Retry-After` además de `Content-Disposition`** (`api/main.py`): el aviso del 429 con "en N segundos" (`chat-query`) lo lee cross-origin y un navegador oculta toda cabecera no expuesta; `test_cors_exposes_content_disposition` afirma ambas. No hay ningún rate limiting en el repo hoy (verificado: sin WAF, sin limiter en `api/`), así que este es un **patrón nuevo**. Un límite en proceso no sirve con varias réplicas. El control real es auth + RBAC; el límite acota cuánto puede vaciar en masa un token robado. **Si Valkey no responde, se deja pasar** (WARNING + `source.download.ratelimit_degraded=true`), porque es defensa en profundidad y no la frontera. Decisión a juzgar por 4R. |
| D15 | Provenance del turno | `()` / colecciones listadas | `source_collection_ids` = colecciones de **todas** las fuentes contadas (incluidas las de "y N más"). Así el turno queda oculto para quien comparte la conversación sin acceso (D5/D8 de persistencia). Vacío → `()`. |

## Contrato de respuesta (copy en voseo)

Orden total determinístico: clientes por `normalize(canónico)`, luego canónico, luego `id`;
documentos por `casefold(name)`, luego `source_id`. Nombres escapados para markdown (`\ * _ [ ] ( ) < > # | !` y backtick).

```
Estos son los documentos de clientes en las áreas a las que tenés acceso:

**López Hermanos** (12)
- [Tekiio - Lopez Hermanos - BRD - Limite de crédito](#kb-source/3f2c…-uuid)
- … (máx. 10)
- y 2 más

_El catálogo de clientes todavía se está completando: puede haber documentos que aún no aparezcan._
```

- Vacío sin filtro: "No hay documentos de clientes en las áreas a las que tenés acceso."
- Vacío con filtro: "No encontré documentos de ese cliente en las áreas a las que tenés acceso." (no repite la mención: cero eco de texto del usuario o del catálogo).
- **Catálogo incompleto** = existe al menos una fuente viva (`deleted_at IS NULL`, `status='completed'`) **dentro de `collection_ids` del turno** sin fila `client_extractions` en `done`/`failed` para su `version` vigente. La nota se calcula sobre el scope autorizado, nunca sobre la org; aparece también tras cada re-sync hasta que la extracción alcanza (es verdad, no ruido).

## Flujo de datos

```
Consulta (T1, GUC armado)
START ─┬─> query_analyzer ──> lexical_retrieval ─┐
       └─> semantic_retrieval ───────────────────┴─> reranker ─(route_after_rerank)─┐
   query→generator | validate→validator | aggregate→aggregate_guard                 │
   inventory→client_inventory (o generator si inventory_enabled=false) <────────────┘
client_inventory ─> ClientInventoryReaderPort(conn T1) ─> SQL:
   sources s (s.collection_id = ANY(:collection_ids) AND s.deleted_at IS NULL)
   ⋈ source_clients ⋈ clients [⋈ client_aliases para el filtro]
   ─> render_inventory() ─> {answer, sources:[], confidence:None, source_collection_ids}

Descarga
clic en [nombre](#kb-source/<id>) ─> MessageBubble (molecule pura) ─> onDownloadSource(id)
   ─> ChatPanel (organism) ─> useSourceDownload: authorizedFetch(GET /sources/{id}/download, signal)
API: require_content_reader ─> rate limit (Valkey) ─> Tx GUC: fila viva ∧ collection ∈ grants
   ─> COMMIT (conexión devuelta) ─> StoragePort.open_object ─> StreamingResponse 64 KiB
   ─> fin del stream: audit `source_downloaded`
frontend: blob ─> objectURL ─> <a download> efímero ─> revoke (abortado si se desmontó)

Extracción
ingest_source OK ──(best-effort enqueue)──> extract_source_clients(org_id, source_id)
backfill CLI ────────(ejecución directa)───┘
   Tx R: fuente+version+path+4 chunks+candidatos ─> close
   fast_llm.generate_tool(record_clients) ─> guarda D9 ─> consolidación D10
   Tx W: FOR SHARE + valla version/deleted_at ─> replace source_clients + upsert client_extractions
```

## Interfaces / contratos

```sql
clients(id uuid PK, org_id uuid NOT NULL REFERENCES orgs(id), canonical_name text NOT NULL,
        created_at timestamptz, UNIQUE(id, org_id))
client_aliases(id uuid PK, org_id, client_id uuid NOT NULL, alias text NOT NULL,
        alias_normalized text NOT NULL, UNIQUE(org_id, alias_normalized),
        FOREIGN KEY (client_id, org_id) REFERENCES clients(id, org_id))
source_clients(org_id, source_id uuid, client_id uuid, source_version int NOT NULL,
        mention text NOT NULL, evidence text NOT NULL CHECK (char_length(evidence) <= 300),
        evidence_location text CHECK (IN ('filename','path','content')),
        PRIMARY KEY (source_id, client_id),
        FOREIGN KEY (source_id, org_id) REFERENCES sources(id, org_id) ON DELETE CASCADE,
        FOREIGN KEY (client_id, org_id) REFERENCES clients(id, org_id))
client_extractions(org_id, source_id uuid PK, source_version int NOT NULL,
        status text CHECK (IN ('pending','done','retryable','failed')), attempts int,
        last_error_code text NULL, extractor_version text NOT NULL, updated_at timestamptz,
        FOREIGN KEY (source_id, org_id) REFERENCES sources(id, org_id) ON DELETE CASCADE)
```

Migración: `down_revision = "c8d9e0f1a2b3"` (head verificado), DDL a mano, `SET LOCAL lock_timeout = '5s'`
(las FKs a `sources` toman `SHARE ROW EXCLUSIVE`). `downgrade()` elimina solo las 4 tablas;
pérdida declarada del catálogo (se regenera con el backfill). `reset_dev` no cambia (`TRUNCATE … CASCADE` dinámico).
`evidence`/`mention`/`relative_path` MUST NOT viajar en ninguna respuesta ni atributo de span.

**Frontend (cambia el contrato "nothing new is allowed" del renderer `a` de `MessageBubble`):**
un `href` que matchea `^#kb-source/[0-9a-f-]{36}$` se intercepta. Con la prop nueva
`onDownloadSource?: (sourceId: string) => void` se renderiza un `<button type="button">`
(mismo estilo de enlace, `aria-label="Descargar {nombre}"`); sin la prop se renderiza texto
inerte (`<span>`, sin foco). Cualquier otro `href` queda exactamente como hoy. La molecule
sigue pura: el fetch vive en `lib/api` (`downloadSource`) y lo cablea `ChatPanel`, el mismo
patrón que `onOpenSources`. **No se usa `useMutation`**: el `onSuccess` a nivel hook sobrevive al
desmontaje y los callbacks por llamada se descartan en el siguiente `mutate`. Se usa un
`AbortController` por descarga en un `ref`, abortado en el cleanup del efecto, y antes de crear
el object URL se chequea `signal.aborted`. Errores (voseo): 404 → "No encontramos ese documento
o ya no tenés acceso."; 429 → "Hiciste muchas descargas seguidas. Probá de nuevo en un rato.";
otros → toast RFC 7807 existente. Hay que verificar con un test que el `urlTransform` por
defecto de react-markdown conserva el `href` de fragmento (no lo afirmo sin el test).

Puertos nuevos: `ClientInventoryReaderPort.read(collection_ids, client_mention|None) -> InventoryResult`
y `ClientCatalogRepositoryPort` (lectura R, candidatos, escritura W con valla). `build_graph` suma
`client_inventory_reader` e `inventory_enabled`. `RAGState` suma `client_mention: str` (25 → 26).

## Estrategia de pruebas

| Capa | Qué | Cómo |
|---|---|---|
| Unit | `normalize_client_name`, match bidireccional, guarda D9, consolidación D10, `render_inventory` (orden, tope 10, "y N más", escape, vacíos, nota) | pytest puro; mutación obligatoria en la guarda y en el filtro de scope (son guards) |
| Unit | grafo: `inventory`→`client_inventory`; kill switch → `generator`; `ValueError` para intent desconocido; el nodo recibe exactamente `state["collection_ids"]` | fakes de puertos |
| Integración (Postgres real) | **Invariante de seguridad**: org con colección A (Ripio) y B (solo "Acme Corp S.A."); usuario con A. (1) General → lista Ripio, la respuesta no contiene "Acme"; (2) mención "Acme" → respuesta **idéntica byte a byte** a la de una mención inexistente; (3) fuente pendiente solo en B → sin nota; (4) scope seleccionado A con usuario A+B → sin Acme; (5) seguimiento tras revocar B (`reauthorize_persisted_scope`) → sin Acme; (6) otra org con "Ripio" → nunca aparece (RLS); (7) fuente borrada → no listada | testcontainers, `KB_REQUIRE_INTEGRATION=1`, vía `/query` y `/query/stream` |
| Integración | valla D7: borrar / bump de versión entre R y W → cero escrituras; RLS de las 4 tablas | testcontainers |
| Unit | hook de ingesta: excepción al encolar → ingesta `ok` igual | fake `ctx["redis"]` |
| Integración (descarga) | **404 idéntico** (status + bytes del cuerpo) para: UUID inexistente, id no parseable, fuente de otra org, colección no concedida, fuente borrada, permiso revocado después de producida la respuesta, objeto crudo ausente. 200 para un usuario autorizado, **incluida** sensibilidad restringido/confidencial con el grant correspondiente; quien recibe una conversación compartida sin grant → 404. La conexión del pool se libera antes del stream: con pool de tamaño 1, una segunda request progresa mientras la primera transmite | testcontainers + MinIO real |
| Unit (descarga) | cabeceras: `attachment`, `filename*` UTF-8, nombre con CR/LF/comillas neutralizado, `nosniff`, `no-store`, `Content-Type` fuera del conjunto → `octet-stream`; auditoría solo al terminar, sin nombre/ruta/sensibilidad; 429 con `Retry-After` al pasar el límite; Valkey caído → pasa + flag | pytest; mutación obligatoria en la condición de autorización y en el saneo del nombre |
| Frontend | `#kb-source/<uuid>` → botón con `onDownloadSource`, texto inerte sin la prop, otros `href` sin cambio; el `href` de fragmento sobrevive al `urlTransform`; desmontar durante la descarga → no se crea el object URL ni se dispara la descarga; 404/429 → toasts; `final` sin `delta` renderiza la respuesta | vitest |
| Aceptación ruteo | set etiquetado (abajo) contra `fast_llm` real, 3 corridas | CLI `ops/evaluate_intents` |
| Precisión | ≥0,9 | ver abajo |

**Set etiquetado** (`infrastructure/ops/evaluate_intents/inventory_questions.json`, ≥15+15).
Positivos: "¿Qué documentos de clientes tenés disponibles?", "¿Qué documentación tenemos del proyecto Ripio?", "Listame los documentos de López Hermanos", "¿Qué clientes tienen documentación?", "¿Hay documentos de Ripio?". Negativos (MUST seguir `query`): "¿Cómo se configuró el límite de crédito para López Hermanos?", "¿Cuál es el proceso de onboarding de un nuevo cliente?", "¿Tenemos algo armado sobre conciliación bancaria?", "¿Qué dice el BRD de Ripio sobre aprobaciones?", "Resumime la documentación de Ripio". Criterio: **0 negativos** a `inventory` en 3/3 corridas; los dos positivos del reporte en 3/3; resto ≥ 0,8.

**Precisión**: tras el backfill, CLI `ops/client_attribution_sample --org-id --n 100 --seed` exporta CSV (documento, ruta, mención, evidencia, canónico) de 100 vínculos al azar; un etiquetador de Tekiio marca correcto/incorrecto (incorrecto = Tekiio/proveedor/placeholder o documento ajeno al cliente); el CLI calcula precisión e **intervalo de Wilson 95%**. Aceptación: estimación puntual ≥ 0,90, reportando el intervalo (con n=100 y p̂=0,90 es ≈[0,83; 0,94]: n=100 prueba el punto, no la cota). Informativo: 30 fuentes con 0 vínculos revisadas por omisiones. Ligado a `extractor_version`.

## Costo y tiempo estimados (backfill)

3050 × ~3,5k tokens in ≈ 10,7 M in + ~0,5 M out. Si `fast_llm` es Haiku 4.5 (US$1/M in, US$5/M out): **≈ US$13**. A 20 rpm: **≈ 2,5 h**. Se registra el costo real con `estimate_generation_cost_usd`.

## Las tres preguntas previas

- **(a) Qué pierde el usuario:** la pregunta de Ripio hoy devuelve una síntesis con citas y panel de fragmentos; pasa a ser un listado sin resumen (aceptado, decisión 1). Un documento de cliente que la extracción no atribuyó **desaparece de esa respuesta**, cuando la búsqueda semántica quizá lo encontraba: fuera del backfill la omisión es silenciosa. Se mide en la revisión de 30 fuentes sin vínculo; el kill switch devuelve el comportamiento de hoy.
  Lo que gana: hoy no hay ninguna forma de obtener el original de una fuente; con la descarga, sí.
- **(b) Async tras desaparecer el destino:**
  - Extracción vs fuente borrada/re-sincronizada → valla D7, cero escrituras; el re-sync encola su propia extracción.
  - Respuesta en stream tras desmontar → el productor ya persiste igual (diseño vigente de `query-streaming`).
  - **Descarga tras desmontar el chat (nuevo)** → `AbortController` en el cleanup y chequeo de `signal.aborted` antes de crear el object URL. Nada de `onSuccess` de TanStack.
  - Fuente borrada entre la autorización y la apertura de S3 → objeto purgado → 404. Ventana aceptada y declarada: si el borrado ocurre **durante** el stream, puede terminar de bajar a alguien que estaba autorizado al momento del chequeo; con `Content-Length`, un corte a mitad de cuerpo hace fallar el `fetch` y no se guarda nada.
- **(c) Controles que navegan a URLs congeladas:** los chips de `EmptyQueryState` llaman `onSubmit`, no navegan. Los enlaces del inventario **no navegan**: son botones que descargan. Lo que se congela en la respuesta persistida es el token `#kb-source/<id>`, no la ruta del API (D14), así que la ruta puede cambiar sin romper el historial.

## Cambios de archivos

| Archivo | Acción |
|---|---|
| `versions/20261211_0001_<rev>_client_catalog.py` | Crear |
| `domain/…/client_name.py` (normalización + match) | Crear |
| `ports/client_inventory_port.py`, `ports/client_catalog_port.py` | Crear |
| `application/use_cases/extract_source_clients.py` (+ guarda) | Crear |
| `rag/nodes/client_inventory.py` (nodo + `render_inventory`) | Crear |
| `infrastructure/persistence/postgres/client_inventory_reader.py`, `client_catalog_repository.py` | Crear |
| `infrastructure/workers/extract_clients.py`; `ops/backfill_client_catalog.py`; `ops/client_attribution_sample.py`; `ops/evaluate_intents/` | Crear |
| `rag/state.py`, `rag/graph.py`, `rag/nodes/query_analyzer.py` | Modificar |
| `application/use_cases/query_knowledge.py`, `validate_test_case.py`; `api/query_turn.py` (reader sobre conn de T1 tras GUC) | Modificar |
| `ports/query_tuning_port.py`, `infrastructure/config/env_query_tuning.py`, `api/settings.py` | Modificar |
| `infrastructure/workers/ingest.py` (hook), `adapters/queue/worker_settings.py` (registro + `fast_llm` en ctx) | Modificar |
| `ops/evaluate_answers/runner.py` (paridad de composición) | Modificar |
| `charts/mobeats-kb` ConfigMap (`INVENTORY_INTENT_ENABLED`, `CLIENT_EXTRACTION_ENABLED`, `SOURCE_DOWNLOAD_LIMIT_PER_MINUTE`, `SOURCE_DOWNLOAD_LIMIT_PER_HOUR`) | Modificar |
| `api/routers/source_download.py` (`GET /sources/{source_id}/download`) | Crear |
| `api/dependencies/rbac.py` (`require_content_reader`), `application/services/rbac.py` (chequeo de lectura de fuente) | Modificar |
| `ports/storage_port.py` (`open_object`), `infrastructure/adapters/storage/s3_adapter.py` (stream por bloques) | Modificar |
| `ports/rate_limit_port.py`, `infrastructure/adapters/cache/valkey_rate_limiter.py` | Crear |
| derivación compartida de la clave cruda (hoy inline en `delete_source`, `sources.py:1196`) → helper reutilizado por delete y descarga | Modificar |
| config CORS del API (`expose_headers` + `Content-Disposition`); OpenAPI | Modificar |
| `tests/unit/test_require_dependency.py` (guardrail acepta la factory nueva) | Modificar |
| `apps/frontend/components/molecules/MessageBubble.tsx` (interceptar `#kb-source/`), `components/organisms/ChatPanel.tsx` (cablea `onDownloadSource`), `lib/api/sourceDownload.ts` (fetch + blob + abort) | Modificar / Crear |

Spans OTel nuevos (regla de apply): `rag.client_inventory` (conteos, `partial`, `filtered`, `matched`; nunca nombres), `client_extraction.run` (desenlace, ítems aceptados/rechazados; sin tokens: el backfill informa un costo estimado) y `source.download` (outcome, bytes, `denied`, `ratelimit_degraded`; sin ids de actor ni de colección).

## Matriz de amenazas

N/A en todas las filas (rutas tipo documentación, selección de repo git, estado de commit/push, comandos de PR): el cambio no toca shell, subprocesos, automatización de VCS/PR ni clasificación de ejecutables. El "ruteo" es del grafo y su riesgo (fuga entre scopes) está cubierto por el test de invariante de seguridad.

## Rollout

Migración aditiva → deploy con ambos switches en `true` (decisión 4: se responde durante el backfill con nota) → backfill por org → medición de precisión → cierre. Rollback: `INVENTORY_INTENT_ENABLED=false` (+ restart), `CLIENT_EXTRACTION_ENABLED=false`, `downgrade` a `c8d9e0f1a2b3`.

## Preguntas abiertas

- [ ] Sin tope de clientes (la decisión 3 solo topa documentos por cliente): con un catálogo grande la respuesta puede ser muy larga. Propuesta: medir el tamaño real tras el backfill y decidir.
- [ ] Copy del vacío con filtro ("No encontré documentos de ese cliente…") es nuevo: confirmar con el usuario.
- [ ] El nombre canónico mostrado puede provenir de la primera mención, vista en un documento de otra área. El nombre es de la empresa y el documento autorizado tiene su propia evidencia; riesgo residual bajo, a juzgar por 4R.
- [ ] Umbrales del rate limit (30/min, 300/h) son una propuesta sin medición; confirmar o ajustar.
- [ ] El token `#kb-source/<id>` entra al historial de los seguimientos (prompt del analyzer/generador). El generador podría copiarlo a una respuesta posterior; eso es inocuo porque cada clic re-autoriza, pero agrega ruido al prompt.

## Superficie de exfiltración (foco de 4R)

La descarga es una **superficie nueva de salida de datos**: entrega originales completos, de
sensibilidad restringido/confidencial cuando los grants lo permiten. Las garantías que 4R debe
intentar refutar son estas:
1. Ningún camino da 200 sin `deleted_at IS NULL ∧ collection_id ∈ profile.collection_ids` evaluados bajo el GUC de la org del token.
2. El 404 no distingue entre causas, ni por status, cuerpo, cabeceras o tiempo observable (sin consulta a S3 antes de autorizar).
3. La clave de S3 sale **siempre** de la fila autorizada, nunca del request (mismo principio RISK-001 de `delete_source`).
4. Las cabeceras no permiten inyección (nombre saneado) ni renderizado inline (`attachment` + `nosniff`).
5. Auditoría completa al terminar, sin ruta ni sensibilidad.

Tier: **4R completo** (data exposure + nuevo endpoint + patrón nuevo de rate limit).
