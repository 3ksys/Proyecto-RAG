# Delta for auto-instrumentation

> Trazabilidad: `design.md` §5. `RedisInstrumentor` sigue instalado global (Redis SIGUE ahí — el pool
> de arq lo usa) — este requirement se AMENDA, no se retira: pierde uno de sus dos consumidores
> citados (la blacklist de JWT) pero conserva el otro (arq) intacto. El scenario que citaba el
> consumidor retirado se reescribe contra el consumidor que queda; no se pierde cobertura real.

## MODIFIED Requirements

### Requirement: redis-instrumentor-cubre-blacklist-y-pool-arq

`RedisInstrumentor` MUST instalarse de forma global (sin engine especifico — instrumenta todas las conexiones Redis del proceso). Esto cubre:

1. El pool de conexiones Redis de arq (worker — cola de jobs).

Cada operacion Redis (`GET`, `SET`, `EXPIRE`, etc.) DEBE generar un span hijo con `attributes["db.system"] == "redis"` anidado bajo el span padre activo en ese momento.

**(Previamente: cubría también `ValkeyBlacklistAdapter` — auth blacklist, verificaba `jti` en cada
request autenticado. Esa blacklist fue retirada por identity-authz-and-areas §5 (Google no emite
`jti`; revocación ahora por `users.status`/`tokens_valid_from` en Postgres, que ya está cubierto por
el instrumentor de SQLAlchemy, no por este). El único consumidor real de Redis que queda es el pool
de arq — el nombre y el escenario de abajo se reescriben contra él.)**

#### Scenario: un job arq encolado genera un span Redis hijo bajo el span del job

- **GIVEN** `OTEL_ENABLED=true` con `InMemorySpanExporter`
- **AND** app levantada con `configure_otel(app)` (incluye `RedisInstrumentor`)
- **AND** Redis corriendo (testcontainer o mock del cliente Redis)
- **WHEN** un job arq es encolado (`arq.enqueue_job`)
- **THEN** `exporter.get_finished_spans()` contiene al menos un span con `attributes["db.system"] == "redis"`
- **AND** ese span tiene `parent_id != None` (anidado — no es root)
- _Verificacion pytest:_ `test_redis_span_appears_as_child_for_arq_pool_operation` (integracion) —
  renombrado desde `test_redis_span_appears_as_child_for_blacklist_check`

#### Scenario: el span arq job tiene spans Redis hijos para operaciones de cola

- **GIVEN** worker configurado con `OTEL_ENABLED=true` y `configure_otel(app=None, service_name="mobeats-kb-worker")`
- **AND** `InMemorySpanExporter` inyectado en el TracerProvider del worker
- **AND** Redis corriendo
- **WHEN** un job arq es encolado y ejecutado (via `_make_job_wrapper`)
- **THEN** `exporter.get_finished_spans()` contiene el span `arq.job.<nombre>` (root del job)
- **AND** contiene al menos un span con `attributes["db.system"] == "redis"` anidado bajo el span del job
- _Verificacion pytest:_ `test_arq_job_executes_with_redis_child_span_under_arq_job_span`
  (integracion) — **corregido acá**: la spec origen citaba `test_arq_job_has_redis_child_spans`,
  que no resuelve a ningún test existente (mismo defecto de citas colgadas que este repo audita
  en `CLAUDE.md` — 92/843 al último barrido). Corregido al nombre real mientras se amenda este
  requirement, no se deja pasar de largo.
