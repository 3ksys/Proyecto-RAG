# Design: drive-sync-event-log

**Carril**: Grande (tabla nueva + RLS + multitenancy). **Insumo**: `proposal.md`.
Este documento **resuelve D1..D7 con su propia numeración** (son las decisiones abiertas del
proposal, no otras) y agrega **D8..D16**, que aparecieron al diseñar.

> **Nota de tamaño**: el skill `sdd-design` fija un techo de 800 palabras. Se excede a propósito:
> `openspec/config.yaml` §rules.design exige diagramas de secuencia, ADRs con justificación e
> impacto en multi-tenancy/RBAC. La convención del repo gana sobre el techo genérico del skill.
> Desviación declarada, no omitida.

---

## Enfoque técnico en una frase

La bitácora es un **log append-only escrito por el motor de sync, con el mismo rol y el mismo GUC
que la transición y SIEMPRE ANTES que ella**, con vocabulario cerrado verificado en tres capas (import-time en
Python, `CHECK` en Postgres, test de contrato cruzado contra TypeScript), leído por un endpoint
**colección-scopeado y paginado por keyset**, y renderizado en una ruta hermana de `/sources` que
comparte su selector de colección.

## Verificaciones y contradicciones contra el brief

Leídas en el árbol, no asumidas. **Dos correcciones**, las dos load-bearing.

| # | Afirmación del brief | Veredicto |
|---|---|---|
| **V1** | "El rol de barrido `mobeats_drive_sync` … **no puede escribir** (porque `tenant_isolation_*` no lleva `TO`). La bitácora se escribe con el **rol de aplicación y el GUC puesto**." | **FALSA, y al revés.** La migración `20260916_0001:262-268` dice textualmente lo contrario y lo implementa: *porque* `tenant_isolation_*` no lleva `TO`, la policy **también aplica** al rol de barrido, y sus escrituras quedan **atadas al GUC**; el `GRANT SELECT, INSERT, UPDATE ... TO mobeats_drive_sync` de `:268` es explícito. Lo que el rol no puede es escribir **cross-tenant**. Consecuencia de diseño, grande: la bitácora **se escribe con el rol de barrido y bajo el mismo GUC por org que ya usa el motor** (`sync_drive.py` conecta con `drive_sync_database_url`). No hace falta una segunda conexión con el rol de aplicación. **Corrección del review (U6)**: eso NO significa la misma *transacción* — `PostgresDriveSyncRepository` abre la suya con `engine.begin()` en 16 de sus 17 métodos públicos y no existe ninguna unidad de trabajo compartida. Ver **D9**, reformulado. |
| **V2** | "las cuatro pantallas admin son `<Link>` … **gateados con `canDo(...)`**" | **Verdadera para 3 de 4.** `UserMenuClient.tsx:174-191` — la entrada **"Gestión de fuentes" NO tiene `canDo`**; es un `<Link>` sin gate. Las de `/users`, `/areas` y `/roles-permissions` sí (`:199`, `:240-242`, `:263`). Importa porque la respuesta de producto es "el mismo permiso que ya gatea la gestión de fuentes", y ese permiso **no existe**: el endpoint de fuentes usa `require()` **sin permiso nombrado**, con alcance por colección (`sources.py:468`, `:579`). Ver **D7** y **D12**. |
| V3 | "`lib/pagination.ts:5-10` … hay un test que lo verifica contra el router" | **Matizada.** `:5-13` es un **docstring** que declara la verificación ("verified against … exactly 5 routes … none paginated"), no un test que la ejecute. No existe `lib/pagination.test.ts`. O sea: agregar un endpoint paginado **no rompe ningún gate**, pero **sí deja rancio ese comentario**, que hay que corregir en el mismo commit (es la forma exacta del defecto "MUST colgado" que el repo ya documenta cinco veces). |
| V4 | "`consecutive_failures` … no se escribe jamás; hay un test que assertea `== 0` y no puede fallar" | **Confirmada con barrido completo.** Un solo `assert` (`test_drive_sync_repository.py:179`), un solo reset a 0 (`drive_sync_repository.py:94`), cero `+ 1`. `last_dispatched_at` se declara (`:107`), se mapea (`:321`) y nunca se escribe. **Nada ramifica sobre ninguna de las dos.** Ver **D6**. |
| V5 | "`FAILURE_REASON_COPY` … apareado a mano, el propio código lo admite" | **Confirmada, y está admitido en los dos lados**: `SourceList.tsx:103-106` ("Nothing enforces this pairing automatically") y `sources.py:340-346`, `:373-375`. Y hay un precedente que **sí** funciona y que el brief no nombra: `usersWireContract.test.ts`, un test de vitest que **lee los modelos Pydantic** y compara nombres de campo. Ese es el instrumento de **D2**. |
| V6 | "los identificadores nuevos podrían ir en español, como `drive_sync_state`" | **No es del brief, es una trampa del árbol.** `collections.drive_sync_state` usa `pendiente/listando/activa` (español) pero `drive_file_state.state` y `SyncStatus` usan inglés snake_case, por una regla escrita (`syncStatus.ts:22-23`, tasks 0.1 nota 1): *el identificador de cable va en inglés; el español es la etiqueta accesible*. El vocabulario nuevo sigue la regla **inglesa**. La inconsistencia de `drive_sync_state` queda declarada y **no se arregla acá** (sería un cambio de datos sin beneficio para este ciclo). |

---

## Decisiones arquitectónicas (ADR)

### D1 — Dos granos, y el resumen de tick **no** es una fila

**Qué se decide.** Dos tablas: `drive_sync_runs` (grano **corrida por corpus o por rescate
inicial**) y `drive_sync_file_events` (grano **evento de archivo**). El resumen de tick que hoy
devuelve `sync_drive.py:384-400` **no se persiste como fila**: se reconstruye con un `GROUP BY
run_id` sobre `drive_sync_runs`.

**Alternativas consideradas.** (a) Una sola tabla con `kind` — produce filas con la mitad de las
columnas nulas, que es el defecto que el proposal nombra. (b) Tres tablas, agregando una de tick.

**Por qué.** (b) es imposible bajo RLS **sin una excepción**: una fila de tick agrega varias orgs y
por lo tanto **no tiene `org_id`**, así que o vive fuera del modelo de aislamiento o se le inventa
un org falso. Un `GROUP BY run_id` da el mismo dato sin abrir esa puerta. El `run_id` es un `uuid`
generado una vez por tick y estampado en cada fila de corrida y en cada evento de archivo: eso es
lo que hace auditable "qué pasó en la corrida de las 14:15" sin una tabla padre.

### D2 — Vocabulario cerrado con **tres pies**, y el tercero es el que hoy falta

**Qué se decide.** Un módulo `application/services/drive_sync_events.py` dueño del conjunto
cerrado, y tres mecanismos independientes que impiden que una pareja código↔copy degrade:

| Pie | Mecanismo | Qué rompe si falta un código |
|---|---|---|
| 1. Python | `EVENT_CODES: tuple[str, ...]` + `EVENT_SEVERITY` / `EVENT_PAYLOAD_KEYS`, con **guard de import-time** calcado de `api/schemas/sources.py:97-102`: si un código no tiene severidad o no declara sus claves de payload, `raise RuntimeError` al importar | El proceso **no arranca** |
| 2. Postgres | `CHECK (code IN (...))` en `drive_sync_file_events`, con la misma lista | El `INSERT` falla; agregar un código **exige una migración**, y eso es una virtud para un vocabulario que quiere ser estable |
| 3. Cruce de lenguajes | `tests/unit/lib/driveSyncEventsWireContract.test.ts`, **mismo instrumento que `usersWireContract.test.ts`**: lee `drive_sync_events.py`, extrae `EVENT_CODES` y assertea igualdad **exacta de conjuntos** contra la unión `DriveSyncEventCode` de `types/api.ts` | El test de frontend se pone en **rojo** |
| 4. TypeScript | `export const EVENT_COPY: Record<DriveSyncEventCode, string>` en `lib/driveSyncEventCopy.ts` | **No compila** (`npm run typecheck` es gate) |

**Alternativas consideradas.** Sólo el `Record<>` del frontend (lo que hace `syncStatus.ts`);
sólo convención y comentarios (lo que hace `FAILURE_REASON_COPY`).

**Por qué.** `Record<SyncStatus, string>` protege **una** mitad: que ningún valor **ya presente en
la unión TS** quede sin copy. No protege la mitad que falló: que un código agregado **en Python**
llegue a la unión TS. `types/api.ts:12` dice explícitamente que los tipos **se mantienen a mano**,
así que los dos lados pueden quedar rancios juntos y el typecheck sigue verde — es textualmente el
razonamiento de `usersWireContract.test.ts:14-18`. El pie 3 es el que hoy no existe en ningún par
del repo, y es el único que mira la fuente.

### D3 — Retención sin límite: qué la hace sostenible y **qué la reabre**

**Qué se decide.** Retención **infinita** (decisión del usuario, no se reabre). Lo que este diseño
aporta es que sea sostenible y que su deterioro sea **observable antes** de doler:

1. **Ancho de fila acotado.** `message text NULL CHECK (length(message) <= 2000)` y `payload jsonb
   NOT NULL DEFAULT '{}'`, cuyas claves permitidas por código las declara `EVENT_PAYLOAD_KEYS`.
   Cero contenido de archivo, cero stack traces completos. Con retención infinita el multiplicador
   que importa no es la cantidad de filas, es **bytes × filas**.
2. **Sin `UNIQUE (id, org_id)`.** Esa constraint de la plantilla existe **para habilitar FKs
   compuestas desde tablas hijas**; nada referencia a la bitácora, así que sería un segundo índice
   sobre la tabla más grande del sistema con costo de escritura y cero lectores. La propiedad
   normativa del spec (`rls-multitenancy` §`rls-en-las-tablas-nuevas-del-sync-de-drive`) es RLS
   `ENABLE`+`FORCE`, policy por `org_id`, FKs compuestas y fail-closed — **no** ese `UNIQUE`.
   Desviación declarada contra la plantilla, con motivo.
3. **Tres índices, ni uno más**, que son las tres preguntas reales:
   `(org_id, collection_id, occurred_at DESC, seq DESC)` — el listado;
   `(org_id, file_id, occurred_at DESC)` — "la historia de este archivo";
   `(run_id)` — "qué pasó en esta corrida".
4. **Escritura por lote.** El descubrimiento inicial emite N eventos con N = tamaño de la carpeta:
   se escriben con **un `INSERT` multi-fila por lote**, nunca un round-trip por archivo.
5. **Sin particionado hoy.** El repo no tiene ninguna convención de particionado y estrenarla acá
   sería introducir el mecanismo y su modo de falla en el mismo ciclo que estrena la tabla. La
   tabla se diseña **particionable después** (todos los índices llevan `occurred_at`, y la clave de
   partición natural sería `RANGE (occurred_at)`), pero no se particiona.

**La señal operativa que reabre D3** — explícita, para que exista un disparador y no una sorpresa.
Cualquiera de las tres, la que ocurra primero:

| Señal | Umbral | De dónde sale el dato |
|---|---|---|
| Tamaño de la tabla | `pg_total_relation_size('drive_sync_file_events') > 2 GB` **o** > 5 M filas | consulta de ops, una línea |
| Latencia de lectura | p95 de la página keyset (`limit 50`) > 200 ms | span OTel del endpoint |
| Ráfaga de descubrimiento | una sola corrida con `events_emitted > 50.000` | columna `events_emitted` de `drive_sync_runs`, **y el resumen del tick del cron** |

Esa columna existe **por esto**: hoy nadie midió una carpeta de Tekiio, y la primera corrida
inicial la mide sola. Si alguna señal se dispara, lo que vuelve a la mesa es retención, no el
diseño.

> **Corrección del review 4R (U4).** Este disparador **no podía dispararse**. La columna no tenía
> ningún consumidor —ni endpoint, ni consulta, ni siquiera el resumen del cron— y valía **cero justo
> cuando importa**: una corrida fallida persistía el default del dataclass aunque hubiera emitido N
> eventos antes de levantar, y el caso alcanzable y más caro es exactamente ése —un listado inicial
> grande que revienta a mitad, que es la ráfaga que la señal existe para detectar—. Cerrado en las
> dos mitades: el llamante lee el contador del motor (que sobrevive a que el motor levante) y el
> resumen del tick publica el total del barrido, el del rescate por separado y el de cada corpus.

### D4 — El endpoint nace paginado, y por **keyset**, no por `OFFSET`

**Qué se decide.** `GET /collections/{collection_id}/drive-sync-events?limit=&before=` devuelve
`{events: [...], next_cursor: str | null}`. `before` es un cursor **opaco** que codifica
`(occurred_at, seq)`; malformado ⇒ **422**, nunca "desde el principio". `limit` con default 50 y
techo 200, validados por Pydantic.

**Alternativas consideradas.** (a) Traer todo y paginar en el cliente, como hace hoy `/sources`.
(b) Paginar con `limit`/`offset` y un `COUNT(*)` para el readout "N - M de TOTAL".

**Por qué.** (a) es exactamente lo que `lib/pagination.ts` declara sostenible **porque el endpoint
de fuentes no está paginado**, y una bitácora con retención infinita es por construcción la tabla
más grande del sistema: traerla entera es un timeout esperando. (b) tiene dos defectos concretos:
`OFFSET` grande escanea y descarta, y bajo inserciones concurrentes —que es el estado normal de
esta tabla— **saltea y duplica filas entre páginas**. El keyset no puede: ordena por la misma clave
compuesta del índice. `seq bigint GENERATED ALWAYS AS IDENTITY` existe **sólo** como desempate: un
lote multi-fila comparte `occurred_at` (es `now()` de la transacción), así que sin desempate
monótono el borde de página es ambiguo.

**Consecuencia asumida, dicha en voz alta**: **no hay total**. No se reusa
`paginationRangeLabel()`, porque un `COUNT(*)` sobre esta tabla es justamente la query que se
degrada, y un total estimado sería un número que miente. La UI muestra "más recientes / más
antiguos" con `next_cursor`, no "1 - 50 de 12.480".

### D5 — D22 y el upsert de `drive_file_state` quedan **como están**

**Qué se decide.** No se toca `chunk_repository.py:176-183` / `:215-222` (D22) ni el upsert de
`drive_sync_repository.py:265-284`.

**Alternativas consideradas.** (a) Que el upsert conserve historia (versionar la fila de estado).
(b) Que D22 deje de borrar `config->'error'`.

**Por qué.** El criterio de producto de D22 —una fuente sana **no** debe mostrar el badge de un
error viejo— sigue siendo correcto, y el motivo por el que borrar dolía era que el mensaje **se
perdía para siempre**. Con la bitácora deja de perderse: el `fetch_failed` con su `message` queda
legible después de que la fuente vuelve a estar sana, que es literalmente un criterio de éxito del
proposal. (a) sería duplicar en la tabla de estado el trabajo de la tabla de log, con dos fuentes
de verdad para la misma historia. **Lo que reabre esta decisión**: que aparezca un consumidor que
necesite el estado **anterior** dentro de la misma transacción (hoy nadie lo necesita); la
bitácora se lee fuera de línea, no en el camino caliente del motor.

### D6 — `consecutive_failures` y `last_dispatched_at` se **retiran**

**Qué se decide.** Se dropean las dos columnas, se sacan del dataclass del puerto
(`drive_sync_repository_port.py:74-75`), del `SELECT` (`drive_sync_repository.py:66`), del reset
(`:94`) y del mapeo (`:321-322`), y se **borra** el assert vacuo de
`test_drive_sync_repository.py:179`.

**Alternativas consideradas.** (a) Arreglarlas (escribir el `+ 1` y el timestamp). (b) Dejarlas.

**Por qué.** (a) reimplementaría en estado lo que la bitácora ya contesta mejor y con historia:
"fallos consecutivos" es `count(*)` sobre `drive_sync_runs` desde la última `ok`, y "último
despacho" es `max(occurred_at)` con `code = 'dispatched'`. Y hay evidencia contra (a): estuvieron
muertas un ciclo entero y **nada ramificó sobre ellas** — no cubrían una necesidad, cubrían una
intención. (b) está prohibido por el proposal. **Riesgo que esto abre y cómo se cierra**: un
requirement normativo puede nombrarlas; el grep de referencias va **en el mismo commit** que el
drop (van cinco casos de MUST colgado en este repo).

### D7 — Ruta hermana `/drive-sync-log`, con el selector de colección compartido

**Qué se decide.** `app/(app)/drive-sync-log/page.tsx`, hermana de `/sources`, con entrada en
`UserMenuClient.tsx` justo debajo de "Gestión de fuentes" y el `onClick={() => setOpen(false)}`
**obligatorio**. Lee la colección activa de `collectionStore` (`useActiveCollectionId`), igual que
`/sources`.

**Alternativas consideradas.** Ruta anidada `/sources/bitacora`, con precedente en
`areas/[areaId]` y `roles-permissions/area/[areaId]`.

**Por qué.** El precedente de anidado es de rutas cuyo **padre está en la URL**
(`[areaId]`). En `/sources` la colección **no está en la URL**: vive en `collectionStore` y se
elige con `CollectionSelector` (`sources/page.tsx:103`, `:134-137`). Anidar fabricaría una
jerarquía que la URL no lleva, y la pantalla anidada seguiría dependiendo del mismo store. Hermana
+ mismo selector es la forma que el repo ya tiene.

### D8 — SFV-002: cada consulta de arranque con su propio `except`, y `corpora` ligada antes

**Qué se decide.** En `run_drive_sync`, inicializar `corpora: list[tuple[str, str]] = []` **antes**
del `try` (hoy el `return` de `:384-400` la referenciaría sin ligar), y envolver cada consulta por
separado:

- `list_pending_initial_syncs()` levanta ⇒ `failed += 1`, `logger.exception`, **se saltea el
  rescate y el barrido sigue**;
- `list_corpora()` levanta ⇒ `failed += 1`, `logger.exception`, `corpora` queda `[]` y la corrida
  retorna `status="failed"` con sus contadores, **sin propagar**.

**Alternativas consideradas.** Un solo `except Exception` alrededor de todo el bloque.

**Por qué.** Un `except` único haría indistinguible "falló el rescate" de "falló el barrido", que
son dos degradaciones distintas: la primera deja carpetas sin listar pero sincroniza lo que ya
tiene cursor; la segunda no sincroniza nada. El contador `failed` ya existe y ya se reporta, así
que la degradación es **observable** sin inventar campo nuevo. El caso disparador es obvio y real:
código desplegado antes de `alembic upgrade head`.

### D9 — Los eventos de archivo se emiten **ANTES** de la transición, con el mismo rol y el mismo GUC; el rollback es un flag, no un `try/except`

> **REFORMULADO EN LA CORRECCIÓN DEL REVIEW (U6).** El título y el cuerpo decían "la misma
> transacción" y **el árbol no la da ni la puede dar**: `PostgresDriveSyncRepository` abre la suya
> con `engine.begin()` en **16 de sus 17 métodos públicos** y no existe ninguna unidad de trabajo
> compartida; sostenerla a través del motor sería refactorizar quince métodos que ningún artefacto
> de este ciclo pide. El spec ya se había corregido a "emitir ANTES de la transición" y esta
> decisión se quedó atrás — y varios comentarios del motor **citan D9 como autoridad**, así que
> quien siguiera la cita leía una garantía bidireccional inexistente y podía "arreglar" el adapter
> hacia ese refactor de 16 métodos que nadie pidió.

**Qué se decide.** El `INSERT` de `drive_sync_file_events` ocurre **antes** de la escritura de la
transición que describe, con el mismo rol (`mobeats_drive_sync`) y el mismo GUC por org (ver **V1**),
y en su propia transacción. El emisor no tiene `try/except`, así que un fallo al escribir el evento
**propaga y la transición nunca llega a escribirse**.

La propiedad queda enunciada **en una sola dirección**: no existe transición persistida sin su
evento. La contraria —un evento cuya transición después falla— queda descubierta, y es la barata:
ahí el log afirma de más, que para un registro de intentos es defendible. La palanca de rollback
es `DRIVE_SYNC_EVENT_LOG_ENABLED` (default `true`), que convierte el emisor en un no-op.
La fila de `drive_sync_runs` va en su **propia** transacción, al final de la corrida del corpus:
resume, no forma parte de ninguna transición.

**Alternativas consideradas.** (a) `try/except` alrededor del emisor, que es lo que el proposal
insinuaba ("el fallo al escribir un evento MUST NOT abortar la sincronización"). (b) Escribir los
eventos en una conexión aparte, con el rol de aplicación.

**Por qué.** (a) produce un log que pierde eventos **exactamente cuando algo anda mal**, que es
cuando se lo lee: reintroduce el mecanismo de olvido que este ciclo existe para quitar, y lo hace
de la forma más cara —silenciosa e invisible—. Y la premisa de (a) es que el fallo sea plausible:
no lo es. El `INSERT` no tiene red, no tiene trigger, y el único error concebible —un `code` fuera
del `CHECK`— lo atajan el guard de import-time y el test de contrato **antes** de desplegar, o sea
que sería un fallo de arranque, no de runtime. (b) es peor que (a): dos transacciones distintas
significa que el log y el estado **pueden discrepar**, que es el defecto que la bitácora viene a
corregir; además V1 muestra que no hace falta. La disponibilidad se compra con el flag, que además
es **testeable** ("apagado ⇒ cero filas y el motor termina igual"), mientras que un `except` sólo
se puede testear inyectando el fallo que dijimos que no puede ocurrir.

### D10 — Los eventos los emite **sólo el motor**; la API no escribe nunca

**Qué se decide.** `GRANT INSERT ON drive_sync_file_events, drive_sync_runs TO
mobeats_drive_sync`; `GRANT SELECT ... TO mobeats_app`. **A nadie se le da `UPDATE` ni `DELETE`.**

**Alternativas consideradas.** Que el `PUT .../link` emita también un evento "carpeta vinculada"
(corre con el rol de aplicación).

**Por qué.** Append-only queda garantizado por **privilegios**, no por convención: no existe
camino de código capaz de editar o borrar una fila, y aflojar eso es una migración explícita y
auditable — que es además el trámite que la reconsideración de D3 tendría que pagar. La asimetría
de grants es lo que hace que "la bitácora es la voz del motor" sea una propiedad verificable y no
una intención. El evento de vinculación no se pierde: el motor emite `folder_listing` /
`folder_active` sobre la misma carpeta, y esos sí describen lo que efectivamente pasó.

### D11 — El eje cronológico es `occurred_at` de la tabla; `last_seen_at` **MUST NOT** usarse

**Qué se decide.** `occurred_at timestamptz NOT NULL DEFAULT now()`, escrito por la base. El orden
del listado es `(occurred_at DESC, seq DESC)`.

**Por qué.** `last_seen_at` es además la **clave de justicia del despacho** (`ORDER BY
last_seen_at`) y `touch_file_state` la mueve *sin que pase nada*: ordenar por ella produciría una
cronología que miente. Es criterio de éxito del proposal y por eso lleva test propio.

### D12 — RBAC: el mismo alcance que fuentes, que es **alcance por colección sin permiso nombrado**

**Qué se decide.** El endpoint es `require()` **sin permiso nombrado**, colección-scopeado, igual
que `GET /collections/{id}/sources` (`sources.py:468`, `:579`). La entrada del menú **no lleva
`canDo`**, igual que "Gestión de fuentes" (`UserMenuClient.tsx:174`). Cero claves de permiso
nuevas, que es lo que el usuario contestó.

**Alternativas consideradas.** (a) Inventar `ver_bitacora_de_sincronizacion`. (b) Gatearlo con
`require_admin_subject()`, como el `DELETE` de fuentes (`sources.py:1200`).

**Por qué.** (a) contradice la respuesta de producto. (b) sería **más estricto** que la pantalla de
fuentes que muestra los mismos nombres de archivo, o sea una inconsistencia sin beneficio. La ruta
es colección-scopeada y **no bare**, que es la condición que el propio repo documenta para que el
guardrail `test_no_protected_endpoint_allows_optional_project_id` la cubra gratis
(`sources.py:579-583`). **Y nota de honestidad**: la corrección V2 significa que "el mismo permiso
que gatea fuentes" es, literalmente, *ningún permiso nombrado* — se implementa lo que el árbol
hace, no lo que el brief creía que hacía.

### D13 — Vocabulario v1: 25 códigos, en inglés snake_case, copy en español

**Qué se decide.** `EVENT_CODES` v1, con `severity` entre paréntesis. Los identificadores van en
**inglés** (regla de `syncStatus.ts:22-23`); el español es la etiqueta accesible del frontend.

| Familia | Códigos | Punto de emisión |
|---|---|---|
| Descubrimiento | `discovered_initial` (info), `discovered_feed` (info), `unattributed` (**warning**), `tombstoned_skipped` (info) | `_record_initial_intention:498-530`, `_record_intention:618-627`, **`:615-616`**, `:651-655` |
| Carpeta | `folder_listing` (info), `folder_active` (info), `folder_listing_failed` (error), `folder_deferred_lock` (info) | `:389`, `:397`, `:394-396`, `_take_start_token:415-423` |
| Despacho | `dispatched` (info), `skipped_same_hash` (info), `repoint_failed` (warning), `name_collision` (warning), `budget_starved` (warning) | `_dispatch_one:940-960`, `:872-887`, `:926-936`, `_free_name:962-995`, `_dispatch:819-832` |
| Gobierno | `suspended` (warning), `lifted` (info), `removed_in_drive` (warning), `access_lost` (**error**), `undetermined` (warning), `cursor_held` (info), `cut_deferred_in_flight` (info) | `_suspend`, `_lift_suspension`, **los tres veredictos salen de `_apply_removed_verdict`**, `_drain`, `_defer_for_in_flight_job` |
| Fallo terminal | `fetch_failed` (error), `export_unsupported` (error), `too_large` (error) | `_fail_drive_fetch:1038-1086`, `_fail_unsupported:1166-1215`, `_fail_too_large:1217-1255` |
| Chunks | `chunks_archived` (info), `chunks_purged` (info) | `_cut_chunks:1559-1568` (devuelve `archived` y `purged`) |

> **CORRECCION del orquestador (2026-09-18), verificada leyendo el codigo.** Esta tabla tenia dos
> errores y los dos eran capaces de hacer dano en `apply`:
>
> 1. **El encabezado decia 24 y la tabla enumera 25** (4+4+5+7+3+2). D2 manda un guard de
>    import-time sobre el conjunto cerrado: un guard que asertara `len(EVENT_CODES) == 24` habria
>    fallado contra el codigo CORRECTO, y la reaccion natural es borrar un codigo en vez de
>    arreglar el numero.
> 2. **La familia Gobierno alineaba 7 codigos contra 6 simbolos, uno a uno, y esa alineacion estaba
>    corrida.** `_apply_removed_verdict` resuelve **los tres** veredictos en una sola funcion: su
>    docstring dice "act on the three-way verdict, and on exactly one of the three". `undetermined`
>    no era un codigo huerfano: su rama ya tiene un `logger.warning` en esa misma funcion.
>    `_on_removed_signal` es el punto de ENTRADA de la senal de papelera, no un emisor aparte.
>
> Las citas de esta fila quedan **por nombre de simbolo**, que es lo que la propia advertencia de
> abajo pide y lo que sobrevive a insertar bloques.

**`unattributed` es la ganancia neta más barata del ciclo**: `sync_drive_corpus.py:615-616` hoy
**no deja ninguna traza**, así que un archivo que no cae bajo ninguna carpeta vinculada
desaparece sin que nadie pueda saberlo.

> **Advertencia de mantenimiento**: estas citas son **por número de línea** y `sync_drive_corpus.py`
> va a crecer al agregar las emisiones. Insertar un bloque corre todas las citas de abajo y no deja
> nada que grepear. `sdd-tasks` MUST re-resolver los puntos **por nombre de símbolo**
> (`_record_intention`, `_fail_too_large`, …), no por línea.

### D14 — La pantalla copia la forma de `SourcesTableSection`, pero el orden es **filtrar → ordenar → paginar en el servidor**

**Qué se decide.** Se reusan **tal cual** `TablePagination`, las primitivas de `components/ui/table.tsx`,
`Badge` y la forma de `SortControl` (botón real dentro del `<th>`, `aria-sort` en el `<th>`) y de
`ColumnFilter` (la fila de filtros usa `<td>`, para no duplicar `columnheader`).
**No se reusa `lib/pagination.ts`**: filtro, orden y corte los hace el servidor, y `lib/pagination.ts`
es puro cliente sobre el set completo.

**Por qué.** Reusar `paginate()` sobre una página ya cortada por el servidor sería paginar dos
veces: la UI mostraría "4 de 50" sobre una página que ya es de 50 sobre un total desconocido. El
componente visual sí se reusa; el cálculo no.

**Guardas que muerden y cómo se pagan.** El filtro de la bitácora usa `<select>` nativo, así que
`native-control-themed-background` exige `bg-*` **incondicional en el tag del propio `<select>`**
— un `bg-*` en una constante compartida es **invisible** para ese guard porque el escaneo es
textual. La página usa `min-h-full`, nunca `min-h-screen`
(`no-viewport-height-in-app-shell-pages`). Cero colores literales (`no-hardcoded-colors`, allowlist
vacía; `no-light-mode-tokens`; `token-ledger`). `components/` y `app/` **MUST NOT** importar
`lib/api/client.ts`, ni type-only: la llamada vive en `lib/api/useDriveSyncEvents.ts`.

### D15 — Frescura por polling + botón, nunca por navegación ni por `onSuccess`

**Qué se decide.** `useDriveSyncEvents` usa `refetchInterval: 30_000` y `refetchOnWindowFocus`, más
un botón "Actualizar" que llama `refetch()`. La pantalla **no tiene mutaciones**.

**Por qué.** Es la respuesta directa a la pregunta 3 del repo: hacer click en "Bitácora" estando ya
en `/drive-sync-log` **no produce cambio de estado** (es el bug de "Nueva consulta", reportado dos
veces), así que la frescura **no puede** depender de navegar. Y a la pregunta 2: al no haber
mutación, no hay `onSuccess` de nivel hook que pueda resolver después del desmontaje. El `onClick`
que cierra el menú **no es opcional**: sin él, una transición dentro de `(app)` no remonta el menú
y el dropdown tapa la página destino.

### D16 — La deuda de `useLinkFolder` se paga con un test que **no mockea el hook**

**Qué se decide.** `tests/unit/lib/api/useLinkFolder.test.ts` nuevo: mockea `@/lib/api/client`,
usa un `QueryClient` real con `invalidateQueries` espiado, y assertea (1) URL
`/areas/{id}/folders/{s}/link`, (2) `method: "PUT"` y cuerpo `{drive_link}`, (3) **las dos**
invalidaciones con sus claves exactas `["areas"]` y `["areaDetail", areaId]`.

**Por qué.** El único consumidor lo mockea entero (`AreaDetail.test.tsx:24`), y un test que mockea
el hook pasa con la implementación correcta **y** con una que invierta las claves — es exactamente
la forma "el nombre del test es lo que miente" que este repo ya cazó tres veces.

---

## Modelo de datos y migración

```
drive_sync_runs                          drive_sync_file_events
──────────────────────────────           ─────────────────────────────────────────
id            uuid PK                    id            uuid PK
org_id        uuid NOT NULL FK orgs      seq           bigint IDENTITY   ← desempate keyset
run_id        uuid NOT NULL              org_id        uuid NOT NULL FK orgs
kind          text CHECK(corpus|initial) run_id        uuid NOT NULL
drive_id      text NULL                  collection_id uuid NULL   ← el caso `unattributed`
collection_id uuid NULL                  file_id       text NULL   ← eventos de carpeta
started_at    timestamptz NOT NULL       source_id     uuid NULL   ← aún sin materializar
finished_at   timestamptz NULL           code          text NOT NULL CHECK (code IN (...))
outcome       text CHECK(ok|failed|      severity      text NOT NULL CHECK (info|warning|error)
                 skipped_locked|deferred)occurred_at   timestamptz NOT NULL DEFAULT now()
drained/dispatched/skipped/failed int    message       text NULL CHECK (length(message) <= 2000)
listed          int                      payload       jsonb NOT NULL DEFAULT '{}'
events_emitted  int   ← señal de D3
error_code    text NULL
```

- FKs **compuestas** en las dos tablas: `(collection_id, org_id) → collections(id, org_id)`,
  `(source_id, org_id) → sources(id, org_id)`. Con `MATCH SIMPLE` (el default) una FK compuesta con
  una columna `NULL` **no se valida**, que es justo lo que el caso `unattributed` necesita — mismo
  patrón "columnas nullables por diseño" de `conversation_messages` (`20260820_0001:149-169`).
- `ENABLE` **y** `FORCE ROW LEVEL SECURITY`; `CREATE POLICY tenant_isolation_<tabla> FOR ALL`
  **sin cláusula `TO`**, con `USING` y `WITH CHECK` sobre
  `org_id = NULLIF(current_setting('app.current_org_id', true), '')::uuid`.
  El `NULLIF` no es adorno: con pool, el GUC vuelve cadena vacía tras el COMMIT y `''::uuid` da 500.
  **La ausencia de `TO` es deliberada y es lo que hace que el rol de barrido pueda escribir
  atado al GUC** (V1) — si alguien "la arregla" agregando `TO mobeats_app`, el motor deja de
  escribir y ningún test de unidad lo ve. Lleva test de integración propio.
- La migración **también** dropea `drive_sync_cursor.consecutive_failures` y `.last_dispatched_at`
  (D6). `downgrade` recrea las columnas y dropea las dos tablas nuevas.

## Diagramas de secuencia

### 1. Emisión dentro de la transacción de la transición (D9)

```mermaid
sequenceDiagram
    participant W as worker de sync (rol mobeats_drive_sync)
    participant DB as Postgres (RLS por GUC)
    participant G as Drive API

    W->>DB: BEGIN; set_config('app.current_org_id', org, true)
    W->>G: changes.list / files.get
    G-->>W: cambios
    loop por archivo del lote
        W->>W: decidir transición (drive_file_transitions, puro)
    end
    W->>DB: INSERT drive_sync_file_events (N filas, UN round-trip)
    W->>DB: UPSERT drive_file_state  (N filas)
    Note over W,DB: El evento va ANTES, y el emisor no atrapa nada:<br/>no hay transición persistida sin su evento.<br/>NO es la misma transacción — ver D9
    W->>DB: COMMIT
    W->>DB: BEGIN; INSERT drive_sync_runs (resumen del corpus); COMMIT
```

### 2. Lectura paginada por keyset (D4)

```mermaid
sequenceDiagram
    participant UI as /drive-sync-log
    participant H as useDriveSyncEvents
    participant API as GET /collections/{id}/drive-sync-events
    participant DB as Postgres (rol mobeats_app)

    UI->>H: colección activa (collectionStore) + before=null
    H->>API: ?limit=50
    API->>API: require() -> alcance por colección
    API->>DB: WHERE org_id=GUC AND collection_id=$1<br/>ORDER BY occurred_at DESC, seq DESC LIMIT 51
    DB-->>API: 51 filas
    API-->>H: {events: 50, next_cursor: enc(occurred_at, seq)}
    Note over H: refetchInterval 30 s + boton Actualizar.<br/>NUNCA por navegacion (D15) ni por onSuccess
    UI->>H: "mas antiguos"
    H->>API: ?limit=50&before=<cursor>
    API->>DB: AND (occurred_at, seq) < (dec(cursor))
```

### 3. SFV-002: cada consulta degrada por separado (D8)

```mermaid
sequenceDiagram
    participant Cr as cron arq
    participant W as run_drive_sync
    participant R as runtime

    Cr->>W: tick
    W->>W: corpora = []   %% ligada ANTES del try
    W->>R: list_pending_initial_syncs()
    alt levanta
        W->>W: failed += 1; logger.exception; SIGUE
    else ok
        W->>R: run_initial(...) por carpeta
    end
    W->>R: list_corpora()
    alt levanta
        W->>W: failed += 1; logger.exception; corpora queda []
    else ok
        W->>R: run_corpus(...) por corpus
    end
    W-->>Cr: {status: "failed" si failed else "ok", ...}
```

## Multi-tenancy y RBAC (obligatorio por `config.yaml` §rules.design)

| Aspecto | Cómo lo cumple |
|---|---|
| RLS | Las dos tablas: `org_id uuid NOT NULL REFERENCES orgs(id)`, FKs compuestas, `ENABLE` **y** `FORCE`, policy `FOR ALL` con `USING` **y** `WITH CHECK`, predicado con `NULLIF`. Fail-closed: sin GUC, 0 filas. |
| Escritura sin request | El motor ya abre una transacción **por org** con `set_config(..., true)`; el `INSERT` viaja en ella (V1/D9). El rol de barrido **no gana** poder cross-tenant: su única policy con `TO` sigue siendo la de lectura de cursores. |
| Grants | `mobeats_drive_sync`: sólo `INSERT` (+`SELECT` para los contadores de la corrida). `mobeats_app`: sólo `SELECT`. **`UPDATE`/`DELETE` a nadie** ⇒ append-only por privilegio (D10). |
| RBAC | Sin permisos nuevos. Endpoint colección-scopeado con `require()`, igual que el listado de fuentes (D12). La entrada del menú replica el tratamiento de "Gestión de fuentes" (sin `canDo`, V2). |
| Superficie nueva de riesgo | Una tabla más con nombres de archivo de Drive — el mismo dato que `/sources` ya muestra bajo el mismo alcance. No se agregan rutas bare ni lectura cross-tenant. |

## Interfaces / contratos

```python
# application/services/drive_sync_events.py  — dueño del conjunto cerrado
EVENT_CODES: tuple[str, ...] = ("discovered_initial", ..., "chunks_purged")
EVENT_SEVERITY: dict[str, Severity] = {...}
EVENT_PAYLOAD_KEYS: dict[str, frozenset[str]] = {...}

_UNDECLARED = set(EVENT_CODES) - set(EVENT_SEVERITY) | set(EVENT_CODES) - set(EVENT_PAYLOAD_KEYS)
if _UNDECLARED:  # pragma: no cover - guarded by a unit test
    raise RuntimeError(f"event codes with no severity/payload declaration: {sorted(_UNDECLARED)}")

# ports/drive_sync_event_log_port.py
class DriveSyncEventLogPort(abc.ABC):
    async def emit(self, events: Sequence[DriveSyncEvent]) -> None: ...   # UN round-trip
    async def record_run(self, run: DriveSyncRun) -> None: ...
    async def list_events(
        self, *, collection_id: str, limit: int, before: Cursor | None
    ) -> EventPage: ...
```

```ts
// types/api.ts — espejo MANUAL, verificado por el test de contrato (D2 pie 3)
export type DriveSyncEventCode = "discovered_initial" | ... | "chunks_purged";
// lib/driveSyncEventCopy.ts — omitir una clave es error de compilación
export const EVENT_COPY: Record<DriveSyncEventCode, string> = { ... };
```

## Cambios de archivos

| Archivo | Acción | Qué / decisión que lo justifica |
|---|---|---|
| `.../postgres/versions/<rev>_drive_sync_event_log.py` | Crear | 2 tablas + RLS + grants asimétricos + drop de las 2 columnas muertas — D1/D3/D6/D10 |
| `application/services/drive_sync_events.py` | Crear | Vocabulario cerrado + guard de import-time — D2/D13 |
| `ports/drive_sync_event_log_port.py` | Crear | Puerto de emisión y lectura — D9 |
| `infrastructure/persistence/postgres/drive_sync_event_log_repository.py` | Crear | `INSERT` multi-fila; `SELECT` keyset — D3/D4 |
| `api/routers/drive_sync_events.py` + registro en `api/main.py` | Crear | `GET /collections/{id}/drive-sync-events` — D4/D12 |
| `api/schemas/drive_sync_events.py` | Crear | Response models + `Literal` re-exportado del servicio — D2 |
| `application/use_cases/sync_drive_corpus.py` | Modificar | ~24 puntos de emisión, **por símbolo, no por línea** — D13 |
| `infrastructure/workers/sync_drive.py` | Modificar | `record_run` por corpus/rescate + guards de SFV-002 — D1/D8 |
| `api/settings.py` | Modificar | `drive_sync_event_log_enabled`, `drive_sync_event_page_size`/`_max` — D4/D9 |
| `ports/drive_sync_repository_port.py:74-75` | Modificar | Se van los dos campos muertos — D6 |
| `infrastructure/persistence/postgres/drive_sync_repository.py:66,94,321-322` | Modificar | Ídem — D6 |
| `tests/integration/test_drive_sync_repository.py:179` | Modificar | Se borra el assert que no puede fallar — D6 |
| `types/api.ts` | Modificar | `DriveSyncEventCode`, `DriveSyncEvent`, `DriveSyncEventPage` — D2 |
| `lib/driveSyncEventCopy.ts` | Crear | `Record<DriveSyncEventCode, string>` — D2 |
| `lib/api/useDriveSyncEvents.ts` | Crear | Query keyset + polling — D4/D15 |
| `app/(app)/drive-sync-log/page.tsx` | Crear | Pantalla, `min-h-full` — D7/D14 |
| `components/molecules/DriveSyncEvents{TableSection,Table}.tsx` | Crear | Copian la forma de `Sources*` — D14 |
| `components/organisms/UserMenuClient.tsx` | Modificar | Entrada + `onClick` que cierra el menú — D7/D15 |
| `tests/unit/lib/driveSyncEventsWireContract.test.ts` | Crear | Pie 3 del vocabulario — D2 |
| `tests/unit/lib/api/useLinkFolder.test.ts` | Crear | Deuda de coverage — D16 |
| `lib/pagination.ts:5-13` | Modificar | **Sólo el docstring**: deja de ser cierto que ningún endpoint está paginado — V3 |
| `lib/syncStatus.ts`, `lib/pagination.ts` (código) | **Sin cambios** | D14 — se reusa el componente, no el cálculo |
| `.../postgres/chunk_repository.py` | **Sin cambios** | D5 |
| `application/services/drive_file_transitions.py` | **Sin cambios** | Las decisiones puras no cambian; la emisión ocurre en el llamador |
| `lib/navigation/modules.ts` | **Sin cambios** | La navegación admin no pasa por ahí |
| `openspec/specs/{drive-sync,rls-multitenancy,api-endpoints,sources-management}` | Modificar | Deltas + nueva capability `drive-sync-event-log` |

## Estrategia de testing — qué doble mata qué mutante

| Capa | Qué verifica | Doble / instrumento | Mutante que MUERE |
|---|---|---|---|
| Unit (py) | Guard de import-time del vocabulario | `monkeypatch` sobre `EVENT_SEVERITY` + `importlib.reload` | Borrar el `raise RuntimeError` |
| Unit (py) | Cada punto del motor emite **el** código correcto | Doble de `DriveSyncEventLogPort` que acumula; assert sobre `(code, payload keys)` | Cambiar `fetch_failed` por `too_large` en una rama |
| Unit (py) | **`unattributed` deja traza** (hoy no la deja) | Mismo doble; feed con un archivo fuera de toda carpeta vinculada | Quitar la emisión en `_record_intention` |
| Unit (py) | Truncado de `message` a 2000 | — | Subir/quitar el corte |
| Unit (py) | SFV-002: cada consulta degrada por separado | Doble de runtime cuyo `list_corpora` levanta / cuyo `list_pending_initial_syncs` levanta | Quitar cualquiera de los dos `except`; y **`corpora` sin ligar** mata al mutante que borra la inicialización |
| Unit (py) | Codificación/decodificación del cursor; cursor inválido ⇒ 422 | — | Degradar un cursor malformado a "desde el principio" |
| Integración | RLS `ENABLE`+`FORCE` en las dos tablas | `pg_class.relrowsecurity/relforcerowsecurity` | Olvidar el `FORCE` |
| Integración | **Cross-tenant**: GUC=org A no ve filas de org B, y un `INSERT` con `org_id`=B bajo GUC=A falla | testcontainers, dos orgs | Quitar el `WITH CHECK` |
| Integración | Fail-closed: sin GUC, `count(*) = 0` sin excepción | — | Quitar el `NULLIF` (pasaría a 500) |
| Integración | **El rol de barrido inserta con GUC y NO sin GUC** | Conexión con `mobeats_drive_sync` | Agregar `TO mobeats_app` a la policy (el motor dejaría de escribir) **o** olvidar el `GRANT INSERT` sobre la tabla nueva |
| Integración | Append-only por privilegio: `mobeats_app` no puede `INSERT/UPDATE/DELETE`; el barrido no puede `DELETE` | — | Agregar `DELETE` al loop de grants |
| Integración | **Atomicidad (D9)**: si el `INSERT` de eventos falla, la transición **tampoco** persiste | Código fuera del `CHECK` inyectado en el emisor | Mover el `INSERT` a otra transacción, o envolverlo en `try/except` |
| Integración | Flag apagado ⇒ cero filas y la corrida termina `ok` | `DRIVE_SYNC_EVENT_LOG_ENABLED=false` | Ignorar el flag |
| Integración | **Borde de keyset**: 3 filas con el **mismo `occurred_at`**, `limit=2` ⇒ ninguna se duplica ni se pierde | Lote multi-fila real | Quitar `seq` del `ORDER BY` o del predicado |
| Integración | Endpoint: alcance por colección; una colección ajena ⇒ 403/0 filas | httpx | Sacar el `require()` o el filtro por colección |
| Integración | **El orden NO depende de `last_seen_at`** | `touch_file_state` sobre una fila vieja ⇒ el listado **no** se reordena | Ordenar por `last_seen_at` |
| Contrato (ts) | La unión TS == `EVENT_CODES` de Python, **exacto** | `readFileSync` del módulo Python (patrón `usersWireContract.test.ts`) | Agregar un código sólo en Python |
| Typecheck (ts) | `Record<DriveSyncEventCode, string>` completo | `npm run typecheck` (gate) | Borrar una clave del copy |
| Unit (ts) | `useLinkFolder`: URL, método, cuerpo y **las dos** invalidaciones | Mock de `@/lib/api/client` + `QueryClient` real con `invalidateQueries` espiado. **No se mockea el hook** | Invertir `["areas"]` ↔ `["areaDetail", areaId]`; borrar la segunda invalidación |
| Unit (ts) | La pantalla refresca por polling/botón, no por navegación | Timers falsos | Quitar `refetchInterval` |
| Guards transversales | `token-ledger`, `no-hardcoded-colors`, `no-light-mode-tokens`, `no-viewport-height-in-app-shell-pages`, **`native-control-themed-background`**, frontera de imports | Ya existen | Van **siempre** en el set dirigido: cruzan archivos |
| **Mutación (obligatoria, al final)** | Guard de import-time, policy RLS, selección de código por rama, borde del keyset | Backup re-tomado **inmediatamente antes** de cada ronda, verificado por hash antes y después; revertir con `cp`, jamás `git checkout --` | — |

## Threat matrix

**N/A** — no hay routing dinámico, comandos de shell, subprocesos, automatización de VCS/PR ni
clasificación de archivos ejecutables. Dos guardas igual, porque la entrada es de usuario y la
salida se renderiza:

1. El `before` del endpoint es un **cursor opaco validado**; malformado ⇒ 422. Nunca se interpola
   en SQL: se decodifica a `(timestamptz, bigint)` y viaja como parámetro.
2. `payload` y `message` se renderizan como texto por React. **MUST NOT** usarse
   `dangerouslySetInnerHTML` en la pantalla: el contenido incluye nombres de archivo de Drive, que
   son entrada de un tercero.

## Migración y rollout

1. Migración aditiva (2 tablas) + destructiva acotada (2 columnas muertas, D6). El grep de
   referencias normativas a esas columnas va **en el mismo commit**.
2. Se despliega con `DRIVE_SYNC_EVENT_LOG_ENABLED=true`; la palanca de rollback es apagarlo (D9).
   Rollback completo: `alembic downgrade` — la bitácora no la lee ningún camino de producción
   existente y nada la referencia, así que dropearla no deja huérfanos.
3. Primera corrida inicial contra una carpeta real ⇒ `events_emitted` da **la primera medición de
   volumen que este repo nunca tuvo**, y con ella se contrasta el disparador de D3.
4. Frontend: quitar el `<Link>` de `UserMenuClient.tsx` oculta la pantalla sin tocar el backend.

## Las tres preguntas que el repo exige

1. **¿Qué pierde el usuario que hoy tiene?** Nada visible: la bitácora **agrega**. D5 deja D22 y el
   upsert intactos, así que el badge de `/sources` se comporta idéntico. Lo único que se retira son
   dos columnas que **nunca se escribieron** y un assert que no podía fallar (D6). El riesgo real es
   de orden: si la cronología se tomara de `last_seen_at`, el usuario vería una historia falsa —
   por eso D11 lleva test propio.
2. **¿Qué pasa si una operación async resuelve cuando el componente ya no está?** La pantalla nueva
   es de **lectura pura**: no hay mutación, por lo tanto no hay `onSuccess` de nivel hook que
   sobreviva al desmontaje (D15). Donde sí aplica es en el ítem 3 del alcance: `useLinkFolder` tiene
   un `onSuccess` **de nivel hook** con dos invalidaciones, y su test nuevo assertea contra
   `apiClient` e `invalidateQueries` sin mockear el hook (D16).
3. **¿Qué controles navegan a la URL que este cambio congela?** La entrada nueva del menú de
   usuario. Click estando ya en `/drive-sync-log` ⇒ **no hay cambio de estado**, y por eso la
   frescura es polling + botón (D15). El `onClick={() => setOpen(false)}` **no es opcional**: sin él
   el dropdown queda abierto tapando la página destino, porque una transición dentro de `(app)` no
   remonta el menú.

## Preguntas abiertas

- [ ] **Q1 — Nombres del vocabulario contra el spec.** Este design fija 25 códigos en inglés
      snake_case (D13). El spec corre en paralelo y es **autoritativo sobre los nombres**:
      `sdd-tasks` MUST reconciliar los dos vocabularios **antes** de escribir las unidades. Es
      exactamente la Q5 que el ciclo anterior dejó abierta y que costó reconciliación tardía.
- [ ] **Q2 — ¿La pantalla muestra eventos de corrida junto a eventos de archivo?** D1 las separa en
      dos tablas; el spec debe decir si la pantalla es una sola tabla de eventos de archivo con un
      encabezado de "última corrida", o dos secciones. Cambia la forma del endpoint (uno o dos).
- [ ] **Q3 — ¿El endpoint expone también un filtro por `file_id`?** El índice
      `(org_id, file_id, occurred_at DESC)` lo habilita barato y "la historia de este archivo" es la
      pregunta natural desde `/sources`. Queda fuera del alcance mínimo hasta que el spec lo pida.
- [ ] **Q4 — Deriva declarada**: `collections.drive_sync_state` usa valores en español mientras el
      resto del cable usa inglés (V6). No se arregla en este ciclo; queda anotado para que no se lea
      como precedente.
