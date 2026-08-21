# Política de review — `conversation-domain-backend`

Lineage: `conversation-domain-backend`
Target: árbol **SUCIO** de la rama `feat/conversation-domain-backend`, tres commits sobre `dev`
(`765ce20` explorar, `1eab893` especificar, `62da462` desglosar), los tres de artefactos openspec.
**Cero commits de código**: las fases 0 a 7 acumularon el trabajo sin commitear a propósito, así que
el delta de revisión es el diff de trabajo más los archivos untracked del manifiesto
`reviews/intended-untracked.txt`.
Store de artefactos: hybrid (openspec en disco + espejo en Engram).

## Cómo se deriva la clasificación

La clasificación es determinista y sale del diff, no del criterio del orquestador. **Este proyecto no
usa umbral de líneas**: el tamaño del delta nunca escala el tier, en ninguna magnitud. Sólo lo escalan
las categorías de riesgo. El ledger de archivos que aparece más abajo fija el ALCANCE del target; no
es —y no puede ser— un argumento de tier. Por la misma razón esta política no reporta conteo de
líneas ni proporción de líneas de producción.

## Tier: High ⇒ 4R completo

| Categoría de riesgo | Evidencia en el delta |
|---|---|
| Políticas de RLS nuevas y aislamiento multitenant | `infrastructure/persistence/postgres/versions/20260820_0001_f7a8b9c0d1e2_create_conversations.py` crea dos tablas con `ENABLE` + `FORCE ROW LEVEL SECURITY` y una política `FOR ALL` por tabla. `_TWO_AXIS_PREDICATE` se escribe **una** vez y se reusa en las **cuatro** expresiones (USING y WITH CHECK de las dos tablas): un solo error de edición ahí abre las dos tablas en las dos direcciones a la vez |
| GUC nuevo que decide visibilidad | `app.current_user_sub`, agregado dentro de `set_tenant_guc` (`tenant_guc.py:61`) y consumido por las dos políticas. Es el eje de **persona**: sin ese término, cualquier miembro de la organización lee las conversaciones de cualquier otro |
| Decisión de autorización, declarada como desvío | **D3**: `POST /query` ahora escribe y conserva `Action.READ`. **D5**: las tres rutas de conversación, **incluido el `PATCH`** de renombrado, autorizan con `Action.READ` |
| Cambio en un chokepoint que atraviesa toda request protegida | la guarda de `sub` vacío no vive en los handlers nuevos: vive dentro de `require(action)` (`api/dependencies/rbac.py`), la dependencia que usan **todos** los endpoints protegidos, incluidos los preexistentes |
| Privilegios de rol de base de datos | `GRANT SELECT, INSERT, UPDATE` a `mobeats_app` **sin `DELETE`**, con `FORCE ROW LEVEL SECURITY` y sin `BYPASSRLS` |
| Pérdida de datos por diseño | `downgrade()` borra las dos tablas sin volcado previo (desvío D). Aceptado, y fijado por escenario en vez de quedar implícito |

Lentes a ejecutar: **`review-risk`, `review-resilience`, `review-readability`, `review-reliability`**,
una barrida exhaustiva cada una. No se baja de tier por conveniencia. Si una lente concluyera Medium,
la tabla de arriba queda como está y la discrepancia se registra con su evidencia.

## Ítems declarados para las lentes — nada de esto está escondido

1. **D3 y D5 — `Action.READ` sobre endpoints que escriben.** `POST /query` persiste el turno y sigue
   autorizando con `Action.READ`; el `PATCH` de título renombra con `Action.READ`. El razonamiento
   está en el código, no sólo en el diseño (`api/routers/query.py:67-71` y `:206-207`,
   `api/routers/conversations.py:34` y `:251-263`): `Action.WRITE` en esta base gatea cambios al
   conocimiento **compartido** del proyecto, y promover `/query` a `WRITE` le negaría la consulta al
   rol `viewer` — regresión fijada por el escenario vigente `query-answering:255-260`. La frontera
   real de una conversación propia es `owner_sub` por RLS, no el rol. **Es el desvío más discutible
   del cambio y se entrega marcado para la lente, no defendido de antemano.**
2. **D1 — `owner_sub text NOT NULL` sin FK a `users`.** Desvío consciente: `users` está vacía en todos
   los entornos, así que una FK rechazaría cada inserción y no habría backfill posible. El `sub` es un
   subject OIDC opaco que este sistema nunca acuña. La integridad que sí se impone es la que se puede
   imponer: `CHECK (owner_sub <> '')`, `UNIQUE (id, org_id, owner_sub)` en el padre y una FK compuesta
   de tres columnas en la hija, que vuelve imposible desincronizar `owner_sub` de su padre. El costo
   declarado: nada en la base impide una fila cuyo `owner_sub` no corresponda a ninguna persona
   existente. Documentado en `domain/entities/conversation.py:38-46`.
3. **H13 — `/query` puede devolver 500 por la FK a `projects`, y NO es una novedad de este cambio.**
   `conversations` lleva `FOREIGN KEY (project_id, org_id) REFERENCES projects(id, org_id)`, así que un
   `project_id` presente en los claims pero ausente de `projects` (token viejo, proyecto borrado) ahora
   falla donde antes devolvía 200. **La exposición es preexistente y verificada por grep sobre las
   migraciones**: `sources` y `chunks` cargan la FK idéntica desde
   `20260605_0001_b3c4d5e6f7a8_create_sources_chunks.py:69` y `:96`, o sea `POST
   /sources` se comporta así desde siempre. Lo nuevo es que ahora también la toca `/query`. Ningún
   insumo de planificación lo mencionaba; merece una línea al archivar.
4. **H5 — la carrera de `turn_index` queda SIN CUBRIR, y se declara.** Dos requests concurrentes del
   mismo dueño sobre la misma conversación pueden calcular el mismo `COALESCE(MAX+1, 0)`. El
   `UNIQUE (conversation_id, turn_index)` la convierte en un 23505 y el router lo mapea a 409
   (`ConversationTurnConflictError`). Lo que está probado es el **mapeo**, con unitario determinista y
   mutación; lo que no está probado es la **carrera**, porque no es reproducible en serie. Un test que
   la simulara con dos conexiones y espera activa sería no determinista, y este repo prefiere declarar
   el hueco antes que un test que a veces pasa.
5. **H16 — una mutación que `tasks.md` declaraba obligatoria es VACUA, y eso está medido.** Quitar el
   `NULLIF` del eje `owner_sub` de la política (`owner_sub = current_setting('app.current_user_sub',
   true)`) deja el archivo de RLS en `17 passed`: ningún test lo distingue. La razón es correcta y ya
   estaba escrita en el docstring de la migración (líneas 37-42): `owner_sub` es `text`, no hay cast
   que reviente, y `CHECK (owner_sub <> '')` hace inexpresable la fila de dueño vacío. Ese `NULLIF` es
   defensa en profundidad cuyo modo de falla es inalcanzable mientras el CHECK viva. Se registra
   porque la fila de `tasks.md` prometía un RED que nadie iba a obtener.
6. **H12 — el 409 existe sin escenario de spec.** El docstring de `ConversationTurnConflictError`
   asigna al router un mapeo a 409 que ninguna tarea de la fase 6 listaba y que ningún escenario
   cubre. Está implementado (sin él el conflicto saldría como 500 con traza, justo lo que el docstring
   prohíbe). El spec necesita el escenario, o la nota de que el mapeo existe sin escenario.
7. **H14 — `422` contra `str | None`.** Las tareas 6.1/6.2 piden `conversation_id: str | None` y la 6.6
   pide 422 ante un id inválido; solas no se sostienen, porque un `str | None` pelado acepta
   `"not-a-uuid"` y termina en 500 (22P02). Resolución declarada: el tipo se mantiene `str | None`
   (OpenAPI sigue diciendo `string`) más un `field_validator` que exige UUID. **Consecuencia aceptada
   y fijada por test**: una grafía no canónica (sin guiones, en mayúsculas) se ACEPTA, porque
   `uuid.UUID` la acepta y asyncpg la normaliza; el id canónico que vuelve es siempre el `id::text` de
   la base.
8. **Ledger de archivos, con su reconciliación.** `git status --porcelain -uall` sobre `apps/backend`:
   **21 creados y 13 modificados**. El ledger declarado en el apply (H15) dice **18 crear / 12
   modificar**, y la diferencia es de contabilidad, no de contenido: (a) cuenta el árbol
   `tests/fixtures/alembic_two_heads/**` como **una** fila donde git ve cuatro archivos (README más
   tres revisiones), y (b) omite `tests/unit/observability/test_pipeline_span.py` de la columna de
   modificados, que la fase 6 sí tuvo que tocar. Fuera de `apps/backend` el delta son artefactos
   openspec: `design.md`, `specs/conversation-persistence/spec.md` y `tasks.md` modificados, más
   `apply-progress.md` nuevo. **Los artefactos bajo `openspec/changes/conversation-domain-backend/`
   quedan EXCLUIDOS del manifiesto de untracked a propósito**: son salidas de la propia revisión
   (ledger, receipt, esta política) y ligarlos garantizaría un `scope-changed` en el gate de PR en
   cuanto se escriba la primera de ellas.
9. **Enmiendas de spec pendientes para el archive, ya identificadas.** (a) el texto de
   `dos-tablas-con-rls-de-dos-ejes-en-la-misma-migracion` cita la receta con `GRANT ... DELETE` y el
   diseño lo retira con razón — gana el diseño, y la oración necesita una enmienda de una línea; (b) el
   escenario de 409 de H12; (c) la línea de H13.

## Estado de evidencia al abrir la revisión

Los cinco gates, desde `apps/backend`, corridos en este orden por el ejecutor de esta corrida:

- `uv run ruff check .` → `All checks passed!`
- `uv run ruff format --check .` → `311 files already formatted`
- `uv run mypy src` (strict) → `Success: no issues found in 145 source files`
- `uv run lint-imports` → `Contracts: 3 kept, 0 broken.`
- `KB_REQUIRE_INTEGRATION=1 uv run pytest -v` (suite completa, **una** vez) → **`1685 passed, 1 skipped, 55 warnings in 2154.54s (0:35:54)`**, exit 0, cobertura 89%. El único skip es `test_opensearch_span_appears_for_lexical_search`, un `@pytest.mark.skip` declarado por el autor (no existe instrumentor de OTel para OpenSearch en PyPI), exento por diseño según `is_gate_exempt`. `format_skip_summary` **no imprimió**, y con el gate duro encendido su silencio significa cero skips por infraestructura faltante. Mismos números que la corrida 3, que es lo esperable: esta corrida no agregó tests, verificó los que ya existían.

Más `task ci:validate` → `OK: todos los items de script son strings en 8 archivo(s)`.

Baterías enfocadas con el gate duro `KB_REQUIRE_INTEGRATION=1`, donde un `skip` habría sido un fallo
de sesión:

| Comando | Resultado |
|---|---|
| los tres archivos de integración del cambio juntos (`test_conversation_persistence_rls.py`, `test_conversation_endpoints.py`, `test_conversations_migration.py`) | `46 passed, 2 warnings in 29.53s`, **cero skips** |
| `tests/integration/test_guc_runtime_wiring.py` | `18 passed`, cero skips |
| `tests/integration/test_query_persists_turn.py` (fase 6) | `13 passed`, cero skips |
| `tests/unit/test_require_dependency.py` + `test_conversation_title.py` + `test_conversations_endpoint.py` | `60 passed` |

**Mutaciones corridas contra PostgreSQL real** (cada una restaurada y verificada byte a byte con
`md5sum -c` o `diff -q`):

| Mutación | Resultado observado |
|---|---|
| eje de persona borrado de `_TWO_AXIS_PREDICATE` (retira el término de las cuatro expresiones) | `6 failed, 11 passed`: `owner A read owner B's conversation row inside the same organization`, `NO policy consumes app.current_user_sub. The GUC is decorative...`, y el test de plan con `the plan chain was ['Limit', 'Result', 'Sort', 'Bitmap Heap Scan', 'Bitmap Index Scan']`. Restaurado ⇒ `17 passed` |
| agregado `COALESCE(MAX(m.turn_index) + 1, 0)` → literal `0` | `6 failed, 11 passed`, causa raíz el guard de la tarea 4.3: `RuntimeError: INSERT INTO conversation_messages stored NO row ... the aggregate is missing`. La peor falla del cambio es **ruidosa**, no silenciosa |
| `_LIST_TURNS_SQL` `ORDER BY turn_index DESC` → `ASC` | `2 failed`: `?limit=2 over turns [1, 2, 3] MUST return the two most recent, ascending: expected [2, 3], got [2, 1]`. Restaurado ⇒ `3 passed` |
| `_LIST_CONVERSATIONS_SQL` reescrito a `LEFT JOIN ... GROUP BY` | `1 failed`: `_LIST_CONVERSATIONS_SQL MUST NOT aggregate before the LIMIT`. **Es un guard de FORMA, no una prueba de rendimiento.** Un primer intento que sólo renombró el alias NO disparó el guard (`2 passed`): la aserción lee la forma del SQL, no el alias |
| `_SET_USER_SUB` con `set_config(..., false)` (SET global) | `1 failed, 17 passed`: `app.current_user_sub survived the transaction boundary ... it hands the next request the previous caller's identity` |
| trigger suprimido sólo para el renombrado (`AND OLD.title IS NOT DISTINCT FROM NEW.title`) | `1 failed, 16 passed`, y el único fallo es `test_rename_lifts_conversation_to_top_of_activity_order`: la mutación es quirúrgica |
| `NULLIF` retirado del eje `owner_sub` | `17 passed` — **mutación vacua, medida**. Ver ítem declarado 5 (H16) |
| eje de persona borrado, medido contra los guards de CATÁLOGO de la migración | `2 failed, 10 passed`: `the child policy USING must constrain owner_sub, not just org_id` y `tenant_owner_isolation_conversations USING must reference app.current_user_sub`. La misma mutación, vista desde el catálogo en vez del comportamiento |
| `GRANT SELECT, INSERT, UPDATE` → `... , DELETE` en las dos tablas | `2 failed, 10 passed`: `Failed: DID NOT RAISE <class Exception>` (el `DELETE` funcionó) y `mobeats_app must NOT hold DELETE on conversations (design deviation C)`. El desvío C está cubierto por partida doble |

Criterios de aceptación no de test, verificados: cero rutas de `apps/frontend` en el árbol sucio;
`target_metadata` sigue en `None` (`env.py:46`, con su docstring de por qué); cero modelos
declarativos agregados (grep de `DeclarativeBase|declarative_base|MetaData(|sa.Table(|Mapped[` sobre
`src/mobeats_kb/` sin resultados); D1, D3 y D5 documentados en el código donde viven.

## Alcance no cubierto, declarado

- **La carrera de `turn_index`** (ítem 4). Probado el mapeo a 409, no la carrera.
- **El plan de `message_count`**: lo que hay es un guard de FORMA sobre la constante SQL más un
  `EXPLAIN` con las dos condiciones de fixture que lo vuelven no vacío (240 filas sembradas, `ANALYZE`
  y `SET LOCAL enable_seqscan = off`). Ninguno de los dos es una prueba de rendimiento, y el test lo
  dice en su propio docstring.
- **Que la transacción de `/query` no sostenga un XID real durante la generación**: lo que se afirma
  es el ORDEN de statements, capturado con un listener `before_cursor_execute`, que es el proxy
  observable. La duración real del lock no se mide.
- **La mutación "construir `QueryResponse` dentro del `async with`"** es indistinguible con el test que
  la tabla le asigna, porque un `raise` anterior al `return` propaga igual dentro o fuera del bloque.
- **Fidelidad del target del receipt**: se declara aquí que el manifiesto de untracked es obligatorio
  y por qué (`review-start` arma su target sólo con archivos trackeados y descarta los untracked en
  silencio, y el flag no aparece en `--help`); el lote #2a quemó lineages por esto. Que el target
  resultante sea fiel se verifica leyendo `intended_untracked` y el conteo de paths en la salida de
  `review-start`, no asumiéndolo.
- **Las fases 8.5 a 8.7** (barrida de lentes, correcciones con su validador acotado y commits por
  unidad de trabajo) no están cubiertas por esta corrida de apply: el ejecutor de fase no puede lanzar
  lentes ni actores de corrección, y el orden del documento pone los commits después del validador.
