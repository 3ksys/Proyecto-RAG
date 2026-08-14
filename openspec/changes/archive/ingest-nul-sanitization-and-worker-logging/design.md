# Design: Saneo de NUL en la ingesta y configuración de logging en los composition roots

## Technical Approach

Tres piezas, un solo cambio: (1) una función pura `sanitize_text` invocada **una vez** en `IngestDocumentUseCase.execute()` entre parseo y chunking; (2) `configure_logging(level)` compartida, invocada desde los **dos** composition roots asimétricos; (3) un centinela nuevo de persistencia en el par `_failure_code`/`FAILURE_REASON_COPY`.

El orden de entrega es **logging primero**: es lo que hace observable al saneo (`ingest.py:296` es el único testigo en producción de que un job terminó bien).

---

## D1 — El choke point del saneo: tras `parse()`, en el use case

**Elegido**: `ingest_document.py:212`, inmediatamente después de `text = parser.parse(raw)` y antes del guard de `:232`.

| Opción | Veredicto |
|---|---|
| Adapter Postgres (`chunk_repository.py:96-106`) | **Descartada por corrección** — ver invariante abajo |
| Por parser (×3) | Descartada: triple superficie; un 4º parser reintroduce el bug en silencio |
| `ChunkingService` (`chunking.py:113`) | Descartada: su docstring la enmarca como lógica pura de chunking, no como frontera de higiene |
| Entidad `Chunk` (`chunk.py:13-31`) | Descartada: `text` es `str` plano; validar en `__post_init__` es inconsistente con los demás campos, que no validan |
| **Use case tras `parse()`** ✅ | Único punto tras el cual **ambas** escrituras ven el mismo `str` |

### INVARIANTE DE CORRECCIÓN (I-NUL-1) — nombrada, no estilística

> **Ambas tiendas reciben texto byte-idéntico para el mismo `chunk id`.**

Verificado: `ingest_document.py:336` escribe `chunk.text` a Postgres y `:361` escribe el **mismo** `chunk.text` a OpenSearch, en el mismo bucle sobre la misma lista `chunks`. Sanear en el adapter de Postgres rompería la invariante, y **el bloque de OpenSearch está envuelto en un `except Exception` best-effort deliberado (`:374-380`, B8)**: la divergencia **no fallaría el job y no dejaría rastro**. Postgres tendría un texto y el índice otro, indefinidamente, con el RAG capaz de citar lo que no está almacenado.

Sanear una sola vez aguas arriba de ambas escrituras es la única forma de satisfacer I-NUL-1. El adapter queda descartado **por corrección, no por estilo**.

### Si el saneo vacía el texto

El saneo se coloca **ANTES** del guard existente `if not text or not text.strip()` (`:232-243`). Un documento cuyo contenido era solo NUL cae por ese camino ya probado → `status="failed"`, `error_message="No text extracted from document"` → `_failure_code` devuelve `no_text_extracted` (`sources.py:303-304`) → copy específica ya existente en `SourceList.tsx:104-105`. **Cero código nuevo y cero clase de fallo nueva.** Colocar el saneo después del guard dejaría pasar un texto vacío a `chunk()`.

---

## D2 — Casa y firma del sanitizador

**Elegido**: `application/services/text_sanitization.py`, función pura a nivel de módulo.

```python
NUL = "\x00"

def sanitize_text(text: str) -> str:
    """Elimina U+0000. Ningún otro carácter se modifica."""
    return text.replace(NUL, "")
```

- **Capa**: `application/services/` ya aloja funciones puras del mismo tipo (`upload_policy.py`, `source_naming.py`). El use case importa de ahí hoy (`build_raw_storage_key`, `ingest_document.py:197`).
- **Función, no método**: sin estado, sin dependencias, sin inyección. Testeable sola.
- **`str.replace`, no `re`**: un solo carácter literal; `re` no aporta nada.
- **import-linter no decide esto.** Los 3 contratos (`pyproject.toml:180,191,247`) se satisfacen en cualquier capa porque el sanitizador solo necesita `str` de stdlib. Lo digo explícitamente para que nadie invoque la arquitectura de imports como justificación: la decisión la dicta I-NUL-1 (dónde se invoca) y la convención de la capa (dónde vive).

---

## D3 — Contrato de `configure_logging()`

**Casa**: `api/telemetry.py` (junto a `configure_otel`, mismo módulo de bootstrap de observabilidad, mismo importador desde el worker vía import local) — **o** `api/logging_config.py` si `sdd-tasks` prefiere separar responsabilidades. Recomendación: **`api/logging_config.py`**, porque `telemetry.py` importa el SDK de OTel a nivel de módulo y el logging debe poder configurarse sin arrastrar ese costo.

```python
def configure_logging(level: str | None = None) -> None:
    """Configura el logger ROOT con un StreamHandler a stdout. Idempotente."""
```

| Aspecto | Decisión | Por qué |
|---|---|---|
| **Qué logger** | **root**, no `mobeats_kb` | La causa raíz no es el nivel: es que **no hay handler en ninguna parte de la cadena de ancestros**, así que los records caen en `logging.lastResort`, que solo emite WARNING+. Root cubre `mobeats_kb.*` por propagación y también a las librerías terceras hoy mudas |
| **Idempotencia** | Flag de módulo `_LOG_CONFIGURED` + `threading.Lock`, espejando `configure_otel` (`telemetry.py:42-43`, spec `otel-bootstrap:206-216`) | En tests **ambos** composition roots corren en el mismo proceso. Sin el guard, cada invocación agrega un handler y **duplica cada línea** |
| **Mecanismo** | `logging.getLogger().addHandler(...)` + `setLevel(...)`. **NUNCA `dictConfig`** | `dictConfig` global es el único mecanismo que podría pisar los handlers de arq/uvicorn |
| **Nivel** | `Settings.log_level: str = "INFO"` (nuevo, `api/settings.py`) | Coincide con el default de arq y uvicorn: los tres namespaces se comportan igual. Permite subir a `WARNING` por env sin redeploy |
| **Formato** | Plano (`%(asctime)s %(levelname)s %(name)s %(message)s`) | Supuesto en vigor (ver *Decisión abierta 1*) |

### Coexistencia con arq y uvicorn — el mecanismo exacto

`arq/logs.py:12-20` y `uvicorn/config.py:69-100` llaman `dictConfig` con `disable_existing_loggers: False` y declaran handlers **sobre sus propios namespaces** (`arq`, `uvicorn*`), nunca sobre root. Consecuencia precisa en ambas direcciones:

- **Ellos no nos pisan**: `disable_existing_loggers: False` significa que nuestro handler en root sobrevive a su `dictConfig`, corra antes o después.
- **Nosotros no los pisamos**: no llamamos `dictConfig`, así que sus handlers de namespace quedan intactos.
- **Efecto colateral aceptado**: `arq` y `uvicorn*` no setean `propagate: False`, así que sus records **también** subirán a root y se emitirán **dos veces** — una por su handler, una por el nuestro. Es visible en el arranque de uvicorn y en las líneas de job de arq. Se acepta como costo del fix mínimo; `sdd-tasks` debe registrarlo como observable esperado para que nadie lo reporte como bug. Mitigación disponible si molesta: `propagate=False` en esos dos loggers, **fuera de alcance acá**.

### Los dos sitios — ASIMÉTRICOS, con orden fijado

| Proceso | Sitio exacto | Orden respecto de `configure_otel` |
|---|---|---|
| **API** | **Nivel de módulo** en `api/main.py`, **inmediatamente antes** de `configure_otel(app)` (`:95`) — o sea entre `add_middleware` (`:84-90`) y `configure_otel` | **ANTES** |
| **Worker** | `_worker_startup` (`worker_settings.py:328`), **inmediatamente antes** de `configure_otel(app=None, ...)` (`:347`) | **ANTES** |

**Por qué el módulo y no el `lifespan` en la API** (corrección verificada de `exploration.md:104`, honrada en `:117-126`): `configure_otel(app)` está en `main.py:95`, a nivel de módulo; el `lifespan` (`:29-63`) construye engine/sessionmaker/pool de arq y **nunca** llama a `configure_otel`. El logging debe estar configurado antes de que corra cualquier `logger.info` de import-time o de arranque — el `lifespan` llegaría tarde. Los `include_router` de `:108-140` importan los routers **después** de `:95`, así que cualquier log de import-time de `sources.py` queda cubierto.

**Por qué ANTES de `configure_otel` en los dos**: `configure_otel` construye providers, exportadores e instala 4 auto-instrumentors (`telemetry.py:79-136`). Si algo de eso loguea —o falla y loguea— queremos el handler ya puesto. La relación inversa no existe: `configure_logging` no necesita nada de OTel. Es una dependencia de un solo sentido, así que el orden es forzado, no convencional.

> **Colisión con el gate existente**: `tests/unit/observability/test_bootstrap_invocation.py:80-85` afirma `add_middleware < configure_otel < register_exception_handlers` por AST. Insertar `configure_logging()` entre `add_middleware` y `configure_otel` **no rompe** esas aserciones (son comparaciones de línea entre tres llamadas que conservan su orden relativo). El requirement `configure-otel-invocado-en-api-main-antes-de-routers` (`otel-bootstrap/spec.md:237-248`) también sigue satisfecho. `sdd-tasks` no necesita tocar ese test.

---

## D4 — EL GATE DE REGRESIÓN (invariante de diseño I-LOG-1)

> **I-LOG-1: el gate de logging afirma sobre el ÁRBOL de logging. `caplog` está PROHIBIDO en este gate.**

Esto es una invariante de diseño, no una nota de testing. Un test con `caplog` prueba que **la llamada ocurrió**, nunca que el record **se emite**, porque `caplog` adjunta su propio handler y **sortea la configuración real del proceso**. `tests/unit/test_bge_token_counter.py:~301-325` hace exactamente eso y **pasa**, mientras el log está ausente en producción: así embarcó `RESIL-005`. Este proyecto ya pagó esa lección una vez; el gate existe para que no se pague dos.

**Forma obligatoria del test** (`tests/unit/observability/test_logging_bootstrap.py`, junto a los gates de OTel):

```python
def test_worker_startup_configures_logging_tree(...):
    root = logging.getLogger()
    saved = root.handlers[:]           # 1. resetear handlers y restaurar en teardown
    root.handlers.clear()
    reset_log_configured_flag()        # el guard de idempotencia debe ser reseteable
    try:
        asyncio.run(ws_mod._worker_startup({}))   # 2. llamar al composition root REAL
        lg = logging.getLogger("mobeats_kb.x")
        assert lg.getEffectiveLevel() <= logging.INFO          # 3.
        assert _has_handler_in_chain(lg)                       # 4. logger o ancestro
    finally:
        root.handlers[:] = saved
```

- **Falla hoy** (no hay handler en la cadena) y **vuelve a fallar si el fix se revierte**. Un test con `caplog` no cumple ninguna de las dos condiciones.
- Bajo Strict TDD **este test va primero**, antes de cualquier línea de producción.
- El guard `_LOG_CONFIGURED` **debe** exponer un reset para tests (helper privado o `monkeypatch` del flag de módulo, como hace el escenario de `otel-bootstrap/spec.md:226-233`). Sin eso, el segundo gate del mismo proceso corre contra un flag ya en `True` y **no prueba nada** — el modo de falla exacto que este gate existe para prevenir.

**El sitio de la API necesita las DOS formas**, y esto es deliberado:

| Forma | Qué prueba | Por qué hace falta |
|---|---|---|
| **Runtime** (`importlib.reload` de `api.main` con root reseteado, luego asertar el árbol) | Que el árbol queda configurado de verdad | Es el gate real |
| **AST de orden** (espeja `test_bootstrap_invocation.py:53-85`) | Que la llamada está **antes** de `configure_otel` | El runtime no puede distinguir el orden: ambas corren en el mismo import y el resultado final del árbol es idéntico |

La forma AST es un complemento del orden, **nunca** un sustituto del gate del árbol.

---

## D5 — `try/except` alrededor de `persist_chunks`: **DECIDIDO — NO se envuelve en el use case**

La *Decisión abierta 2* del proposal (`proposal.md:242-244`) queda **resuelta con evidencia**, y la respuesta contradice la analogía con `parse_failed`.

**La frontera transaccional, verificada**: `ingest.py:196-197` abre `async with sessionmaker() as session:` / `async with session.begin():` y ejecuta el use case **dentro**. **El use case no es dueño de la transacción — el worker lo es.** Tres consecuencias que descartan el `try/except` interno:

1. **No puede rollbackear.** El `commit`/`rollback` lo decide el `session.begin()` del caller. Un `except` dentro de `execute()` que retorne `None` haría que `session.begin()` **commitee** la transacción (exactamente el modo de falla que el comentario de Fence B ya documenta en `ingest_document.py:291-301`: "aborting returns early WITHOUT raising and the caller's `session.begin()` then commits normally").
2. **El `update_source_status` interno fallaría igual.** Tras un error de `INSERT`, asyncpg deja la transacción abortada: cualquier query siguiente en esa misma conexión revienta con `InFailedSQLTransaction`. `parse_failed` puede escribir status porque el parser falla **antes** de tocar la DB — la transacción está sana. Un fallo de persistencia la deja envenenada. **La analogía con `parse_failed` es falsa, y por eso el proposal tuvo razón en no decidirlo por analogía.**
3. **Suprimiría el dead-letter.** `ingest.py:260-288` ya hace lo correcto: loguea, abre una **transacción nueva e independiente** (`:272-279`) para marcar `failed`, y **re-levanta** (`:288`) hacia el wrapper de dead-letter. Es el único lugar del código con una conexión limpia para escribir el status.

**Decisión**: el centinela se produce **en `ingest.py:278`**, donde ya existe la transacción independiente, prefijando el `str(exc)`. `IngestDocumentUseCase` no cambia su manejo de errores. Cero riesgo de suprimir el dead-letter, cero transacción indefinida.

> Esto **corrige** `proposal.md:146` ("`try/except` alrededor de `persist_chunks` (`:336`) — el mismo patrón que ya existe para `parse_failed`") y la fila correspondiente de *Affected Areas* (`proposal.md:166`). El objetivo del proposal —que el próximo fallo de persistencia no se reporte como "error inesperado"— se cumple **igual o mejor**, en el sitio que sí puede cumplirlo. `sdd-spec` debe redactar el requirement sobre `ingest.py`, no sobre el use case.

---

## D6 — Mecánica del centinela nuevo

| Pieza | Ubicación | Contenido |
|---|---|---|
| Constante | `application/use_cases/ingest_document.py`, junto a `PARSE_FAILURE_PREFIX` (`:75`) | `PERSISTENCE_FAILURE_PREFIX = "persistence_failed: "` |
| Producción | `infrastructure/workers/ingest.py:278` | `error_message=f"{PERSISTENCE_FAILURE_PREFIX}{exc}"` |
| Clasificación | `api/routers/sources.py:_failure_code` (`:290-309`), nueva rama antes del `return "unknown"` | `if raw.startswith(PERSISTENCE_FAILURE_PREFIX): return "persistence_failed"` |
| Copy | `SourceList.tsx:FAILURE_REASON_COPY` (`:101-109`) | `persistence_failed: "No pudimos guardar el contenido de esta fuente. Volvé a subir el archivo eligiendo «Sobreescribir» para reintentar."` |

- **La constante vive en `application/`**, importada por `api/` e `infrastructure/` — misma dirección de import que `PARSE_FAILURE_PREFIX` ya usa hoy y por la misma razón declarada en `ingest_document.py:72-74`: "so the sentinel can never silently drift between the two sides".
- **Alcance del prefijo**: `ingest.py:260` captura **todo** lo que escape del use case, no solo `persist_chunks`. Así que `persistence_failed` nombra la **clase** "el pipeline reventó tras el parseo" (persistencia, embeddings, storage), no solo el `INSERT`. **Eso es exactamente lo que se buscaba**: cierra la clase de `"unknown"`, que era el objetivo (`proposal.md:144`). El nombre `persistence_failed` es el más honesto disponible sin subdividir la captura; si `sdd-spec` prefiere `pipeline_failed`, el diseño no se opone — lo que **no** es negociable es que deje de caer en `"unknown"`.
- **La copy es accionable**: señaliza el camino de recuperación por overwrite que hoy existe pero está mudo (`SourceList.tsx:176-217` solo ofrece **Eliminar**). Mitiga por texto la limitación aceptada de la decisión 4, sin agregar el botón que está fuera de alcance.
- **Apareamiento manual**: nada lo impone (`sources.py:280-286`, `SourceList.tsx:94-100`). **Los dos archivos van en la misma unidad de trabajo**; sin la mitad del consumidor el cambio degrada en silencio a `GENERIC_FAILURE_REASON` y no arregla nada.

---

## Data Flow

```
parser.parse(raw)                              ingest_document.py:212
      ↓
sanitize_text(text)   ← ÚNICO choke point       [NUEVO]  I-NUL-1
      ↓
if not text.strip() → failed/no_text_extracted  :232-243  (cubre "quedó vacío")
      ↓
ChunkingService.chunk(text)                     :246
      ↓
Chunk(text=...) ×N                              :255-270
      ↓
      ├──→ persist_chunks → Postgres            :336
      └──→ _search_port.index → OpenSearch      :357   ← MISMO str, I-NUL-1
```

---

## File Changes

| Archivo | Acción | Qué |
|---|---|---|
| `application/services/text_sanitization.py` | Create | `sanitize_text(str) -> str` |
| `api/logging_config.py` | Create | `configure_logging(level)`, idempotente, root + stdout |
| `application/use_cases/ingest_document.py` | Modify | Invocar saneo tras `:212`; `PERSISTENCE_FAILURE_PREFIX` junto a `:75` |
| `api/settings.py` | Modify | `log_level: str = "INFO"` |
| `api/main.py` | Modify | `configure_logging()` a nivel de módulo, antes de `:95` |
| `infrastructure/adapters/queue/worker_settings.py` | Modify | `configure_logging()` antes de `:347` |
| `infrastructure/workers/ingest.py` | Modify | Prefijo del centinela en `:278` |
| `api/routers/sources.py` | Modify | Rama nueva en `_failure_code` (`:290-309`) |
| `components/molecules/SourceList.tsx` | Modify | Clave nueva en `FAILURE_REASON_COPY` (`:101-109`) |

---

## Testing Strategy

| Capa | Qué | Cómo |
|---|---|---|
| Unit | `sanitize_text` | NUL eliminado; `\x0B`/`\x1F`/`\t` **byte-idénticos**; solo-NUL → `""`; sin NUL → mismo objeto lógico |
| Unit | **Gate I-LOG-1 ×2** | Árbol de logging tras cada composition root. **`caplog` PROHIBIDO** |
| Unit | Idempotencia | `configure_logging()` ×2 → un solo handler en root |
| Unit | Orden en la API | AST: `configure_logging` antes de `configure_otel` |
| Unit | `_failure_code` | Prefijo nuevo → `"persistence_failed"`, **no** `"unknown"` |
| Unit | `log_level` | Default `INFO`; override por env |
| Integration | **I-NUL-1** | Texto con NUL: capturar lo que llega a `persist_chunks` **y** a `_search_port.index` y afirmar que son **iguales** y sin NUL |
| Integration | Vaciado | Doc solo-NUL → `failed` + `no_text_extracted` |
| Integration | Parsers intactos | Los tests de los 3 parsers quedan verdes **sin modificarse** |
| Frontend | Copy | `failureReasonFor("persistence_failed")` ≠ `GENERIC_FAILURE_REASON` |

---

## Threat Matrix

**N/A** — sin routing nuevo, shell, subprocesos, automatización de VCS/PR, clasificación de archivos ejecutables ni integración de procesos. El saneo es `str → str` de stdlib; el logging escribe a stdout del propio proceso.

---

## Migration / Rollout

**Sin migración.** Ninguna columna, índice ni dato cambia; revertir es revertir código. Los `"unknown"` históricos siguen siendo `"unknown"` (el saneo no reescribe `config->>'error'` pasado).

**Slices recomendados** (líneas de PRODUCCIÓN autoradas; los tests se estiman aparte y **no** cuentan para el tier de review):

| # | Slice | Prod | Test | Por qué en este orden |
|---|---|---|---|---|
| 1 | Logging: `configure_logging` + `log_level` + 2 sitios + gate I-LOG-1 | **~45** | ~120 | Hace **observable** al slice 2. Sin él, el saneo se verifica solo por suite — el modo de falla de `RESIL-005` |
| 2 | Saneo: `sanitize_text` + invocación + I-NUL-1 | **~12** | ~90 | Depende de 1 para verificarse en producción |
| 3 | Centinela: prefijo + `ingest.py` + `_failure_code` + copy | **~10** | ~50 | Independiente; cierra la clase. Backend y frontend en la **misma** unidad |
|  | **Total** | **~67** | **~260** | |

**Tier de review**: ~67 líneas de producción, muy por debajo del umbral de 400 (CLAUDE.md, enmienda 2026-08-13: tests y generados excluidos). Ningún slice toca auth, pagos, permisos ni actualizaciones. Clasificación esperada: **Medium → exactamente UNA lente dominante**, `review-reliability` (comportamiento, determinismo, regresiones). No es High: I-NUL-1 es integridad de datos por divergencia, no exposición ni pérdida, y está cubierta por su propio test de invariante.

---

## Open Questions

- [ ] **Formato plano vs. estructurado con `trace_id`.** **Supuesto en vigor: plano.** Verificado que **no** existe `LoggingInstrumentor` ni `opentelemetry-instrumentation-logging` en `apps/backend` (cero matches), así que OTel **no** está inyectando `trace_id` en los records hoy: el formato estructurado **no** es casi gratis y no hay motivo para escalar (la condición de escalada de `proposal.md:240` **no** se cumple). **Tensión registrada**: PRD §7.1 (`prd:385`) pide "logs correlacionados"; el formato plano satisface "se emiten" pero **no** "correlacionados". Costo de diferirlo: bajo — es un cambio localizado en `configure_logging`, sin tocar call sites.
- [ ] **Nombre del centinela**: `persistence_failed` vs. `pipeline_failed`. La captura de `ingest.py:260` es más ancha que `persist_chunks`. Decisión de `sdd-spec`; ninguna opción cambia el diseño.
- [ ] **Doble emisión de los records de `arq`/`uvicorn`** (D3). Aceptada como costo del fix mínimo. Si molesta operativamente, `propagate=False` en esos dos loggers es un cambio propio, fuera de alcance.
