# Design: drive-shared-drive-sync

**Carril**: Grande. **Entrega**: `single-pr` con `size:exception`.
**Insumo**: `proposal.md` (D1-D10, R1-R9). Este documento numera sus decisiones desde **D11** para
no colisionar con las del proposal, que se dan por vigentes salvo donde se indique divergencia.

> **Nota de tamaño**: el skill `sdd-design` fija un techo de 800 palabras. Este documento lo
> excede a propósito: `openspec/config.yaml` §rules.design exige diagramas de secuencia, ADRs con
> justificación e impacto en multi-tenancy/RBAC, y el carril Grande cubre 7 problemas con filo.
> La convención del repo gana sobre el techo genérico del skill. Deviación declarada, no omitida.

---

## Enfoque técnico en una frase

El sync **no toca el pipeline de ingesta**: materializa el archivo de Drive en S3 bajo la misma
clave canónica que usa la subida manual y encola el job `ingest_source` existente, de modo que las
dos delete-fences, la reingesta ADR-021 y el contrato de `storage_key` quedan intactos. Todo lo de
Google vive detrás de un `DrivePort` nuevo; el estado del sync vive en tres tablas nuevas con RLS.

## Verificaciones y contradicciones contra el brief y el proposal

Leídas en el código, no asumidas. **Cinco correcciones**; la primera es la que el brief pidió
verificar explícitamente.

| # | Afirmación | Veredicto |
|---|---|---|
| V1 | **R5 (janitor vs. cola de sync)** | **REAL, y peor de lo rotulado.** Ver §R5 abajo. |
| V2 | El proposal pone la descarga de Drive en `infrastructure/workers/ingest.py:20` ("rama real de descarga `google_drive`") | **Divergencia de diseño (D14).** La descarga se mueve *aguas arriba* del encolado, al worker de sync. `ingest.py` e `IngestDocumentUseCase` quedan **sin cambios**. Motivo en D14. |
| V3 | El brief implica que el nuevo port necesita cablearse en import-linter | **Ya está cubierto.** `pyproject.toml:297` lista `google` en `forbidden_modules`, y `httpx` (`:271`) y `boto3` (`:259`) también. Un `from google.auth import ...` en `application/` **ya falla** el contrato. **No hace falta tocar `pyproject.toml`** por este motivo. |
| V4 | "El recorte va en la capa de presentación" (D6) | **Ambiguo, y la lectura obvia es la insegura.** Si "presentación" se lee como el frontend, el segmento clasificado **igual viaja en el JSON**. El recorte MUST ocurrir en el serializador de respuesta del backend (`api/schemas/`). Ver D19. |
| V5 | D9 dice "el documento queda esperando acción humana" | **Resuelto por el orquestador (D26)**: la salida es mover el archivo de vuelta en Drive, sin endpoint nuevo. Pero **el levantado NO puede implementarse como un "undelete" de chunks** — ver D26. |
| V6 | D16, tal como lo escribí en la primera pasada ("techo por corrida") | **Insuficiente, corrección contra mí mismo.** Un techo por corrida no acota nada si las corridas se apilan: el tick siguiente despacha N más sobre una cola que no drenó. El techo tiene que ser sobre la **profundidad de cola en vuelo**. Ver D16 revisada. |
| V7 | D20 ("DSN ausente ⇒ cron inerte") como palanca de rollback | **Era medio flag.** El `PUT` encola vía `ArqQueueAdapter` (Redis, `arq_adapter.py:35`), que no consulta ningún DSN de Postgres: con el DSN vacío el cron quedaba inerte y **el alta seguía encolando**. Corregido en D25. |
| V8 | Orden entre `getStartPageToken` y el listado inicial | **Nadie lo había fijado, y el orden importa.** Si se lista primero y se toma el token después, todo cambio ocurrido durante el listado **se pierde para siempre** (no está en el listado ni en el feed). Ver D23. |

### §R5 — el riesgo del janitor es real (verificación pedida)

Tres hechos leídos, y una multiplicación:

1. `api/settings.py:329` — `reconcile_stale_after_seconds = 7200` (2 h). La policy de la
   migración `e6f7a8b9c0d1` impone además un piso de 1 h; 7200 s es el umbral operativo.
2. `e6f7a8b9c0d1:111-116` — `sources.updated_at` lo mueve un **TRIGGER `BEFORE UPDATE`**. Una fila
   `queued` que espera en la cola **no se refresca**: su `updated_at` es el del encolado.
3. `worker_settings.py:606` — **`max_jobs = 1`**. El worker procesa **un documento por vez**, a
   propósito (CPU: embeddings de bge-m3 compiten por el mismo core).

⇒ La fila en la posición *k* de la cola espera la suma de las *k−1* anteriores. Con un tiempo por
documento *p*, **toda fila con `k·p > 7200 s` cae en la ventana del janitor**. Con un *p* de 60 s
eso ocurre a partir de la fila ~120: un alcance perfectamente alcanzable en la primera corrida
contra una unidad compartida real.

Y el daño no se revierte solo: `chunk_repository.py:143-156` — `update_source_status` escribe
`config->>'error'` al marcar `failed` y **nunca lo limpia** al pasar a `completed`. La fuente
termina sana con un diagnóstico rancio pegado. Entre medio la UI muestra "falló" y un usuario
puede re-subir el documento a mano → duplicado.

**Mitigación: D16.**

---

## Decisiones arquitectónicas (ADR)

| # | Decisión | Alternativa rechazada | Justificación |
|---|---|---|---|
| **D11** | Cliente HTTP directo contra la REST API de Drive con `httpx` | Agregar `google-api-python-client` a la imagen | `googleapiclient` no está en la imagen; el probe **ya verificado** (`scripts/drive_read_probe.py`) usa `httpx` + `google-auth`; `config.yaml:7` fija "standard protocols, NO vendor SDKs". Cero dependencias nuevas. |
| **D12** | Credencial WIF con `AwsSecurityCredentialsSupplier` alimentado por `boto3`, token cacheado en el adapter y refrescado por `google.auth` | `GOOGLE_APPLICATION_CREDENTIALS=cred-config.json` (proveedor AWS nativo) | Verificado en dev: el proveedor nativo lee variables estáticas o el IMDS de EC2; un pod con IRSA no tiene ninguna de las dos. `boto3` sí hace `AssumeRoleWithWebIdentity`. Es exactamente el patrón del probe. |
| **D13** | Identidad de Drive persistida en `collections`: `drive_id`, `drive_folder_id`, `drive_link_verified_at` | Seguir derivando el `driveId` del texto del link en cada uso | Parsear en cada uso hace que un link editado a mano cambie la identidad del corpus sin migración. Los links preexistentes **no se backfillean** (requeriría red dentro de Alembic): `drive_link IS NOT NULL AND drive_id IS NULL` ≡ *vinculado legacy, no sincronizable*, estado visible, que se resuelve al re-guardar el link. |
| **D14** | El **sync** descarga/exporta, escribe el objeto crudo en S3 bajo `build_raw_storage_key(...)` y encola `ingest_source`. `IngestDocumentUseCase` e `ingest.py` **no cambian** | Rama de descarga `google_drive` dentro del worker de ingesta (lo que dice el proposal) | Meter red de Drive dentro de la transacción del pipeline abre un camino nuevo *entre* las dos fences. Aguas arriba: las fences A/B, la reingesta ADR-021 y el contrato de `storage_key` quedan idénticos, el job sigue siendo agnóstico del tipo, y un 403 de Drive se vuelve una **transición de estado de sync** en vez de una fuente `failed`. |
| **D15** | **Dos etapas desacopladas**: (1) *drenar* el feed → escribe intención en `drive_file_state` y **avanza el cursor**; (2) *despachar* → encola a lo sumo *N* pendientes por corrida | Una sola pasada que encola todo lo que trae la página y después avanza el cursor | Desacopla el avance del cursor del throughput del worker (`max_jobs=1`). Sin esto, o se pierde progreso al acotar el batch, o se encola sin techo (→ R5). |
| **D16 (revisada)** | Techo sobre la **profundidad de cola en vuelo**, no sobre lo despachado por corrida: cada corrida despacha `max(0, DRIVE_SYNC_MAX_IN_FLIGHT − profundidad_actual)`. La profundidad se lee de arq vía un método nuevo `QueuePort.depth()` | (a) Techo por corrida — **lo que escribí en la primera pasada** · (b) Subir `reconcile_stale_after_seconds` · (c) Heartbeat que toque `updated_at` de las filas en cola | (a) **no acota nada si las corridas se apilan**: con `max_jobs = 1`, 50 documentos grandes no entran en los 15 min entre ticks, y el tick siguiente agrega 50 más. El backlog crece y R5 vuelve por la puerta de atrás. La cantidad que determina la espera es la cola **pendiente**, no la despachada. (b) debilita el janitor para **todas** las fuentes. (c) enmascara huérfanas genuinas: rompe justo lo que el janitor existe para detectar. Leer de arq y no de Postgres: es **agnóstico del origen** (cuenta también las subidas manuales, que compiten por el mismo worker) y **no ensancha ninguna policy** cross-tenant. Invariante fijada por test: `DRIVE_SYNC_MAX_IN_FLIGHT · p95_ingesta < 0,5 · reconcile_stale_after_seconds`. Default conservador **20**, a calibrar con la primera medición real. |
| **D17** | La suspensión corta el retrieval con el mecanismo **ya existente**: `soft_delete_active_chunks` + `delete_by_term` en OpenSearch | Agregar un filtro `suspended` a `_SQL_SEMANTIC_SEARCH` y al filtro `terms` de OpenSearch | Son **dos motores**; olvidarse de uno es sobre-exposición silenciosa, que es exactamente el agujero que D9 cierra. El corte por chunks ya lo honran los dos caminos por construcción (`retrieval_adapter.py:71` filtra `deleted_at IS NULL` **en la query**). Cero superficie nueva en el camino caliente. |
| **D18** | Export de nativos a MIMEs **ya registrados**, cero parsers nuevos: Docs→DOCX, Sheets→XLSX, Slides→PDF; el resto → `unsupported` | Docs→`text/markdown` (mejor para chunking) | `text/markdown` es un export más nuevo y **la ruta entera está sin evidencia** (R3: la unidad de prueba no tenía nativos). Se elige el export con más kilometraje y parser probado. `text/markdown` queda como optimización posterior, no como apuesta inicial. |
| **D19** | La ruta relativa se **almacena completa** en `drive_file_state.relative_path` y se **recorta en el serializador de respuesta del backend** | Recortar en la query; recortar en el frontend | En la query: la misma fila la consumen otros lectores (exportes, citas) y cada uno tendría que acordarse. En el frontend: **el segmento clasificado igual viaja en el JSON**, o sea que no recorta nada donde importa. El único lugar que efectivamente lo saca del cable es `api/schemas/`. |
| **D20** | Rol Postgres nuevo `mobeats_drive_sync`, NOBYPASSRLS, con **una** policy angosta: `SELECT` cross-tenant solo sobre `drive_sync_cursor`. Toda escritura va con el GUC del org, una transacción por org. DSN ausente ⇒ cron inerte | Que el cron corra como `mobeats_app` | `mobeats_app` es NOBYPASSRLS a propósito: no puede enumerar los cursores de todos los orgs. Es el mismo "two-role dance" del reconciler (`reconcile_orphaned_sources.py:16-32`), incluido el fail-safe: **DSN vacío deshabilita el barrido**, que es además el feature flag de rollback que pide el proposal. |
| **D21** | Concurrencia: `cron(..., unique=True)` + `SELECT ... FOR UPDATE` sobre la fila del cursor. **El lock cubre SOLO la etapa de drenar**; el despacho no lo toma | Advisory lock por `(org_id, drive_id)`; o un lock que cubra toda la corrida | El lock de la fila del cursor **es** el mutex natural: nadie puede drenar el feed sin tomarla, con el patrón `FOR UPDATE` que el repo ya usa en la fence B. Y **acotar el lock al drenado no es cosmético**: el despacho hace descargas, exports y `put_object`, o sea minutos. Un lock que lo cubriera dejaría la ventana de espera de D24 en minutos en vez de segundos, y ningún presupuesto de reintentos razonable la cubriría. |
| **D22** | `update_source_status` **limpia** `config - 'error'` en toda transición a un status distinto de `failed`. Cubre también `bump_source_version` (`chunk_repository.py:182-188`), que escribe `status='processing'` por su cuenta y hoy **tampoco** limpia | Limpiar solo en `'completed'`; o dejar el defecto documentado | Bug preexistente que **este cambio vuelve mucho más visible**: el sync encola de a muchas, más fuentes caen en la ventana del janitor, más badges de "falló" quedan pegados a fuentes sanas. Un usuario que ve "falló" en algo que funcionó re-sube a mano y fabrica el duplicado que `source-duplicate-detection` existe para evitar. Limpiar en toda transición no-`failed` y no solo en `completed`: si no, una reingesta en vuelo (`processing`) sigue mostrando el error de la corrida anterior. |
| **D23** | **Sincronización inicial** = listado completo acotado a la carpeta, que escribe filas `pending` en `drive_file_state` y **no pisa el cursor del corpus**. Es una variante de *drenar* (D15), no de despachar: el despachador y su techo son **los mismos**. Orden obligatorio: **primero** `getStartPageToken` (con `INSERT ... ON CONFLICT DO NOTHING` sobre el cursor), **después** el listado | Listar primero y tomar el token al final; o un despachador propio para la inicial | Si se lista primero, **todo cambio ocurrido durante el listado se pierde para siempre**: no está en el listado (ya pasó por ahí) ni en el feed (el token es posterior). Al revés, el solapamiento es inofensivo — el dedupe por hash (D7) y el upsert de estado son idempotentes. **Un solapamiento se absorbe; un hueco no se detecta.** Un despachador propio duplicaría el techo de D16 y volvería a apilar trabajo. |
| **D24** | La inicial es **re-entrante desde dos disparadores**: el `PUT` (latencia) y el cron (backstop). Contra el lock del corpus, **5 intentos con backoff exponencial y jitter (≈31 s)**; agotados, la carpeta queda `pendiente` y **el cron la retoma** | Un presupuesto de reintentos alto como única garantía | El número deja de ser load-bearing justamente porque no es la única red. Con el cron como backstop, el peor caso es **un tick de demora**, no una carpeta `pendiente` para siempre — que es el riesgo que anotó el spec. 31 s cubre con holgura el lock acotado de D21 (una llamada a `changes.list` + upserts), y el `lock_timeout` de la transacción de drenado impide que alguien lo retenga sin techo. |
| **D25** | **Tres settings separadas, una por propósito**: `DRIVE_SYNC_ENABLED` (política: gatea el cron **y** el encolado del `PUT`), `DRIVE_SYNC_DATABASE_URL` (capacidad: sin él el cron se auto-deshabilita), `DRIVE_LINK_VALIDATION_ENFORCED` (degradar la validación a advertencia) | Un solo flag; o seguir usando la ausencia del DSN como palanca (**lo que decía mi D20**) | **Verificado: D20 apagaba la mitad.** El `PUT` encola por `ArqQueueAdapter` (Redis, `arq_adapter.py:35`) y no consulta ningún DSN de Postgres, así que con el DSN vacío el cron quedaba inerte y **el alta seguía encolando**. Conflacionar *capacidad* (¿puedo leer cursores cross-tenant?) con *política* (¿debe correr el sync?) es exactamente lo que produjo el medio flag. Con el sync apagado, el `PUT` **sigue validando y persistiendo** el vínculo y la carpeta queda `pendiente`. |
| **D26** | **Salida de la suspensión: mover el archivo de vuelta a su carpeta original en Drive.** Sin endpoint nuevo. El levantado se implementa como **reingesta por el camino existente**, nunca como un "undelete" de chunks | Restaurar los chunks poniendo `deleted_at = NULL`; o un endpoint de confirmación | Ver §Levantado de la suspensión. El undelete sería un camino de escritura **sin precedente en el repo** (solo existe `soft_delete_active_chunks`), contradice la disciplina soft-delete-only de ADR-021, y **dejaría OpenSearch sin los documentos**: la suspensión los sacó con `delete_by_term`, así que restaurar solo Postgres degradaría el RAG híbrido a semántico-puro en silencio — la misma divergencia entre dos motores que D17 evita. |

---

## Modelo de datos y migración

Tres tablas nuevas. **Las tres siguen el patrón obligatorio de multi-tenancy** (ver §Multi-tenancy).

| Tabla | Clave | Columnas relevantes |
|---|---|---|
| `drive_sync_cursor` | `(org_id, drive_id)` | `page_token text NOT NULL`, `last_drained_at`, `last_dispatched_at`, `consecutive_failures int` |
| `drive_folder_map` | `(org_id, folder_id)` | `collection_id uuid NOT NULL`, `parent_folder_id text NULL`, `resolved_at timestamptz` |
| `drive_file_state` | `(org_id, drive_id, file_id)` | `collection_id`, `source_id uuid NULL`, `state text`, `content_hash text NULL`, `relative_path text`, `export_mime text NULL`, `last_seen_at`, `suspended_from_collection_id NULL` |

Además:
- `collections` += `drive_id text NULL`, `drive_folder_id text NULL`, `drive_link_verified_at timestamptz NULL` (D13) y `drive_sync_state text NULL CHECK (... IN ('pendiente','listando','activa'))` (D23).
- `sources.status` — **NO se toca. El `CHECK` NO se amplía.** *(Corregido por C2; la versión previa
  de este punto mandaba agregar `'suspended'` y quedó refutada.)* El delta de `sources-management`
  separa `Estado` (= estado de **ingesta**) de `Sincronización` (= estado de **sync**) justamente
  para cerrar el defecto donde un header no nombraba su dato; meter un hecho de sync en
  `sources.status` lo reintroduce. Y el argumento original —"para que el badge no mienta"— no se
  sostiene: cuando un documento se suspende **la ingesta sí se completó**, y los chunks se cortaron
  por una decisión de nivel sync. `completed` es correcto para la columna de ingesta; la suspensión
  la lleva `drive_file_state.state` y se publica vía `SyncStatus`.
  La garantía que este punto buscaba **se conserva por otra vía**: el janitor solo mira
  `('queued','processing')` (verificado en `reconcile_orphaned_sources.py:58`), así que `completed`
  es igual de inerte que lo habría sido un `'suspended'` terminal.
- La migración es **aditiva**; `downgrade` borra tablas/columnas/rol y deja el sistema en la
  ingesta manual de hoy (plan de rollback del proposal, verificado contra la forma real).

## Máquina de estados de suspensión (D9 / problema 3)

```
                 feed reporta el archivo
                           │
        ┌──────────────────▼──────────────────┐
        │              pending               │  (intención escrita, todavía sin encolar)
        └──────────────────┬──────────────────┘
                 despacho + ingesta OK
                           │
        ┌──────────────────▼──────────────────┐
        │              ingested              │◄── hash igual ⇒ no-op (D7)
        └───┬───────────┬──────────┬──────────┘
            │           │          │
  cambia el │      404  │     403  │
 collection │           │          │
  atribuido │           │          │
        ┌───▼───┐  ┌────▼────┐ ┌───▼────────┐
        │suspend│  │ removed │ │access_lost │
        │  ed   │  │         │ │            │
        └───────┘  └─────────┘ └────────────┘
```

| Transición | Quién la dispara | Efecto sobre los chunks | Efecto sobre S3 |
|---|---|---|---|
| `pending → ingested` | worker de sync (despacho) | insert (o reingesta ADR-021) | escribe la copia cruda |
| `ingested → suspended` | worker de sync, al detectar **cualquier** cambio del `collection_id` atribuido | **soft-delete inmediato** + `delete_by_term` | **intacta** (R2) |
| `ingested → removed` | worker de sync, tras `files.get` → **404** | soft-delete | **intacta** (D8/R2) |
| `ingested → access_lost` | worker de sync, tras `files.get` → **403** | **ninguno** — no se toca nada | **intacta** (R1) |
| `* → tombstoned` | el humano borró la fuente con el `DELETE` existente | ya soft-deleteados | ya purgada por el DELETE |
| `suspended → *` | **humano** (ver Q1) | — | — |

Dos reglas que hacen segura la máquina:

1. **Cualquier** cambio de collection atribuido suspende, no solo un cambio de sensibilidad. Dos
   Áreas distintas con la misma sensibilidad son audiencias distintas; comparar valores de
   `sensitivity` sería una guarda más floja y más fácil de romper.
2. Una suspensión **nunca** muta `sources.collection_id`: eso arrastraría los chunks a la nueva
   collection, que es precisamente la reclasificación automática (M2) que está fuera de alcance.
3. `tombstoned` existe para que el sync **no resucite** una fuente que un humano borró. Sin ese
   estado, el siguiente evento del feed la re-ingesta.

## Levantado de la suspensión (D26)

**La salida es mover el archivo de vuelta a su carpeta original en Drive.** La corrida siguiente
detecta que el collection atribuido volvió a coincidir con el de los chunks y levanta la suspensión
**sola**. No hace falta endpoint nuevo.

**Aceptar la clasificación nueva sin mover el archivo NO es posible en este ciclo**: eso es
reclasificación automática, o sea **M2, explícitamente fuera de alcance**. Queda declarado como
trabajo de un ciclo posterior, no como omisión. La otra salida sigue siendo el `DELETE` existente,
para el caso de "esto no debería estar acá en absoluto".

### El levantado es una reingesta, no un undelete

El estado `suspended` se alcanzó con `soft_delete_active_chunks` + `delete_by_term`. Revertirlo con
`deleted_at = NULL` sería un camino de escritura nuevo, sin precedente en el repo, contrario a la
disciplina soft-delete-only de ADR-021, y **dejaría OpenSearch sin los documentos** (los sacó
`delete_by_term`): el RAG híbrido degradaría a semántico-puro sin que nada lo diga.

Por eso el levantado **vuelve a poner la fila en `pending`** y la despacha por el camino de siempre.
Si el hash del contenido cambió mientras el archivo estaba afuera, ese mismo camino hace la
reingesta ADR-021; si no cambió, reinserta la misma tanda bajo una versión nueva. Cero mecanismos
nuevos.

### ¿Es seguro en las dos direcciones? Sí — y depende de una sola cosa

| Recorrido | Chunks ingeridos como | Al volver, atribución | Resultado | Veredicto |
|---|---|---|---|---|
| `Público → Confidencial → Público` | Público | Público | responde como Público | seguro: **es** donde vive ahora |
| `Confidencial → Público → Confidencial` | Confidencial | Confidencial | responde como Confidencial | seguro: **es** donde vive ahora |

Mientras el archivo estuvo afuera **no respondió en ninguna de las dos**, que es sub-exposición, el
lado conservador. Dentro del modelo del producto —*la sensibilidad la fija la carpeta vinculada*— el
auto-levantado **no puede** sobre-exponer: si el archivo está en la carpeta X, X es la clasificación
correcta por definición.

**Hay exactamente una forma de que sí sobre-exponga, y no es el movimiento del archivo: un
`drive_folder_map` rancio.** Si una carpeta fue re-parentada bajo otra sensibilidad y el mapa
todavía la resuelve a la collection vieja, la atribución "coincide" con una respuesta equivocada y
el levantado restituye un documento Confidencial como Público. Mitigación, que es **precondición
del auto-levantado, no un extra**: el levantado MUST re-resolver la cadena de ancestros **contra la
API en esa misma corrida**, nunca contra una entrada cacheada. Lleva test propio.

### Corrección a la regla de atribución ausente

La sección de ancestros decía que un archivo sin carpeta vinculada en su cadena "se ignora". Eso
vale **solo para archivos nunca trackeados**. Un archivo con `drive_file_state` ya en `ingested`
que **pierde** su atribución (lo movieron a una carpeta no vinculada de la misma unidad) **MUST
suspender**, igual que cualquier otro cambio de collection. Sin esa distinción, sacar un documento
del corpus gobernado lo dejaría respondiendo indefinidamente.

## Diagramas de secuencia

### 1. Validación fuerte del link (UC-A2 / D5) — la red va FUERA de la transacción

```mermaid
sequenceDiagram
    participant C as Cliente
    participant A as areas.put_folder_link
    participant P as DrivePort (adapter WIF)
    participant G as Drive API
    participant DB as Postgres (RLS)

    C->>A: PUT /areas/{id}/folders/{s}/link {drive_link}
    A->>A: parse del link -> {driveId?, folderId}
    A->>P: resolve_link(link)
    P->>G: files.get(folderId, supportsAllDrives, fields=id,driveId,name)
    alt 200
        G-->>P: {id, driveId, name}
        P-->>A: DriveTarget
        A->>DB: BEGIN; set_tenant_guc; UPDATE collections SET drive_link, drive_id, drive_folder_id, drive_link_verified_at; COMMIT
        A-->>C: 200
    else 403 / 404
        G-->>P: error
        P-->>A: DriveAccessDenied | DriveNotFound
        A-->>C: 422 problem+json — NO se abre transacción, la fila NO queda vinculada
    end
```

> `put_folder_link` hoy hace todo dentro de `async with sm() as session, session.begin()`
> (`areas.py:722`). Llamar a Drive ahí adentro mantendría abierta una transacción con locks
> durante una llamada de red. **La verificación va antes del `BEGIN`.**

### 2. Corrida del cron: drenar y despachar (D15/D16/D21)

```mermaid
sequenceDiagram
    participant Cr as cron arq (unique=True)
    participant W as worker de sync
    participant DB as Postgres
    participant G as Drive API
    participant S3 as S3 (raw)
    participant Q as arq (ingest_source)

    Cr->>W: tick
    W->>DB: SELECT cursores (rol mobeats_drive_sync, cross-tenant)
    loop por cada (org_id, drive_id)
        W->>DB: BEGIN; set_tenant_guc(org); SELECT ... FOR UPDATE cursor
        W->>G: changes.list(driveId, pageToken, includeRemoved=true, supportsAllDrives)
        G-->>W: cambios + newStartPageToken
        W->>DB: UPSERT drive_file_state (state='pending'); UPDATE cursor; COMMIT
        W->>DB: SELECT pendientes LIMIT N   %% N = max(0, DRIVE_SYNC_MAX_IN_FLIGHT - profundidad actual)
        loop a lo sumo N
            W->>G: files.get / files.export
            W->>W: sha256(contenido) vs content_hash
            alt hash distinto
                W->>S3: put_object(build_raw_storage_key(org, source_id, filename))
                W->>DB: upsert source + state='ingested'
                W->>Q: enqueue ingest_source(storage_key, content_type)
            else hash igual
                W->>DB: last_seen_at = now()  %% no-op: no re-embeddea (D7/R4)
            end
        end
    end
```

### 3. `removed` del feed: desambiguar antes de actuar (D10/R1)

```mermaid
sequenceDiagram
    participant W as worker de sync
    participant G as Drive API
    participant DB as Postgres
    participant OS as OpenSearch
    participant S3 as S3

    W->>G: files.get(fileId, supportsAllDrives)
    alt HTTP 404
        G-->>W: notFound
        W->>DB: state='removed'; soft_delete_active_chunks   %% sources.status NO se toca (C2)
        W->>OS: delete_by_term(source_id)
        Note over S3: la copia cruda NO se toca (D8/R2)
    else HTTP 403
        G-->>W: forbidden
        W->>DB: state='access_lost'
        Note over DB,S3: NINGUNA escritura destructiva. Los chunks siguen vivos.
    else 200
        G-->>W: file
        W->>W: re-atribuir carpeta -> ¿cambió el collection? -> suspender
    end
```

## Mapa `folder_id → collection_id` y resolución de ancestros (problema 2)

- El feed es **por unidad**; la unidad de vinculación del producto es la **carpeta**. El mapa
  `drive_folder_map` se siembra con las carpetas vinculadas (`collections.drive_folder_id`).
- Para un archivo cuyo `parents[0]` no está en el mapa, se sube por `files.get(fields=parents)`
  hasta tocar una carpeta conocida o la raíz de la unidad, con **techo de saltos**
  (`DRIVE_SYNC_MAX_ANCESTOR_HOPS`, default 10) para que un ciclo o una jerarquía patológica no
  cuelgue la corrida. Cada salto se cachea con su `parent_folder_id`.
- `changes.list` también reporta cambios de **carpetas**. Una carpeta movida invalida su entrada
  y las de sus descendientes cacheados (`parent_folder_id` es la arista que lo permite); se
  re-resuelven perezosamente en el siguiente archivo que las nombre.
- Un archivo cuya cadena de ancestros **no llega** a ninguna carpeta vinculada **y que nunca fue
  trackeado** se ignora: está en la unidad pero fuera de todo corpus vinculado. No es error. Si en
  cambio ya estaba `ingested`, perder la atribución **suspende** (ver §Levantado, última subsección).

## Sincronización inicial (D23/D24)

`changes.list` solo informa cambios **posteriores** al cursor: el contenido que ya estaba en la
carpeta cuando se la vinculó **no aparece nunca** en el feed. Un motor puramente por cursor dejaría
toda carpeta recién vinculada vacía para siempre — y es el caso de Tekiio, donde el contenido
preexiste al vínculo.

**La inicial es una variante de *drenar*, no de despachar.** Escribe filas `pending` en
`drive_file_state` con un `files.list` acotado a la carpeta y **no pisa el cursor del corpus**
(pisarlo con el resultado de un listado parcial haría perder cambios de las otras carpetas de la
misma unidad). El despachador —y su techo de D16— es **el mismo**: no hay un camino paralelo que
pueda saltearse el techo.

```mermaid
sequenceDiagram
    participant A as PUT .../link
    participant W as worker de sync
    participant DB as Postgres
    participant G as Drive API

    A->>W: enqueue initial_sync(collection_id)  %% solo si DRIVE_SYNC_ENABLED (D25)
    W->>DB: BEGIN; set_tenant_guc; SELECT ... FOR UPDATE cursor
    Note over W,DB: hasta 5 intentos, backoff ~31 s (D24).<br/>Agotados: queda 'pendiente' y lo retoma el cron.
    W->>G: changes.getStartPageToken(driveId)
    W->>DB: INSERT cursor ON CONFLICT DO NOTHING   %% PRIMERO el token (D23)
    W->>DB: COMMIT  %% el lock se suelta acá: el listado NO lo retiene
    loop páginas de files.list (solo metadatos)
        W->>G: files.list(q='<folderId>' in parents, supportsAllDrives)
        W->>DB: UPSERT drive_file_state state='pending'
    end
    W->>DB: collections.drive_sync_state = 'activa'
    Note over W: el despacho lo hace el cron, ≤ techo de cola en vuelo (D16)
```

### Quién la sigue drenando, y cómo se ve que avanza

- **La sigue drenando el cron**, sin estado especial: una fila `pending` puesta por la inicial es
  **indistinguible** de una puesta por el feed. Un "inicial en progreso" a nivel de archivo sería
  estado redundante que puede desincronizarse.
- El estado **de carpeta** sí existe y es de tres valores: `pendiente` (vinculada, todavía no
  listada — también el estado con el sync apagado), `listando`, `activa`.
- **Progreso visible para el Admin**, con datos que ya están: `count(*) FILTER (state='pending')` y
  `count(*) FILTER (state='ingested')` para esa collection, más `last_progress_at`. "123 de 480
  ingeridos, último avance hace 4 min" distingue *lento* de *colgado*; un spinner no.
- Ese estado se lee **del servidor** y se refresca por invalidación de query o polling —
  **nunca** por un `onSuccess` de mutación (sobrevive al desmontaje) ni por navegar a la misma URL.
  Son las preguntas 2 y 3 del proposal, y acá aplican literalmente.
- **Orden de magnitud a declarar**, para que la lentitud no se lea como falla: con el techo de cola
  en vuelo en 20 y el cron cada 15 min, el piso es ~80 documentos/hora **si el worker los drena**;
  el verdadero limitante es `max_jobs = 1`. Una carpeta de cientos de documentos tarda **horas**, y
  eso es correcto, no un cuelgue.

## Multi-tenancy y RBAC (obligatorio por `config.yaml` §rules.design)

| Aspecto | Cómo lo cumple este diseño |
|---|---|
| RLS | Las 3 tablas nuevas: `org_id uuid NOT NULL REFERENCES orgs(id)`, `UNIQUE (id, org_id)`, FK compuesta `(collection_id, org_id) REFERENCES collections(id, org_id)`, `ENABLE` **y** `FORCE ROW LEVEL SECURITY`, policy `tenant_isolation_*` con `USING` **y** `WITH CHECK` sobre el GUC. GRANTs a `mobeats_app` (NOBYPASSRLS). |
| Worker sin request | Una transacción **por org**, con `set_config('app.current_org_id', ..., true)` (LOCAL) — patrón del reconciler. La lectura cross-tenant se limita a `drive_sync_cursor` vía el rol `mobeats_drive_sync` (D20): una policy, una tabla, solo `SELECT`. |
| Aislamiento por carpeta | **No es RLS** y este ciclo no lo cambia: sigue siendo el filtro explícito `collection_id = ANY(:cids)` más el `terms` de OpenSearch, con el conjunto autorizado resuelto por request desde Postgres, **nunca** desde claims. El sync escribe chunks a través del pipeline existente, así que hereda esa frontera sin tocarla. |
| RBAC | Sin permisos nuevos. `put_folder_link` conserva `_LINK_DRIVE_FOLDERS`. El estado de sync en `/sources` se lee dentro del scope de collections ya resuelto. El ACL de Drive **no** se mapea a RBAC (fuera de alcance por proposal): la sensibilidad la fija la carpeta vinculada. |
| Superficie nueva de riesgo | Un rol Postgres nuevo con lectura cross-tenant sobre **una** tabla sin datos de contenido (tokens de página e ids de unidad). Es estrictamente menor que la del reconciler, que lee `sources`. |

## Interfaces / contratos

`apps/backend/src/mobeats_kb/ports/drive_port.py` — excepciones de dominio en el mismo módulo,
como hace `storage_port.StorageError`:

```python
class DriveError(Exception): ...
class DriveNotFound(DriveError): ...        # 404 -> desapareció
class DriveAccessDenied(DriveError): ...    # 403 -> perdimos acceso (NUNCA borrar)
class DriveExportTooLarge(DriveError): ...  # export > 10 MB

class DrivePort(abc.ABC):
    async def resolve_link(self, link: str) -> DriveTarget: ...
    async def get_start_page_token(self, drive_id: str) -> str: ...
    async def list_changes(self, drive_id: str, page_token: str) -> ChangePage: ...
    async def get_file(self, file_id: str) -> DriveFile: ...
    async def get_parents(self, file_id: str) -> list[str]: ...
    async def download(self, file_id: str) -> tuple[bytes, str]: ...
    async def export(self, file_id: str, export_mime: str) -> tuple[bytes, str]: ...
```

La distinción 404/403 **vive en el tipo de excepción**, no en un flag ni en un `str(exc)`: el
llamador no puede confundirlas por descuido. Es el mismo razonamiento que llevó a separar
`StorageError` en `ingest.py:347`.

## Cambios de archivos

| Archivo | Acción | Qué |
|---|---|---|
| `ports/drive_port.py` | Crear | `DrivePort` + excepciones + DTOs |
| `ports/drive_sync_repository_port.py` | Crear | Cursor, mapa de carpetas, estado por archivo |
| `infrastructure/adapters/drive/{wif_credentials,http_drive_adapter}.py` | Crear | D11/D12 (portado del probe verificado) |
| `infrastructure/persistence/postgres/drive_sync_repository.py` | Crear | Adapter del repo de sync |
| `application/use_cases/verify_drive_link.py` | Crear | D5 — usado por `put_folder_link` |
| `application/use_cases/sync_drive_corpus.py` | Crear | Drenar + despachar (D15) |
| `infrastructure/workers/sync_drive.py` | Crear | Entry point del cron, two-role dance |
| `.../postgres/versions/<rev>_drive_sync_state.py` | Crear | 3 tablas + columnas de `collections` + rol. **El `CHECK` de `sources.status` NO se toca (C2)** |
| `api/routers/areas.py:704-744` | Modificar | Verificar antes del `BEGIN`; persistir `drive_id`/`drive_folder_id` |
| `api/routers/sources.py` | Modificar | Estado de sync en el listado. **No se toca el `DELETE` destructivo (`:1108`)** |
| `api/schemas/source_config.py:37-46` | Modificar | `GoogleDriveConfig` += identidad de **archivo** (`file_id`, `drive_id`) |
| `api/schemas/sources.py` | Modificar | **Recorte del primer segmento de la ruta (D19)** |
| `api/settings.py` | Modificar | `drive_sync_enabled`, `drive_sync_database_url`, `drive_link_validation_enforced` (**tres, una por propósito — D25**), `wif_*`, `drive_sync_max_in_flight`, `drive_sync_max_ancestor_hops`, `drive_sync_lock_retries` |
| `ports/queue_port.py` | Modificar | `async def depth(self, queue: str = "default") -> int` — lo necesita D16 y evita que `application/` toque arq |
| `infrastructure/adapters/queue/arq_adapter.py` | Modificar | Implementación de `depth()` |
| `.../postgres/chunk_repository.py:132-188` | Modificar | **D22**: `config - 'error'` en toda transición no-`failed`, en `update_source_status` **y** en `bump_source_version` |
| `infrastructure/adapters/queue/worker_settings.py:625-634` | Modificar | Segundo `cron(...)` con `unique=True`, junto al del reconciler |
| `components/molecules/SourceTableRow.tsx:114-138` | Modificar | Switch como **indicador de solo lectura** (R8 resuelto), estado leído del servidor |
| `tests/integration/test_areas_write_surface.py:845` | Invertir | El test que fija "no valida el link" |
| `infrastructure/workers/ingest.py`, `application/use_cases/ingest_document.py` | **Sin cambios** | D14 |
| `pyproject.toml` | **Sin cambios** | V3 — `google`/`httpx`/`boto3` ya están en `forbidden_modules` |

## Estrategia de testing

| Capa | Qué | Cómo |
|---|---|---|
| Unit | Parseo del link, mapeo de export (D18), resolución de ancestros con techo, decisión de suspensión, cálculo del hash | Doble de `DrivePort`, sin red |
| Unit | **403 NO borra nada** y **404 sí soft-deletea** (R1) | Doble que levanta `DriveAccessDenied` / `DriveNotFound`; se asserta *ausencia* de escritura |
| Unit | **Invariante de D16**: `DRIVE_SYNC_MAX_IN_FLIGHT · p95 < 0,5 · reconcile_stale_after_seconds` | Test que lee las dos settings y falla si alguien mueve una sola |
| Unit | **D16**: con la cola ya en el techo, la corrida despacha **cero** | Doble de `QueuePort.depth()` devolviendo el techo |
| Unit | **D22**: `failed → completed` deja `config` **sin** la clave `error`; ídem `bump_source_version` | Assert sobre el jsonb, no sobre el status |
| Unit | **D23**: el token se pide **antes** del listado | Doble que ordena las llamadas y falla si se invierten |
| Unit | **D26**: el levantado re-resuelve ancestros contra la API, **no** contra `drive_folder_map` | Mapa sembrado con una entrada rancia que apunta a la sensibilidad equivocada |
| Integración | **D25**: con `DRIVE_SYNC_ENABLED=false` el `PUT` valida, persiste y deja `pendiente`, y **no encola nada** | Assert de cero jobs en la cola |
| Integración | Levantado en **ambas** direcciones (`P→C→P` y `C→P→C`): los chunks vuelven al retrieval con la sensibilidad de la carpeta real | Consulta semántica en los tres momentos |
| Integración | Migración: RLS `FORCE` activo, cross-org devuelve 0 filas, FK compuesta rechaza mezclar orgs | testcontainers, patrón de `rls-multitenancy` |
| Integración | `put_folder_link` con link inaccesible **no deja la fila vinculada** | `pytest-httpx` contra el host de Drive |
| Integración | Una fuente `manual` en una collection vinculada **sobrevive** una corrida completa | Sync sobre feed con la manual ausente |
| Integración | Suspensión: chunks fuera del retrieval **en ambas direcciones** del movimiento | Consulta semántica antes/después |
| Mutación | Obligatoria en la guarda 403/404 y en la decisión de suspender — son fronteras de seguridad | Al final, contra el código que se embarca |
| Contrato con doble | `files.export` — **declarado NO ejercitado** (R3) mientras no haya un nativo en la unidad de prueba | Doble de contrato + nota explícita en el spec |

## Threat matrix

**N/A** — este cambio no introduce routing dinámico, comandos de shell, subprocesos, automatización
de VCS/PR ni clasificación de archivos ejecutables. La única frontera nueva es una integración HTTP
saliente contra hosts **fijos** (`www.googleapis.com`, `sts.googleapis.com`,
`iamcredentials.googleapis.com`). Guarda explícita, porque la entrada es un link de usuario: el
adapter **MUST NOT** usar la URL provista como destino de la request; extrae ids y llama a los hosts
fijos. Sin eso el endpoint de vinculación sería un SSRF.

## Migración y rollout

1. Migración aditiva; sin backfill de red (D13).
2. El sync se despliega **apagado** con `DRIVE_SYNC_ENABLED=false`, que gatea **los dos
   disparadores** (cron y encolado del `PUT` — D25). Sin `DRIVE_SYNC_DATABASE_URL` el cron además
   se auto-deshabilita, igual que el reconciler, pero eso es capacidad, no la palanca.
3. Primera corrida contra la unidad de prueba con `DRIVE_SYNC_MAX_IN_FLIGHT` bajo, midiendo el
   tiempo por documento para calibrar D16 con dato en vez de con el default.
4. Rollback: `DRIVE_SYNC_ENABLED=false` (el sistema vuelve a la ingesta manual; los vínculos
   quedan persistidos y las carpetas en `pendiente`) o `alembic downgrade`, que no destruye
   contenido ingerido.

## Preguntas abiertas

- [x] **Q1 — RESUELTA (D26)**: mover el archivo de vuelta en Drive; el sync levanta la suspensión
      solo. Sin endpoint nuevo. Aceptar la clasificación nueva sin mover el archivo es M2, fuera de
      alcance, y queda declarado como trabajo de un ciclo posterior.
- [x] **Q3 — RESUELTA (D22)**: la limpieza de `config->'error'` entra en este ciclo.
- [ ] **Q5 — Vocabulario de estados contra el spec.** Este design nombra los estados de carpeta
      `pendiente` / `listando` / `activa` y los de archivo `pending` / `ingested` / `suspended` /
      `removed` / `access_lost` / `tombstoned`. El spec corrió en paralelo y **es autoritativo sobre
      los nombres**: `sdd-tasks` MUST reconciliar los dos vocabularios antes de escribir las
      unidades, no después.
- [ ] **Q6 — `files.list` acotado a la carpeta y sus subcarpetas.** Drive no ofrece un `q` recursivo:
      `'<folderId>' in parents` da **un solo nivel**. El listado inicial de una jerarquía profunda
      necesita recorrer subcarpetas (BFS con el mismo techo de saltos de D14) o listar la unidad
      entera y filtrar por ancestros. El costo en llamadas difiere mucho entre las dos; la decisión
      necesita el tamaño real de la carpeta de Tekiio, que hoy no tenemos.
- [ ] **Q2 — ¿El recorte de D19 es por privacidad o por ruido?** Si es privacidad, el recorte en el
      backend (D19) es obligatorio; si es solo ruido visual, podría ir en el frontend. El spec
      debería fijar cuál, porque la respuesta cambia dónde vive el código.
- [ ] **Q3 — `config->>'error'` rancio**: ¿este ciclo limpia la clave al pasar a `completed`
      (arregla un defecto preexistente, fuera del alcance declarado) o lo deja documentado? D16
      hace el caso raro, no imposible.
- [ ] **Q4 — Chunks soft-deleteados citados por una conversación guardada**: hueco de producto
      heredado, ahora más probable porque la suspensión es automática.
