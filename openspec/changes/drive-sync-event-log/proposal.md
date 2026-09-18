# Proposal: drive-sync-event-log

> Carril **Grande** (tabla nueva + RLS + multitenancy). Artefactos en español neutro, como el resto
> de `openspec/specs/`.
>
> **Trazabilidad al PRD — declarada, no inventada.** El PRD §7 *Observabilidad* cubre OTel/SigNoz,
> o sea observabilidad **de operador**. Una bitácora **dentro de la aplicación, para el
> administrador** no está en el PRD: es un requerimiento del usuario que lo extiende. Se deja dicho
> en vez de forzar una sección que no aplica.

## Intent

El administrador no tiene forma de saber qué pasó con la sincronización de Drive. Los eventos existen
sólo como `logger.info/warning` con texto en español y `%s`-formatting, sin códigos estables, y el
resumen del cron (`sync_drive.py:384-400`) vive únicamente en el log de arq. **Hoy la aplicación
olvida activamente**: el upsert de `drive_file_state` (`drive_sync_repository.py:265-284`) pisa
`state`, `content_hash`, `source_id`, `export_mime`, `suspended_from_collection_id` y `last_seen_at`
en cada transición — la fila de estado ES el mecanismo de olvido — y D22
(`chunk_repository.py:176-183`, `:215-222`) borra la clave `error` de `config` en toda transición no
`failed`, perdiendo el mensaje.

Encuadre cerrado por el usuario y **no reabrible**: la bitácora es **historia y diagnóstico a la
vez**, es decir un **log de eventos append-only dentro de la aplicación**, no una vista derivada del
estado actual.

**Por qué ahora.** El ciclo anterior dejó dos reservas que tocan exactamente este código y que
conviene pagar en el mismo ciclo Grande (regla 5 de `CLAUDE.md`: agrupar lo que exige carril Grande).

## Scope

### In Scope

1. **La bitácora** — tabla(s) de eventos con RLS, emisión desde el motor de sync, endpoint de
   lectura y pantalla de administración.
2. **SFV-002** — `sync_drive.py:315` (`list_pending_initial_syncs()`) y `:345` (`list_corpora()`)
   están dentro de un `try` que **sólo tiene `finally` (`:381`), no `except`**. Verificado contra el
   árbol. Una excepción —caso obvio: código desplegado antes de `alembic upgrade head`— propaga
   fuera de `run_drive_sync` y **ningún corpus corre**. Los `except` existentes son por carpeta
   (`:318`) y por corpus (`:353,:362`) y no cubren ninguna de las dos consultas.
3. **Deuda de coverage de `useLinkFolder`** — `lib/api/useLinkFolder.ts` no tiene test propio y su
   único consumidor lo mockea entero (`AreaDetail.test.tsx:24`). Sin cubrir: URL, cuerpo y **las dos
   invalidaciones** de `onSuccess` (`["areas"]` y `["areaDetail", areaId]`). La segunda es la que
   evita que la pantalla quede mostrando el estado viejo. La aserción **MUST** apuntar a `apiClient`
   y a `invalidateQueries`; mockear el hook hace que el test pase con la implementación correcta **y**
   con una que invierta las claves.

### Out of Scope (no-goals explícitos)

| No-goal | Razón |
|---|---|
| **Crear la fila de cursor al vincular la carpeta** | Evaluada y **descartada para este ciclo**. El beneficio es menor de lo que se creía: el cursor es **por unidad de Drive**, no por carpeta, así que no elimina la consulta a `collections` — sólo le cambia el rol. Y tiene tres riesgos no cosméticos, uno de los cuales **reintroduce el BLOCKER que el ciclo anterior arregló** (el rescate se apoya en que la carpeta a rescatar es justamente la que NO tiene cursor). |
| Exportar la bitácora (CSV/descarga) | Refinamiento posterior; no hace falta para "ver qué pasó". |
| Alertas, notificaciones o reintentos disparados desde la bitácora | La bitácora **lee**; no cambia el motor de reintentos. |
| Reemplazar SigNoz/OTel | Son observabilidad de operador. Conviven. |
| Bitácora de ingesta no-Drive, de auth o de RBAC | El vocabulario de eventos se diseña para Drive; generalizar sin un segundo consumidor real es sobre-construir. |
| Paginación server-side genérica para el resto de los endpoints | Si este endpoint nace paginado (decisión D4), la generalización es otro cambio. |

## Capabilities

### New Capabilities
- `drive-sync-event-log`: log append-only de eventos de sincronización de Drive (vocabulario de
  eventos, emisión, retención, lectura) y su pantalla de administración.

### Modified Capabilities
- `drive-sync`: el motor **MUST** emitir eventos; qué pasa con `consecutive_failures` y
  `last_dispatched_at`; el guard de SFV-002 sobre las dos consultas de arranque del barrido.
- `rls-multitenancy`: el requirement `rls-en-las-tablas-nuevas-del-sync-de-drive`
  (`spec.md:306`) enumera las tablas del sync; la tabla nueva **MUST** entrar ahí.
- `api-endpoints`: endpoint nuevo de lectura de la bitácora.
- `sources-management` y/o `frontend-app-shell`: según dónde viva la pantalla (decisión D7).

## Approach

Tabla(s) append-only siguiendo el precedente estructural de `conversation_messages`
(`20260820_0001:149-169`): sólo INSERT, `created_at` con default, payload `jsonb`, FK compuesta,
columnas nullables por diseño para el caso fallido. Migración calcada de la plantilla
`20260916_0001_a0b1c2d3e4f5_drive_sync_state.py`: `org_id NOT NULL REFERENCES orgs(id)`,
`UNIQUE (id, org_id)`, FKs **compuestas**, `ENABLE` **y** `FORCE`, policy `tenant_isolation_*` con
`NULLIF(current_setting('app.current_org_id', true), '')::uuid`.

**Tres trampas que la migración no muestra al leerla** y que el diseño MUST tratar explícitamente:

1. Una policy **sin cláusula `TO` es permisiva para todos los roles y se combina con OR**. Ya produjo
   una fuga cross-tenant medida en el ciclo anterior.
2. El `NULLIF` no es adorno: en conexión de pool el GUC vuelve cadena vacía tras el COMMIT y
   `''::uuid` da 500.
3. La FK compuesta tampoco: **la validación de una FK no pasa por RLS**.

**Quién escribe.** El rol de barrido `mobeats_drive_sync` es NOLOGIN/NOBYPASSRLS y **no puede
escribir** porque `tenant_isolation_*` no lleva `TO`. La escritura de la bitácora tiene que ir por el
**rol de aplicación con el GUC puesto**. Esto es una restricción de arquitectura, no un detalle.

**Eje temporal.** `last_seen_at` **MUST NOT** usarse como eje cronológico: además de "cuándo lo
vimos" es la **clave de justicia del despacho** (`ORDER BY last_seen_at`), y `touch_file_state` la
mueve *sin que pase nada*. Usarla daría una cronología falsa. El evento lleva su propio timestamp.

**Frontend.** Se **reusan tal cual** `TablePagination`, `lib/pagination.ts`, las primitivas de
`components/ui/table.tsx`, `Badge` y `syncStatusLabel` (`lib/syncStatus.ts:63`). Se **copia la
forma**, no el código, de `SourcesTableSection` (orden obligatorio **filtrar → ordenar → paginar**,
pinneado por spec), `SourcesTable` (`COLUMNS` como tabla de datos que genera dos filas de header),
`SortControl` (botón real dentro del `<th>`, `aria-sort` en el `<th>`) y `ColumnFilter`.

**La navegación admin NO va por `lib/navigation/modules.ts`** (ese registro tiene dos módulos de chat
y su requirement fue REMOVED): las cuatro pantallas admin son `<Link>` cableados a mano en
`UserMenuClient.tsx:174-282`, gateados con `canDo(...)`, y el `onClick` que cierra el menú **no es
opcional**.

## Decisiones abiertas (se resuelven en `design`, no acá)

| # | Decisión | Opciones / dato que falta |
|---|---|---|
| **D1** | **¿Uno o dos granos de evento?** | El resumen del cron es una **corrida**; lo que le pasa a un archivo es un **evento de archivo**. Son grados distintos: mezclarlos en una tabla produce filas con la mitad de las columnas nulas. Hay precedente de dos granos en el repo. |
| **D2** | **Vocabulario cerrado de eventos** | Hoy **no existe**. Los únicos identificadores estables son `DRIVE_FETCH_FAILURE_PREFIX` y `DRIVE_TOO_LARGE_FAILURE_PREFIX` (`sync_drive_corpus.py:92,101`), apareados **a mano** con `FAILURE_REASON_COPY` del frontend, sin nada que verifique la pareja. El diseño MUST hacer que la pareja nueva **no pueda** degradar en silencio; el precedente que sí funciona es `Record<SyncStatus, string>` (`lib/syncStatus.ts:40-48`), donde omitir una clave es error de compilación. |
| **D3** | **Retención** | **No hay ninguna medición de volumen y no existe ninguna convención de retención en el repo** (cero TTL, cero particionado, cero job de purga). El despacho está acotado (20 en vuelo, cron cada 15 min ⇒ cota superior ~1.920 eventos/día en todo el sistema: esa mitad es chica). El **descubrimiento NO está acotado**: el listado inicial hace BFS completo, así que vincular una carpeta grande emite N eventos en una corrida, con N = tamaño de la carpeta, y **nadie midió cuán grande es una carpeta de Tekiio**. Decisión: medir una carpeta real antes de fijar política, o definir una política que no dependa del volumen. |
| **D4** | **¿El endpoint nace paginado?** | **Ningún endpoint del repo lo está hoy**: todo es paginación client-side sobre el set completo. Una bitácora es más grande que una lista de fuentes. |
| **D5** | **D22 y el upsert de estado** | Conservar el diagnóstico en el log **probablemente** permite dejar D22 como está — sigue siendo correcto que una fuente sana no lleve el badge viejo. **Es una decisión, no un hecho.** Ídem el upsert de `drive_file_state`: el log lo vuelve tolerable, no correcto. |
| **D6** | **`consecutive_failures` y `last_dispatched_at`** | Ambas **verificadas muertas** contra el árbol: `consecutive_failures` se declara (`20260916_0001:108`), se lee (`drive_sync_repository.py:322`) y se resetea a 0 (`:94`), y **no hay un solo `+ 1`**; hay un test que assertea `== 0` y **no puede fallar** (`test_drive_sync_repository.py:179`). `last_dispatched_at` se declara (`:107`), se mapea (`:321`) y **nunca se escribe**. Opciones: la bitácora las **reemplaza** (y se retiran), se **arreglan**, o se **retiran** a secas. **No quedan como están sin decir por qué.** |
| **D7** | **Dónde vive la pantalla** | Ruta hermana con entrada en `UserMenuClient.tsx`, o ruta anidada bajo fuentes. Hay precedente de anidado en áreas y en roles. |

## Las tres preguntas que este repo exige antes de delegar

1. **¿Qué pierde el usuario que hoy tiene?** Nada de lo visible: la bitácora **agrega** una pantalla y
   no reemplaza el badge de estado de `sources-management`. El riesgo real es de otro tipo — si D5
   resuelve "cambiar D22 o el upsert", el badge actual sí cambiaría de comportamiento. **Mientras D5
   quede en "dejar como está", no hay pérdida.** Y el orden de lectura sí importa: el usuario hoy ve
   las fuentes ordenadas por su propio criterio; la bitácora debe ordenar por **su** timestamp de
   evento, nunca por `last_seen_at` (ver "Eje temporal"), o la cronología miente.
2. **¿Qué pasa si una operación async resuelve cuando el componente ya no está?** La pantalla es de
   **lectura**; no hay mutación que invalide. Pero el `onSuccess` **de nivel hook** de TanStack
   **sobrevive al desmontaje** —ya costó un CRITICAL— y el item 3 del alcance toca exactamente un
   `onSuccess` de nivel hook (`useLinkFolder`). El test de esa deuda MUST cubrir las dos
   invalidaciones; si en `design` aparece alguna mutación en la pantalla nueva, vuelve a aplicar.
3. **¿Qué controles navegan a la URL que este cambio congela?** La pantalla nueva agrega una URL. Si
   se elige la opción "ruta anidada bajo fuentes" (D7), **un `<Link>` desde la pantalla de fuentes a
   esa ruta estando ya en ella no produce cambio de estado** — es el bug de "Nueva consulta",
   reportado dos veces. El diseño MUST decir qué pasa al hacer click en la entrada del menú estando
   ya en la pantalla, y el `onClick` que cierra el menú de usuario **no es opcional**.

## Affected Areas

| Área | Impacto | Descripción |
|---|---|---|
| `apps/backend/.../postgres/versions/` | New | Migración de la(s) tabla(s) de eventos + RLS |
| `apps/backend/.../ports/` + `.../persistence/postgres/` | New | Puerto y repositorio de escritura/lectura de eventos |
| `.../application/use_cases/sync_drive_corpus.py` | Modified | Emisión de eventos; vocabulario estable |
| `.../infrastructure/workers/sync_drive.py` | Modified | Evento de corrida + guard SFV-002 en `:315` y `:345` |
| `.../api/` | New | Endpoint de lectura (paginado según D4) |
| `apps/frontend/app/...` + `components/...` | New | Pantalla de bitácora |
| `apps/frontend/components/.../UserMenuClient.tsx` | Modified | Entrada de navegación gateada con `canDo` |
| `apps/frontend/lib/api/useLinkFolder.ts` | Modified (tests) | Test propio de la deuda de coverage |
| `openspec/specs/{drive-sync,rls-multitenancy,api-endpoints,sources-management}` | Modified | Deltas |

## Risks

| Riesgo | Prob. | Mitigación |
|---|---|---|
| **Policy RLS sin `TO` ⇒ fuga cross-tenant** | Media | Ya pasó en el ciclo anterior. Test de integración cross-tenant explícito + mutación sobre la policy. No se ve leyendo la migración. |
| **Volumen del log sin acotar** (D3) | **Alta** | El BFS inicial no está acotado y nadie midió una carpeta real. Medir antes de fijar retención, o diseñar una política independiente del volumen. |
| **Vocabulario de eventos que degrada en silencio** (D2) | Alta | Es el modo de falla **ya observado** con `FAILURE_REASON_COPY`. Exigir un mecanismo que falle en compilación, no una convención. |
| **El rol de barrido no puede escribir** | Certeza | Restricción conocida: la escritura va por el rol de aplicación con el GUC puesto. Si el diseño la ignora, el motor no escribe nada y los tests de unidad no lo ven. |
| **Guardas de frontend que muerden** | Media | `no-viewport-height-in-app-shell-pages`, `no-hardcoded-colors` (allowlist vacía), `no-light-mode-tokens`, `token-ledger`, y sobre todo **`native-control-themed-background`**: su escaneo es **textual** y exige `bg-*` incondicional en el propio tag de cada `<input>/<select>/<textarea>`; un `bg-*` en una constante compartida **es invisible para el guard**. Incluir los guards transversales en todo set dirigido. |
| **Frontera de imports** | Baja | `components/` y `app/` **MUST NOT** importar `lib/api/client.ts`, ni type-only. Hay tests de frontera que lo atrapan. |
| **Carpeta de spec con MUST colgado** | Media | Si D6 retira columnas, grepear las referencias normativas en el **mismo** commit (van cinco casos en el repo). |

## Rollback Plan

- **Migración**: `alembic downgrade` de la revisión nueva. La tabla es **append-only y no la lee
  ningún camino de producción existente**, así que dropearla no deja huérfanos — salvo la FK
  compuesta, que el downgrade elimina junto con la tabla.
- **Emisión**: el motor debe seguir funcionando con la bitácora apagada. Si la emisión se aísla
  detrás del puerto, revertir es quitar el adaptador; **el fallo al escribir un evento MUST NOT
  abortar la sincronización** (es una decisión que `design` debe normar, y es también el rollback
  barato).
- **Frontend**: quitar el `<Link>` de `UserMenuClient.tsx` oculta la pantalla sin tocar backend.
- **SFV-002 y la deuda de coverage** son revertibles por separado: no dependen de la bitácora.

## Dependencies

- Docker arriba antes de cualquier fase que toque persistencia (`docker version`, **nunca** los
  puertos): sin daemon, los tests de integración se auto-saltean y la suite reporta éxito igual.
- `KB_REQUIRE_INTEGRATION=1` para que un salteo cuente como fallo.
- Medición de tamaño de una carpeta real de Drive para cerrar D3 (ver Risks).

## Success Criteria

- [ ] El administrador ve, en una pantalla de la aplicación, qué archivos sincronizaron OK y cuáles
      fallaron, con el detalle relevante de cada éxito y cada error.
- [ ] Un fallo cuyo mensaje hoy se pierde (D22, o el upsert de `drive_file_state`) queda **legible
      después** de que la fuente vuelve a estado sano.
- [ ] La cronología mostrada no depende de `last_seen_at`.
- [ ] Existe un test de integración cross-tenant que **falla** si la policy se escribe sin `TO`.
- [ ] Un evento nuevo sin su copy correspondiente **no compila** (o falla un gate), en vez de
      degradar en silencio como hoy.
- [ ] Una excepción en `list_pending_initial_syncs()` o en `list_corpora()` **no impide** que corra
      el resto del barrido, y existe un test que lo prueba.
- [ ] `useLinkFolder` tiene test propio que assertea contra `apiClient` e `invalidateQueries`, y que
      **falla** si se invierten las dos claves de invalidación.
- [ ] Las siete decisiones abiertas están resueltas y registradas en `design.md`; `consecutive_failures`
      y `last_dispatched_at` no quedan como están sin una razón escrita.
- [ ] Suite completa verde **una vez**, en gates, con mutación sobre la policy RLS y sobre el
      vocabulario de eventos (son guards / fronteras de seguridad).

## Proposal question round

El usuario ya cerró la pregunta de encuadre (historia **y** diagnóstico ⇒ log append-only). Quedan
**tres** preguntas de producto que `design` no puede inventar. Si no se contestan, se toman los
supuestos de la derecha y quedan marcados como tales.

| Pregunta | Supuesto si no se contesta |
|---|---|
| **¿Cuánto tiempo hacia atrás necesita ver el administrador?** (un día, la última corrida, el último mes) Es lo que cierra D3 sin esperar una medición de volumen. | 30 días, con purga. |
| **¿Quién puede ver la bitácora?** ¿Cualquier administrador de la organización, o hay información sensible en los nombres de archivo que exija un permiso propio? | El mismo permiso que ya gatea la gestión de fuentes. |
| **Cuando un archivo falla y después se recupera, ¿el administrador quiere ver las dos filas o sólo el desenlace?** Es lo que separa "bitácora" de "lista de problemas abiertos" y condiciona D1. | Las dos: es un log, no un estado. |
