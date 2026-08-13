# Proposal: Saneo de NUL en la ingesta y configuración de logging en los composition roots

**Trazabilidad PRD** (`config.yaml:41`):

| Concern | Sección del PRD | Qué dice |
|---|---|---|
| A — saneo | §4.2 paso 5 (`prd:143`) | *"El texto pasa por un cleaner que **normaliza encoding**, elimina ruido y divide en chunks semánticos"* — el cleaner de normalización está especificado; el saneo de NUL es su primera pieza real |
| A — saneo | §4.2 paso 7 (`prd:145`) | *"Se persisten los chunks + vectores en PostgreSQL/pgvector **y el texto en OpenSearch** para BM25"* — el PRD nombra las **dos** escrituras, que es exactamente por qué el saneo no puede vivir en un solo adapter |
| B — logging | §7.1 (`prd:385`) | *"SigNoz como backend de APM (trazas, métricas, **logs correlacionados**)"* — hoy no hay logs que correlacionar: los `INFO` de `mobeats_kb.*` no se emiten |
| B — logging | §2 (`prd:52`), §3 (`prd:92`) | *"Debe tener RBAC, **observabilidad**…"*, *"**Observabilidad first**: … no como afterthought"* |

## Intent

### El problema de negocio

Dos síntomas, una misma causa de fondo: **el sistema sabe cosas que no dice.**

1. **El usuario ve "error inesperado" por una causa que el sistema conoce con precisión.** Un PDF con un byte NUL revienta el `INSERT INTO chunks` y la fila `failed` termina clasificada como `"unknown"`, que el frontend traduce a `GENERIC_FAILURE_REASON` — literalmente *"No pudimos procesar esta fuente por un error inesperado."* (`SourceList.tsx:111-112`). El fallo no es inesperado: es un carácter concreto en una posición concreta. El usuario recibe la peor copy posible —la que no sugiere ninguna acción— para el fallo más determinístico del pipeline.
2. **El worker está mudo, así que nadie puede ver por qué.** Un operador que quisiera diagnosticar ese mismo fallo no tiene con qué: todos los `logger.info` de `mobeats_kb.*` se descartan antes de llegar a stdout.

### Por qué las dos preocupaciones son **un** cambio y no dos

**Concern B hace verificable a Concern A.** El saneo modifica el pipeline de ingesta; el único observable que confirmaría en producción que el saneo corrió —y que el job terminó bien— es `ingest.py:296`, un `logger.info` que hoy no se emite. Embarcar A sobre un worker mudo es embarcar un cambio de pipeline sin forma de verificarlo fuera de los tests. Separarlos obligaría a que A confíe en la suite como única evidencia, que es precisamente el modo de falla que `RESIL-005` ya nos costó una vez (ver *La trampa del test*).

### El estado actual, verificado

**Concern A — la cadena.** Los tres parsers devuelven el NUL como texto ordinario (`pdf_parser.py:53-56`, `docx_parser.py:41-43`, `txt_parser.py:70,79`). **No es un problema de PDF**: `txt_parser` usa `raw.decode(encoding, errors="replace")`, que reemplaza bytes *inválidos* pero **no** el NUL, que es UTF-8 válido. El byte atraviesa `chunk()` (split puro de `str`), se materializa en un `Chunk` (frozen dataclass sin `__post_init__`) y revienta en `chunk_repository.py:96-106`.

**Por qué cae en `"unknown"`.** El `try/except` de `ingest_document.py:210-230` envuelve **solo** `parser.parse(raw)`. Los parsers no levantan por NUL, así que el byte sobrevive esa guarda y crashea después, dentro de `persist_chunks` (`:336`) — **fuera de todo `try/except` de este use case**. El string que el handler externo escribe en `config->>'error'` no matchea ninguno de los cuatro centinelas de `_failure_code` (`sources.py:301-308`) y cae al `return "unknown"` de `:309`.

**Concern B — el mecanismo, confirmado a nivel de librería.** `arq/cli.py:39-45` llama `dictConfig(default_log_config(verbose))` y `arq/logs.py:12-20` configura `'loggers': {'arq': …}` — su propio namespace, nunca root, nunca `mobeats_kb.*`. `uvicorn/config.py:69-100` hace lo mismo para `uvicorn*`, y `Dockerfile:91` corre uvicorn sin `--log-config`. Resultado en ambos procesos: los `INFO` de `mobeats_kb.*` propagan a un root sin handler y caen en `logging.lastResort`, **que solo emite WARNING o superior**. En todo `apps/backend/src` hay una sola llamada a `basicConfig`/`dictConfig` y está en un script standalone que el CLI de arq nunca invoca (`backfill_search_index.py:49`).

**Un fix solo-worker deja vivo el hueco idéntico de la API**, incluido `sources.py:479` (la única confirmación positiva de que un archivo subido llegó a S3) y `:1121,1144` (**toda la mitad exitosa** del rastro de auditoría del borrado; el camino de falla ya loguea en `error`/`warning`).

## Reglas de negocio (decididas, cerradas)

| # | Regla | Nota |
|---|---|---|
| 1 | Se sanea **exclusivamente** `U+0000` (NUL) | Único carácter que Postgres rechaza y único con incidente reproducido. Ver *Alternativa rechazada 1* |
| 2 | El saneo ocurre **una sola vez, aguas arriba de ambas escrituras** | Invariante de corrección, no preferencia de estilo. Ver *Approach 1* |
| 3 | El NUL se **elimina**, no se reemplaza por un placeholder visible | Es un carácter de control sin representación; sustituirlo por `�` o similar inyectaría ruido en texto que el RAG va a citar |
| 4 | La recuperación del PDF ya fallido usa el **overwrite existente**. Cero código nuevo | Verificado abajo. Costo aceptado: el camino no está señalizado |
| 5 | Nivel de log por env, default `INFO` | Coincide con el default de arq y de uvicorn: los tres namespaces se comportan igual |
| 6 | El gate de regresión de logging afirma sobre el **árbol de logging**, nunca con `caplog` | Ver *La trampa del test* |

### La recuperación del PDF ya fallido — verificada, sin código nuevo

El overwrite **ya funciona** sobre una fuente `failed`:

- `source_repository.py:117-124` `_FIND_ACTIVE_BY_NAME_SQL` filtra **solo** por `deleted_at IS NULL` — sin filtro de status. Una fuente `failed` no borrada se devuelve como conflicto.
- `source_repository.py:133-139` `_REPOINT_MANUAL_PAYLOAD_SQL` setea `status = 'queued'` **incondicionalmente**, sin guarda de status previo.

**Costo aceptado y registrado**: `SourceList.tsx:176-217` en una fila `failed` renderiza la razón del fallo (`:190`) y el botón **Eliminar** (`:217`). **No hay afordancia de reintento.** El camino de recuperación existe pero no está señalizado: el usuario tiene que saber que subir el mismo archivo y elegir "Sobreescribir" recupera la fuente. Un botón "Reintentar" queda **explícitamente fuera de alcance**.

## Scope

### In Scope

- **Sanitizador de texto puro** (`str → str`), que elimina `U+0000` y nada más. Función pura, testeable sola, sin dependencias fuera de stdlib.
- **Un único punto de invocación** en `IngestDocumentUseCase.execute()`, inmediatamente después de `parser.parse(raw)` (`ingest_document.py:212`) y antes de `ChunkingService.chunk()` (`:246`).
- **Helper compartido `configure_logging(level)`**, invocado una vez desde **cada uno de los dos composition roots** — el del worker (`worker_settings.py:328-427`) y el de la API (`main.py`).
- **Campo `log_level` en `Settings`** (`api/settings.py`), leído de env, default `INFO`.
- **Gate de regresión sobre el árbol de logging** (no `caplog`): un test que falla hoy y volvería a fallar si el fix se revierte.
- **Recuperación del PDF fallido**: se documenta el procedimiento con el overwrite existente. Cero código.

### Out of Scope

- **Un botón "Reintentar"** en la fila `failed` (decisión cerrada 4; el costo queda registrado arriba).
- **Sanear cualquier otro control C0** más allá de NUL (`\x01`–`\x1F`). Ver *Alternativa rechazada 1*.
- **Formato estructurado/JSON de logs** para correlación con `trace_id` de OTel — ver *Decisiones abiertas 1*.
- **Normalización retroactiva** de chunks ya persistidos: no hay ninguno con NUL, porque el `INSERT` que los habría creado es exactamente el que falla.
- **Reclasificar los fallos `"unknown"` ya existentes en la DB.** El saneo cambia el futuro, no reescribe `config->>'error'` histórico.
- `FIX-1` (marcado `UNVERIFIED` — no se toca por inferencia), `RISK-002`, los 14 informativos diferidos de `source-duplicate-detection`, la desviación de toggles de `bloque-7`, tipos de archivo nuevos.

## Capabilities

### New Capabilities

- `text-sanitization`: la regla de saneo (solo `U+0000`, eliminado), su ubicación como choke point único aguas arriba de las dos escrituras, y la invariante de que ningún `Chunk` que llegue a Postgres u OpenSearch contiene NUL.
- `logging-bootstrap`: `configure_logging(level)`, su invocación desde los dos composition roots, la fuente del nivel (env, default `INFO`), y el gate de regresión sobre el árbol de logging. **Espeja `otel-bootstrap`**, que ya tiene requirements separados por composition root (`otel-bootstrap/spec.md:237`, `:267`) — precedente directo, no invención.

### Modified Capabilities

- `ingestion-pipeline`: `pipeline-descarga-raw-parsea-chunk-persiste` gana un paso de saneo entre parseo y chunking.
- `otel-bootstrap`: `settings-otel-campos-nuevos` es el requirement que gobierna los campos de `Settings` para bootstrap de observabilidad; `log_level` entra ahí o se declara su vecino explícito. **Decisión de `sdd-spec`**, señalada acá para que no quede huérfana.

> `text-parsers` **no** se modifica: los parsers siguen devolviendo lo que extraen. El saneo es responsabilidad del use case, no del parser (ver *Approach 1*).

## Approach

### 1. Sanear en el use case, después del parseo — y el hallazgo que descarta el adapter

| Opción | Pro | Contra |
|---|---|---|
| **Adapter de Postgres** (`chunk_repository.py:68-94`) | Lo más cerca de la restricción real | **DESCARTADO — ver abajo** |
| **Por parser** (3 archivos) | Lo más temprano posible | Triple superficie de mantenimiento; un 4º parser (tipos nuevos, diferido) reintroduce el bug **en silencio** |
| **`ChunkingService`** (`chunking.py:113`) | Embudo único de la salida de todos los parsers | Confunde responsabilidades: su docstring lo enmarca como lógica pura de chunking, no como frontera de higiene de texto |
| **Entidad `Chunk`** (`chunk.py:13-31`) | Invariante en la frontera de tipos | `text` es un `str` plano, no un value object; validar en `__post_init__` de un frozen dataclass es viable pero inconsistente con el resto de los campos, que no validan |
| **Use case, tras `parse()`** (`ingest_document.py:212`) | **Único choke point tras el cual ambas escrituras ven texto idéntico** | Un caller futuro que construya `Chunk` sin pasar por este use case no queda cubierto (riesgo registrado abajo) |

**Por qué se descarta el adapter de Postgres — el hallazgo determinante.** `ingest_document.py:356-373` **también** escribe `chunk.text` a OpenSearch, en el mismo bucle y sobre la misma lista `chunks` (`"text": chunk.text` en `:361`). Sanear solo en el adapter de Postgres dejaría a **OpenSearch indexando el texto crudo** → **divergencia entre las dos tiendas para el mismo chunk id**: la respuesta del RAG citaría un texto distinto según si el hit vino por semántico (pgvector) o por léxico (BM25).

> **Agravante verificado**: la escritura a OpenSearch está envuelta en un `try/except` best-effort deliberado (`:374-380`, B8 — degrada a pgvector-only sin tirar la ingesta). Es decir, una divergencia introducida ahí **no fallaría el job**: quedaría silenciosa. Sanear en el adapter no solo dividiría el texto, lo dividiría sin dejar rastro.

**Consecuencia**: la regla 2 no es preferencia de estilo. Es la única forma de que las dos escrituras vean el mismo `str`.

### 2. Un helper, dos composition roots — asimétricos

`configure_logging(level)` es una función; los puntos de invocación son **dos y no son simétricos**:

| Proceso | Composition root | Ubicación real |
|---|---|---|
| Worker | `_worker_startup` (`worker_settings.py:328`) | Dentro de la corrutina de startup, junto a `configure_otel` (`:347`) |
| API | `api/main.py` | **A nivel de módulo** (`main.py:95`), no dentro de `lifespan` |

> **Corrección a la exploración**: la exploración dice *"el startup/lifespan de `api/main.py`"* (`exploration.md:104`). Verificado: `configure_otel(app)` está en `main.py:95`, a **nivel de módulo**, después de `add_middleware` y antes de `include_router`; `lifespan` (`:29-63`) solo construye engine/sessionmaker/pool de arq y **no** llama a `configure_otel`. La distinción importa: el logging tiene que estar configurado antes de que corra cualquier `logger.info` de import-time o de arranque, así que el sitio de la API es el módulo, no el lifespan. `sdd-design` debe fijar el orden exacto respecto de `configure_otel`.

Que la función sea compartida y los sitios distintos es exactamente el patrón que `otel-bootstrap` ya estableció con dos requirements separados (`:237` API, `:267` worker). **Un fix parcial (solo worker) deja viva la misma clase de bug** en `sources.py:479,1121,1144`, así que ambos sitios entran en este cambio.

### 3. `configure_logging` debe configurar root, no `mobeats_kb`

La causa raíz no es que `mobeats_kb.*` tenga el nivel mal: es que **no hay handler en ninguna parte de su cadena de ancestros**. Configurar solo el logger `mobeats_kb` funcionaría pero dejaría a cualquier librería tercera igual de muda. Configurar root con un `StreamHandler` a stdout cubre `mobeats_kb.*` por propagación y no toca los `dictConfig` de arq ni de uvicorn, que declaran sus propios handlers sobre sus namespaces.

> **Restricción**: `configure_logging` debe ser **idempotente** (mismo contrato que `configure_otel`, `otel-bootstrap/spec.md:206`). En la API el módulo puede importarse más de una vez bajo ciertos runners; agregar un handler por invocación duplicaría cada línea de log.

### 4. La trampa del test — requisito nombrado, no detalle

**Un test con `caplog` prueba que la LLAMADA ocurrió, nunca que el record se EMITE**, porque `caplog` adjunta su propio handler al logger y **sortea la configuración real del proceso**. `tests/unit/test_bge_token_counter.py:~301-325` hace exactamente eso, y **pasa** — mientras el log correspondiente está ausente en producción. Así embarcó `RESIL-005`: suite verde, log silencioso. Este proyecto ya pagó esa lección una vez.

El gate de regresión **debe** afirmar sobre el árbol de logging:

1. Resetear los handlers del logger root.
2. Llamar a la función de composition root bajo test.
3. Verificar `logging.getLogger("mobeats_kb.…").getEffectiveLevel() <= logging.INFO`.
4. Verificar que existe un handler **en el logger o en algún ancestro**.

Ese test **falla hoy** y volvería a fallar si el fix se revierte. Un test con `caplog` no cumple ninguna de las dos condiciones. Bajo Strict TDD, este es el test que va primero.

### 5. ¿Hace falta un centinela nuevo en `_failure_code`? — **Sí, y por defensa en profundidad**

| Postura | Argumento |
|---|---|
| **No agregarlo** | Si el saneo elimina el crash de raíz, no queda nada nuevo que clasificar. Todo centinela nuevo es un apareamiento manual más entre `sources.py` y `SourceList.tsx`, y nada lo impone (documentado en `sources.py:280-286`, `SourceList.tsx:94-100`) |
| **Agregarlo** ✅ | El saneo cierra la causa **conocida**, no la **clase**. Postgres rechaza texto por más de un motivo, y hoy **cualquier** rechazo del `INSERT` cae al mismo `"unknown"` con la copy que no sugiere ninguna acción. El valor no está en clasificar el NUL —que ya no va a llegar— sino en que el **próximo** fallo de persistencia no se presente como "error inesperado" |

**Decisión: se agrega un centinela para el fallo de persistencia de chunks.** Esto convierte el `"unknown"` reportado en el incidente en una clase nombrada, **independientemente** de que el saneo evite el caso NUL. Requiere tocar **los dos archivos del par**:

- **Productor**: `api/routers/sources.py` — `_failure_code()` (`:290-309`) + el prefijo centinela.
- **Consumidor**: `apps/frontend/components/molecules/SourceList.tsx` — `FAILURE_REASON_COPY` (`:101-109`).

> **CORREGIDO 2026-08-13 — el `try/except` alrededor de `persist_chunks` NO va, y el patrón de
> `parse_failed` NO es aplicable.** La versión original de esta decisión decía *"con `try/except`
> alrededor de `persist_chunks` (`:336`) — el mismo patrón que ya existe para `parse_failed`"*. El
> diseño lo refutó y el orquestador lo verificó en tres eslabones:
>
> 1. **La transacción la abre el worker, no el use case** — `infrastructure/workers/ingest.py:196-197`
>    (`async with session.begin()`). Un `except` interno que retorne **no revierte nada: commitea.**
>    Y esto **ya está documentado en el propio archivo**, en el comentario de Fence B
>    (`ingest_document.py:291-301`): *"abortar retorna temprano SIN levantar excepción y el
>    `session.begin()` del caller commitea normalmente"*.
> 2. **Tras un `INSERT` fallido asyncpg deja la transacción abortada**, así que un
>    `update_source_status` interno reventaría con `InFailedSQLTransaction`. `parse_failed` **sí**
>    puede escribir el status porque falla **antes** de tocar la DB (`ingest_document.py:227`). Esa
>    es exactamente la diferencia que hacía inaplicable la analogía.
> 3. **`ingest.py:270-288` ya hace lo correcto**: loguea, abre una transacción independiente
>    (`:272-279`) y **re-levanta al dead-letter** (`:288`).
>
> **El centinela se produce en `ingest.py:278`** — el único sitio con una conexión limpia. El objetivo
> de esta decisión se cumple igual. `sdd-spec` debe redactar el requirement sobre `ingest.py`, no
> sobre el use case.
>
> Se registra en lugar de reescribirse en silencio porque la analogía era **plausible** —el patrón
> existe, el nombre calza, el archivo es el mismo— y es el tipo de razonamiento por parecido que
> produce un defecto que ningún test detecta: el `except` habría "funcionado" y commiteado datos
> corruptos.

> Sin la mitad del consumidor, el código nuevo degrada en silencio a `GENERIC_FAILURE_REASON` — o sea, el cambio no arregla nada de lo que motivó el proposal.

## Alternativas rechazadas

**1. Sanear todo el rango de controles C0 (`\x01`–`\x1F`), no solo NUL.** Rechazada. Es la hipótesis atractiva —"endurecer de una vez"— y es la incorrecta acá: NUL es el único carácter que Postgres rechaza y el único con incidente reproducido. Los otros controles C0 son feos pero **inocuos** para la persistencia. Sacarlos sin incidente sería **alterar silenciosamente el contenido de documentos de clientes** — texto que el RAG va a citar textualmente después. El costo de la decisión equivocada no es simétrico: un NUL de más rompe un `INSERT` (ruidoso, recuperable); un `\x0B` eliminado de más corrompe una cita a un documento del cliente (silencioso, no detectable). **No es trabajo futuro con checkbox: es una decisión de producto tomada en contra.** Si aparece un incidente con otro carácter, ese incidente es el que abre el cambio.

**2. Un endpoint o botón de reintento para las fuentes `failed`.** Rechazada para este cambio. El overwrite existente ya cubre el caso funcional (verificado arriba). Un botón sería mejor UX, pero es superficie nueva de API/UI para un cambio cuyo objetivo es cerrar un modo de falla y recuperar la observabilidad.

**3. Fix de logging solo en el worker.** Rechazada. Deja intacto el hueco idéntico de la API y con él la mitad exitosa del rastro de auditoría del borrado (`sources.py:1121,1144`).

## Affected Areas

| Área | Impacto | Cambio |
|---|---|---|
| `application/services/` (sanitizador) | New | Función pura `str → str`, elimina `U+0000` |
| `application/use_cases/ingest_document.py` | Modified | Invocación del saneo tras `:212`. **NADA más** — ver la corrección de arriba: el `try/except` alrededor de `persist_chunks` queda descartado por la frontera transaccional |
| `infrastructure/workers/ingest.py` | Modified | El prefijo centinela se produce acá (`:278`), el único sitio con conexión limpia y transacción propia |
| `api/settings.py` | Modified | Campo `log_level`, default `INFO` |
| Helper `configure_logging` | New | Idempotente; configura root con handler a stdout |
| `api/main.py` | Modified | Invocación a nivel de módulo (junto a `configure_otel`, `:95`) |
| `infrastructure/adapters/queue/worker_settings.py` | Modified | Invocación en `_worker_startup` (junto a `configure_otel`, `:347`) |
| `api/routers/sources.py` | Modified | Centinela nuevo en `_failure_code` (`:290-309`) |
| `molecules/SourceList.tsx` | Modified | Clave nueva en `FAILURE_REASON_COPY` (`:101-109`) |

## Limitaciones aceptadas (explícitas, no omisiones)

| Limitación | Por qué se acepta | Efecto visible |
|---|---|---|
| **La fila `failed` no ofrece "Reintentar"** | Decisión cerrada 4. El overwrite existente ya recupera la fuente | El camino existe pero **no está señalizado**: el usuario tiene que saber que debe re-subir y elegir "Sobreescribir" |
| **El saneo cubre el use case, no la entidad** | La invariante vive en el flujo, no en el tipo | Un caller futuro que construya `Chunk` fuera de `IngestDocumentUseCase` reintroduce el bug. Mitigación: es el único caller de producción hoy |
| **Los controles C0 distintos de NUL siguen pasando** | Alternativa rechazada 1 | Texto con `\x0B`/`\x1F` se indexa tal cual. Es el estado actual, deliberadamente conservado |
| **Los `"unknown"` históricos siguen siendo `"unknown"`** | El saneo no reescribe `config->>'error'` pasado | El PDF del incidente, tras recuperarse por overwrite, queda `completed`; las filas `failed` viejas no cambian de copy |
| **Formato de log plano, sin `trace_id`** | Decisión abierta 1, supuesto en vigor | Los logs se emiten pero no se correlacionan automáticamente con las trazas de SigNoz (PRD §7.1 parcialmente satisfecho) |

## Lo que este cambio NO hace

No agrega un botón "Reintentar". No sanea ningún carácter distinto de `U+0000`. No cambia el comportamiento de los parsers. No reescribe chunks ni diagnósticos ya persistidos. No reclasifica los `"unknown"` históricos. No toca `FIX-1`, `RISK-002` ni los 14 informativos diferidos. No habilita tipos de archivo nuevos. No implementa logs estructurados ni correlación con `trace_id`. **No garantiza que ningún `INSERT` de chunks vuelva a fallar** — cierra la causa conocida y hace que la próxima se reporte con una clase nombrada en lugar de "error inesperado".

## Risks

| Riesgo | Prob. | Mitigación |
|---|---|---|
| El fix de logging embarca con suite verde y ausente en producción (repetir `RESIL-005`) | **Alta** si no se controla | Gate de regresión sobre el árbol de logging, **prohibido `caplog`** (*Approach 4*). Requisito nombrado en el spec, no nota de diseño |
| Se sanea en el adapter de Postgres y OpenSearch indexa crudo → divergencia entre tiendas para el mismo chunk id, **silenciosa** por el `try/except` best-effort de `:374` | Media | Invariante declarada (regla 2 + *Approach 1*); un test que afirme que el texto que llega a **ambos** puertos es el mismo |
| Se agrega el centinela en el productor y se olvida el consumidor | Media | El apareamiento es manual y nada lo impone. Ambos archivos entran en la misma unidad de trabajo; ambos comentarios (`sources.py:280-286`, `SourceList.tsx:94-100`) lo advierten |
| `configure_logging` no idempotente duplica cada línea de log | Media | Contrato de idempotencia explícito, espejando `configure_otel` (`otel-bootstrap/spec.md:206`) |
| Configurar root pisa los handlers de arq/uvicorn y **pierde** logs que hoy sí se ven | Baja | Agregar handler a root sin `dictConfig` global; arq y uvicorn declaran handlers propios sobre sus namespaces y no dependen de root |
| El volumen de `INFO` en producción crece de golpe (hoy es cero) | Baja | `log_level` por env permite subir a `WARNING` sin redeploy de código |
| Un `try/except` alrededor de `persist_chunks` enmascara fallos que hoy propagan al dead-letter | Media | Debe **re-levantar** tras marcar el status, o replicar exactamente el contrato de `parse_failed` (`:227-230`). Decisión de `sdd-design` |

## Rollback Plan

**Sin migración.** No se agregan ni modifican columnas ni índices; revertir es revertir código.

| Pieza | Reversibilidad |
|---|---|
| Sanitizador + invocación | Total. El texto sin NUL que ya se persistió sigue siendo válido |
| `configure_logging` + `log_level` | Total. Revertir devuelve el estado mudo actual; ningún dato depende de los logs |
| Centinela de `_failure_code` | Total, y **desacoplada**: el frontend viejo con backend nuevo degrada a `GENERIC_FAILURE_REASON` (el comportamiento actual); el backend viejo con frontend nuevo nunca emite el código. Ninguno rompe |

**No reversible por código**: las fuentes recuperadas vía overwrite antes del revert ya tienen `version` incrementado y chunks viejos soft-deleteados (`deleted_at` no-NULL, recuperables por SQL) — comportamiento existente de la rama de re-ingesta, no introducido acá.

## Dependencies

Ninguna nueva. Solo stdlib (`str`, `logging`). El sanitizador satisface los 3 contratos de import-linter (`pyproject.toml:180-260`) en cualquier capa, así que **import-linter no es restricción decisiva** para su ubicación — la decisión la dicta la regla 2, no la arquitectura de imports.

## Success Criteria

- [ ] Un documento con `U+0000` (PDF, DOCX **y** TXT) se ingesta completo: la fuente termina `completed`, sin fallo de persistencia.
- [ ] El texto que llega a `persist_chunks` y el que llega a `_search_port.index` son **idénticos** — un solo saneo, aguas arriba de ambos.
- [ ] Ningún carácter distinto de `U+0000` se modifica: un texto con `\x0B`, `\x1F` o `\t` pasa **byte-idéntico**.
- [ ] Los tres parsers siguen devolviendo lo que extraen: sus tests existentes quedan verdes **sin modificarse**.
- [ ] Tras llamar al composition root del **worker**, `logging.getLogger("mobeats_kb.x").getEffectiveLevel() <= logging.INFO` y existe un handler en el logger o en un ancestro.
- [ ] Idem tras llamar al composition root de la **API**.
- [ ] El gate de logging **no usa `caplog`** y **falla** si se quita la llamada a `configure_logging`.
- [ ] `configure_logging` invocada dos veces no duplica handlers ni líneas de log.
- [ ] `log_level` se lee de env y su default es `INFO`.
- [ ] Un fallo de persistencia de chunks se clasifica con el centinela nuevo, **no** como `"unknown"`, y `SourceList` muestra copy específica — **no** `GENERIC_FAILURE_REASON`.
- [ ] El PDF del incidente se recupera con el overwrite existente, **sin código nuevo de recuperación**.
- [ ] `task backend:test` y `npm test` verdes; `uv run lint-imports` sigue pasando 3/3 contratos.

## Decisiones abiertas

**1. ¿Formato plano o estructurado/JSON para correlacionar con el `trace_id` de OTel?** → **Supuesto en vigor: plano. NO resuelto desde el código.**

La exploración lo marcó `UNVERIFIED` (`exploration.md:110`) y **no se puede saldar leyendo el repo**: no existe convención de formato de log en el proyecto (una sola llamada a `basicConfig`, en un script standalone), así que no hay precedente que seguir ni contradecir. **Lo digo llanamente: esto es un supuesto, no un hallazgo.**

- **Supuesto**: formato plano, sin `trace_id`. Recupera la observabilidad perdida con la superficie mínima.
- **Tensión registrada**: el PRD §7.1 (`prd:385`) pide *"logs correlacionados"* explícitamente. El formato plano satisface *"los logs se emiten"* pero **no** *"correlacionados"*.
- **Costo de diferirlo**: bajo. Agregar el formatter estructurado después es un cambio localizado en `configure_logging`, sin tocar ningún call site.
- **Recomendación**: embarcar plano ahora y abrir la correlación como cambio propio, junto al resto del trabajo de SigNoz. Si `sdd-design` encuentra que el auto-instrumentor de OTel ya inyecta `trace_id` en los records —lo que haría que el formato estructurado sea casi gratis— debe **escalarlo** en lugar de asumir el supuesto de acá.

**2. ¿El `try/except` nuevo alrededor de `persist_chunks` re-levanta o retorna?** → **Decisión de `sdd-design`, no se asume acá.**

`parse_failed` marca el status y **retorna `None`** (`:227-230`), lo que —según el comentario de `RESIL-003` en `:219-225`— evita deliberadamente el handler externo de `ingest.py`. Un fallo de persistencia es distinto: hay una transacción que debe rollbackear. Replicar el patrón de `parse_failed` sin analizar la transacción podría dejar la txn en estado indefinido o suprimir el dead-letter. **Se señala como riesgo (tabla arriba) en lugar de decidirse por analogía.**
