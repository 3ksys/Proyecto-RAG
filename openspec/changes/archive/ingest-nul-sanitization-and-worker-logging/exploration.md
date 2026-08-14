# Exploration: ingest-nul-sanitization-and-worker-logging

| Campo | Valor |
|---|---|
| Cambio | `ingest-nul-sanitization-and-worker-logging` |
| Fase | exploración (read-only) |
| Fecha | 2026-08-13 |
| Artifact store | hybrid — espejo de Engram `sdd/ingest-nul-sanitization-and-worker-logging/explore` |

**Dos preocupaciones, un cambio.** Van juntas porque la segunda hace **verificable** a la primera: el saneo toca el pipeline de ingesta, y hoy el worker está mudo.

## Decisiones cerradas por el usuario (2026-08-13)

1. **Saneo: SOLO NUL (`0x00`).** Es el único que Postgres rechaza y el único con incidente reproducido. Los otros controles C0 son feos, no rompen nada, y sacarlos sin incidente sería cambiar silenciosamente contenido de documentos de clientes.
2. **Recuperación del PDF ya fallido: con el overwrite existente.** Cero código nuevo. Costo aceptado: la fila `failed` solo ofrece **Eliminar**, así que el camino no está señalizado — hay que saberlo. Un botón "Reintentar" queda fuera de alcance.

---

## Concern A — los NUL bytes rompen el `INSERT INTO chunks` y se clasifican como `"unknown"`

### La cadena verificada

```
infrastructure/parsers/pdf_parser.py:53-56      page.extract_text() → "\n".join(pages)   SIN SANEAR
infrastructure/parsers/docx_parser.py:41-43                                              SIN SANEAR
infrastructure/parsers/txt_parser.py:70,79      raw.decode(encoding, errors="replace")   SIN SANEAR
        ↓
application/use_cases/ingest_document.py:212    text = parser.parse(raw)
        ↓  (el try/except de :213-230 envuelve SOLO parse(); los parsers NO levantan por NUL)
application/use_cases/ingest_document.py:246    chunk_texts = self._chunking.chunk(text, language)
        ↓
application/services/chunking.py:113-190        split puro de str, sin validación
        ↓
application/use_cases/ingest_document.py:255-270  Chunk(...) — frozen dataclass, sin __post_init__
        ↓
application/use_cases/ingest_document.py:336    persist_chunks(chunks, version=...)
        ↓
infrastructure/persistence/postgres/chunk_repository.py:96-106   INSERT ... ← Postgres rechaza 0x00
```

**No es un problema de PDF.** Los tres parsers pueden acarrear NUL; el TXT incluso lo pasa a través de `errors="replace"`, que reemplaza bytes inválidos pero **no** el NUL, que es UTF-8 válido.

### Por qué se clasifica como `"unknown"`

El `try/except` de `ingest_document.py:210-230` envuelve **solo** `parser.parse(raw)`. Los parsers no levantan por NUL: lo devuelven como texto ordinario. Así que el byte sobrevive esa guarda y revienta después, dentro de `persist_chunks` — **fuera** de todo `try/except` de este use case. El string que el handler externo escribe en `config->>'error'` no matchea ninguno de los centinelas de `_failure_code` (`api/routers/sources.py:301-309`), y cae a `"unknown"` (`:309`).

### Dónde sanear — y el hallazgo que descarta una opción

| Opción | Pro | Contra |
|---|---|---|
| **Por parser** (3 archivos) | Lo más temprano posible | Triple superficie de mantenimiento; un 4º parser (el cambio de tipos de archivo, diferido) reintroduce el bug en silencio |
| **`ChunkingService`** (`chunking.py:113`) | Es el embudo único por donde pasa la salida de todos los parsers | Confunde responsabilidades — su docstring lo enmarca como lógica pura de chunking, no como frontera de higiene de texto |
| **Entidad `Chunk`** (`domain/entities/chunk.py:13-31`) | Invariante en la frontera de tipos: ningún `Chunk` podría existir con un NUL | `text` es un `str` plano, no un value object; validar en `__post_init__` de un frozen dataclass es viable pero inconsistente con el resto de los campos, que no validan |
| **Adapter de repositorio** (`chunk_repository.py:68-94`) | Lo más cerca de la restricción real | **DESCARTADO — hallazgo del explore** |

**Por qué se descarta el adapter, verificado por el orquestador**: `ingest_document.py:356-373` **también** escribe `chunk.text` a OpenSearch, en el mismo bucle y sobre la misma lista `chunks` (`"text": chunk.text` en `:361`). Sanear solo en el adapter de Postgres dejaría a **OpenSearch indexando el texto crudo** → divergencia entre las dos tiendas para el mismo chunk id. Es un riesgo que no estaba en el brief original.

> **AGRAVANTE (hallazgo de `sdd-propose`, verificado): la divergencia sería SILENCIOSA.** Ese bloque
> de indexación está envuelto en un `except Exception` con degradación best-effort deliberada
> (`ingest_document.py:374-380`, decisión B8: degrada a pgvector-only en lugar de fallar el job).
> El `warning` se emite **solo si la indexación revienta** — no si indexa contenido distinto.
>
> Consecuencia: una divergencia introducida por sanear a nivel de adapter **no fallaría el job y no
> dejaría rastro**. Postgres tendría una versión del texto y el índice otra, indefinidamente, y el
> RAG podría devolver citas que no coinciden con lo almacenado. Eso convierte "sanear una sola vez,
> aguas arriba de ambas escrituras" de preferencia de estilo en **invariante de corrección**, y exige
> un test que afirme que ambos puertos reciben el MISMO texto.

**Punto recomendado**: sanear inmediatamente después de `parser.parse(raw)` (`ingest_document.py:212`), antes de `ChunkingService.chunk()` (`:246`). Es el único choke point tras el cual **ambas** escrituras — Postgres y OpenSearch — ven texto idéntico. Sin duplicación por parser y sin injertar responsabilidades en el chunking.

### Independencia del storage key — confirmada

`build_raw_storage_key(org_id, source_id, filename)` (`application/services/upload_policy.py:131-148`) toma exactamente esos tres argumentos y **nunca** toca texto de chunk ni hash alguno. El saneo de texto es completamente independiente de la invariante I-2 / `canonical_key`. Verificado directamente.

### El reintento — verificado en backend, sin señalización en frontend

**El overwrite YA funciona sobre una fuente `failed`:**
- `source_repository.py:117-124` `_FIND_ACTIVE_BY_NAME_SQL` filtra solo por `deleted_at IS NULL` — **sin filtro de status**. Una fuente `failed` (no borrada) se devuelve como `conflicting`.
- `source_repository.py:133-139` `_REPOINT_MANUAL_PAYLOAD_SQL` setea `status = 'queued'` incondicionalmente, sin guarda de status previo.

**Pero no está señalizado**: `SourceList.tsx:176-217` en una fila `failed` renderiza la razón del fallo (`failureReasonFor`, `:190`) y el botón **Eliminar** (`:217`). No hay reintento. El usuario tiene que saber que subir el mismo archivo y elegir "Sobreescribir" recupera la fuente. **Costo aceptado por decisión 2.**

### El par productor/consumidor del `failure_code`

- **Productor**: `api/routers/sources.py:290-309` `_failure_code()` — conjunto cerrado.
- **Consumidor**: `apps/frontend/components/molecules/SourceList.tsx:101-109` `FAILURE_REASON_COPY`.

El apareamiento es **manual** y nada lo impone (documentado en `sources.py:280-286` y `SourceList.tsx:94-100`).

**Nota de diseño**: si el saneo elimina el crash de raíz, **puede que no haga falta un código nuevo**. Decisión de la fase de diseño, no de acá.

---

## Concern B — el worker (y la API) descartan todo `INFO`

### El mecanismo, confirmado a nivel de librería

```
arq/cli.py:39-45        logging.config.dictConfig(default_log_config(verbose))   # ANTES de on_startup
arq/logs.py:12-20       'loggers': {'arq': {'handlers': ['arq.standard'], 'level': 'INFO'}}
```

`dictConfig` **nunca toca root ni `mobeats_kb.*`**. El chart pasa `command: ["arq", "mobeats_kb.infrastructure.workers.main.WorkerSettings"]` (`charts/mobeats-kb/templates/worker-deployment.yaml:28`) sin `--custom-log-dict`, así que ese default corre sin modificar.

En todo `apps/backend/src` hay **una sola** llamada a `basicConfig`/`dictConfig`: `infrastructure/workers/backfill_search_index.py:49`, un script standalone que el CLI de arq nunca invoca.

Resultado: un `logger.info` de `mobeats_kb.*` no tiene handler propio, propaga a un root sin handler, y cae en `logging.lastResort` — **que solo emite WARNING o superior**.

### La API tiene el mismo hueco

`Dockerfile:91` → `CMD ["uvicorn", "mobeats_kb.api.main:app", ...]`, sin `--log-config`. Y `uvicorn/config.py:69-100` `LOGGING_CONFIG` configura solo los loggers `uvicorn*`. Mismo patrón, mismo hueco.

Ya está documentado independientemente en `docs/architecture/estado-actual.md:627`, descubierto porque el `logger.info` del `put_object` del overwrite (`api/routers/sources.py:479`) desapareció en producción.

**Un solo fix puede servir a los dos procesos** si vive en un helper compartido (`configure_logging(level)`) invocado una vez desde cada composition root: `_worker_startup` (`infrastructure/adapters/queue/worker_settings.py:328-427`, que ya cablea OTel en `:347`) y **el nivel de módulo de `api/main.py`**. Son composition roots distintos; la función puede ser la misma.

> **CORREGIDO 2026-08-13 (hallazgo de `sdd-propose`, verificado por el orquestador).** Esta línea
> decía *"el startup/lifespan de `api/main.py`"* y era **incorrecta**. `configure_otel(app)` está en
> `main.py:95`, a **nivel de módulo** — después de `add_middleware(CORS)` y antes de
> `register_exception_handlers`/`include_router`. El `lifespan` (`main.py:29-63`) solo construye
> engine, sessionmaker y el pool de arq: **nunca** llama a `configure_otel`.
>
> No es pedantería: el logging tiene que configurarse **antes** de que corra cualquier `logger.info`
> de import time o de arranque. Si el sitio fuera el `lifespan`, llegaría tarde. Los dos composition
> roots son **asimétricos** —módulo en la API, hook de startup en el worker— y el diseño tiene que
> fijar el orden exacto relativo a `configure_otel` en lugar de asumir una simetría que no existe.

### Nivel y formato — no hay convención

`api/settings.py` **no tiene** campo `log_level` hoy (cero matches). Habría que agregarlo, leído de env, con default `INFO` — que es el default de arq y de uvicorn, así que el comportamiento queda consistente entre los tres namespaces.

`UNVERIFIED`: si se quiere formato estructurado/JSON para correlacionar con el `trace_id` de OTel. Pregunta de diseño.

### LA TRAMPA — y por qué es un requisito nombrado, no un detalle

`tests/unit/test_bge_token_counter.py:~301-325` usa `caplog.at_level(...)` para afirmar que los `logger.info` de la rama del tokenizer disparan. **Y pasan.** Pero `caplog` funciona **adjuntando su propio handler** al logger durante el test, sorteando la configuración real del proceso.

Por eso `RESIL-005` embarcó con test verde y log silencioso en producción.

**Un test que fallaría si la configuración se quita NO puede usar `caplog`.** Tiene que afirmar sobre el **árbol de logging**: resetear los handlers, llamar a la función de composition root bajo test, y verificar que `logging.getLogger("mobeats_kb.…").getEffectiveLevel() <= logging.INFO` **y** que existe un handler en el logger o en un ancestro. Eso falla hoy y volvería a fallar si el fix se revierte.

Esta distinción —afirmar el árbol de configuración contra afirmar el call site— es **el gate de regresión real** y debe ser un requisito nombrado en el diseño.

### El payoff: `logger.info` hoy perdidos

- `infrastructure/workers/ingest.py:296,309` — la confirmación terminal de **cada** job de ingesta, éxito y aborto por carrera de borrado.
- `infrastructure/tokenizers/bge_token_counter.py:110,116` — la sonda de rama del tokenizer (`RESIL-005`).
- `api/routers/sources.py:479` — `put_object` OK: la única confirmación positiva de que un archivo subido llegó a S3.
- `api/routers/sources.py:1121,1144` — purga de OpenSearch OK y purga de S3 OK: **toda la mitad exitosa del rastro de auditoría del borrado**. El camino de falla ya loguea en `error`/`warning`.
- `infrastructure/adapters/queue/worker_settings.py:426,434` — arranque y apagado del worker.

---

## Restricciones verificadas

- **import-linter**: 3 contratos (`pyproject.toml:180-260`). Un sanitizador necesita solo `str`/`re` de stdlib, así que satisface los 3 contratos en cualquiera de las 4 capas. **No es restricción decisiva** para dónde ubicarlo.
- **`sources.config` / `api_key`**: ninguna de las dos preocupaciones lee `config` ni consulta `sources`. Sin queries nuevas.
- **Diferidos intactos**: `FIX-1` (UNVERIFIED, no tocar por inferencia), `RISK-002`, los 14 informativos, la desviación de toggles de `bloque-7`.

## Riesgos

- **A**: sanear en el adapter de Postgres sin considerar el path de OpenSearch produce divergencia de texto entre las dos tiendas para el mismo chunk id. Cualquier implementación tiene que sanear **una vez, aguas arriba de ambas escrituras**.
- **B**: configurar logging solo desde `_worker_startup` arregla el worker y deja el hueco idéntico de la API. Un fix parcial deja viva la misma clase de bug (`logger.info` silencioso en `api/routers/sources.py`).
- **B**: si el trabajo TDD usa un test con `caplog` en lugar de afirmar el árbol de configuración, el fix puede embarcar con suite verde y estar ausente en producción — repitiendo `RESIL-005` exactamente.

## Correcciones al brief del orquestador

- El string exacto `CharacterNotInRepertoireError` **no está registrado en el repo**. Es consistente con el error conocido de Postgres/asyncpg para esta clase de falla, pero tratarlo como observación en vivo del orquestador, no como hecho verificable en el repo.
- Todo lo demás del brief se verificó exactamente como estaba enunciado — incluido el mecanismo a nivel de librería (`arq/cli.py:45`, `arq/logs.py:12-20`, `uvicorn/config.py:69-100`) que el brief **no** citaba y que explica el síntoma por completo.
