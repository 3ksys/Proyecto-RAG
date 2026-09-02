# ADR-019 — Worker Arq: retry, dead-letter explícito y tenant en el payload

| Campo | Valor |
|-------|-------|
| ID | ADR-019 |
| Fecha | 2026-06-06 |
| Autores | Equipo Mobeats |

## Estado: Decidido

## Contexto

[ADR-008](ADR-008-queue-arq.md) decidió **Arq** como sistema de cola, dejando explícito que la
revisión se haría "al implementar el primer worker real en B3". Ese worker real
(`ingest_source`) llegó en B3 (Fases 4, 6, 10) y obligó a resolver tres problemas que
ADR-008 había dejado abiertos:

1. **Fail-open prohibido (R4).** Un job de ingesta que falla (parser revienta, storage caído,
   violación de FK) NO puede aparentar éxito. Arq marca el job `failed` al agotar reintentos,
   pero "failed en Arq" no es lo mismo que "la `Source` quedó marcada `failed` y el payload es
   reproducible". Hacía falta un dead-letter explícito.
2. **El worker corre fuera del request HTTP** — no tiene `claims`, no tiene el GUC de tenant
   seteado. Sin tenant, `set_tenant_guc` no puede aplicar la RLS (B2) y el worker no podría
   leer/escribir bajo aislamiento multi-tenant.
3. **Reintentos, timeout y visibilidad** del job sin reiniciar trabajo costoso desde cero.

## Decisión

### `WorkerSettings` (config del worker)

`max_tries = 4`, `retry_jobs = True`, `job_timeout = 300` (5 min/job), `keep_result = 3600`
(status consultable 1 h). `on_startup` construye el `sessionmaker` + el `S3StorageAdapter` y los
deja en `ctx`; `on_shutdown` los cierra. Los adapters NO se construyen por job.

### Dead-letter explícito (no fail-open)

Cada job pasa por un wrapper (`_make_job_wrapper`). La excepción del parser/chunking/storage
**propaga** para que Arq cuente el intento y aplique backoff. Al agotar `max_tries`, el wrapper
persiste `{payload, último error}` en una lista Valkey dedicada (`arq:dead-letter`) y marca la
`Source` como `status="failed"`. Un job que falla NUNCA se da por exitoso.

### El tenant viaja en el payload (la decisión clave)

El `enqueue` serializa `{org_id, project_ids, source_id, source_type, config, storage_key}`,
todos tomados de `claims` ya verificados en el endpoint (UUIDs validados en el borde). El worker
reconstruye unos `Claims` mínimos y aplica `set_tenant_guc(conn, claims)` dentro de su propia
`session.begin()` → la RLS aplica idéntica al path HTTP. **El tenant NUNCA se infiere en el
worker.**

### Fallo de storage/DB → `failed` en txn independiente

Si una excepción escapa del use case dentro de `session.begin()` (StorageError, IntegrityError),
la transacción de datos hace ROLLBACK — y arrastraría con ella cualquier intento de marcar la
`Source` `failed` hecho en la misma txn, dejándola `queued` para siempre. La decisión: el worker
captura la excepción y abre una **segunda transacción independiente** (`sessionmaker()` nuevo)
sólo para marcar la `Source` `failed`; esa txn sobrevive al rollback de la primera. Luego
re-lanza la excepción original al wrapper de dead-letter.

## Consecuencias

- **No fail-open (R4):** un job fallido siempre deja la `Source` `failed` + entrada de
  dead-letter reproducible.
- **Worker multi-tenant-safe sin estado global:** el GUC se setea por transacción desde el
  payload; no hay variable global de tenant compartida entre jobs.
- **Un servicio menos:** el broker es el mismo Valkey de la blacklist JWT (ADR-002/ADR-016).

  > **2026-08-24 (ADR-038):** la **blacklist JWT** citada acá ya no existe (retirada: Google no
  > emite `jti`). El argumento **sigue en pie** por el otro consumidor — el mismo Valkey sirve al
  > broker de Arq y al cache. La decisión de este ADR no se toca; sólo la referencia cruzada
  > quedó histórica.
- **Deuda documentada (no bloqueante):**
  - El retorno del worker reporta `chunks_count=0` aunque persista N (telemetría mentirosa; no
    afecta la persistencia — los chunks existen). A exponer el count real o quitar el campo.
  - Sin idempotencia ante un retry posterior a un commit parcial (atenuado: el pipeline corre en
    una única transacción, así que un retry re-ejecuta limpio salvo en la ventana storage↔DB).
  - `update_source_status` no chequea `rowcount`: si la fila `sources` no existe, el UPDATE
    afecta 0 filas en silencio (mitigado en B3.12: el endpoint ahora INSERTa la `Source` antes
    de encolar).
  - El raw queda **huérfano en MinIO** si el parser falla después de subirlo (purga futura).
- DLQ no es first-class en Arq → el wrapper es código propio a mantener (encapsulado en el
  adapter, fuera del use case).

## Alternativas descartadas

### `try/except` que se traga el error y retorna normal

Anti-patrón explícitamente prohibido por R4: el job aparecería exitoso con 0 chunks y la `Source`
quedaría `queued`/`completed` falsamente. Rechazado.

### Inferir el tenant en el worker (query por `source_id`)

Para leer la `Source` y deducir su `org_id` haría falta una query… que requiere el GUC ya
seteado (RLS) — chicken-and-egg — o un rol `BYPASSRLS`. Ambas opciones rompen el modelo de
aislamiento de B2. El tenant viaja explícito en el payload y se valida en el borde.

### `on_job_failure` de Arq sin lista dedicada

Arq marca el job `failed` y `keep_result` lo deja consultable, pero no preserva el payload de
forma estructurada para inspección/replay. La lista Valkey `arq:dead-letter` permite auditar y
reprocesar jobs muertos.

### Construir adapters por job (en vez de en `on_startup`)

Re-crear el `sessionmaker`/cliente S3 en cada job agrega latencia y presión de conexiones.
Construirlos una vez en `ctx` al arrancar el worker es el patrón idiomático de Arq.
