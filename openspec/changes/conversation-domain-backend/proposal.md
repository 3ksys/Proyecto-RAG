# Proposal: conversation-domain-backend (lote #2b-1)

> Mitad **backend** del lote #2b (dominio de conversación). **Cero UI.**
> La mitad de interfaz es `figma-conversation-domain-ui` (#2b-2) y se propone por separado,
> una vez que este contrato HTTP quede cerrado.
>
> Espejo openspec del topic de Engram `sdd/conversation-domain-backend/proposal`.
> Insumo único: `openspec/changes/figma-conversation-domain/exploration.md` (Engram #2115).
> Costura del alcance: exploración §7.
> Árbol de referencia: `dev` @ `a19a9e8`, limpio. Rama nueva a partir de `dev`.
>
> **Trazabilidad — y declaración explícita de hueco de PRD.**
> `openspec/config.yaml:47` exige referencia a la sección del PRD. **El PRD v1.0.0 NO cubre esta
> capacidad**: `docs/requirements/prd-knowledge-platform-v1.0.0.md:89` afirma lo contrario
> ("Stateless services: toda la sesión se maneja vía JWT"). No se inventa una sección que no
> existe. El ancla real es el relevamiento de casos de uso:
> **BB14 — "Estado/historial por usuario interno"**
> (`docs/planning/use-cases/03-onboarding-rrhh.md:223`, con `:43` — "`/query` es stateless; sin
> historial de conversación server-side") y `docs/planning/use-cases/06-desarrollo-it.md:420-428`,
> que clasifica la familia BB1/BB14 como "el gap ARQUITECTÓNICO más transversal de todo el
> relevamiento". Consecuencia: al archivar, el PRD debe recibir una sección de persistencia de
> conversación o una nota de desvío; este cambio la deja identificada, no la escribe.

## Purpose

Dar a `/query` una memoria por persona: el turno que hoy vive en `useState` del navegador pasa a
ser una fila con dueño, orden y actividad, expuesta por un contrato HTTP que la mitad de UI pueda
consumir sin volver a decidir nada de dominio.

## Intent

**Problema de negocio.** Hoy una consulta y su respuesta existen mientras la pestaña esté abierta.
Recargar la borra. El usuario no puede retomar una investigación, ni citarla, ni compararla con la
de ayer; cada sesión arranca de cero. Para el onboarding de RRHH y para IT (BB14) eso convierte una
herramienta de consulta en una herramienta de consulta *de un solo uso*, y es la razón por la que el
relevamiento marcó este gap como el más transversal.

**Usuarios y momento.** Analyst y viewer, en el momento en que una pregunta genera otra. La
urgencia es de retención de contexto: sin historial server-side no hay hilo, y sin hilo el producto
que Figma dibuja (una lista de "TUS consultas" con título y renombrado) no tiene sujeto.

**Brecha del estado actual, verificada.** La entidad conversación no existe en ninguna capa del
backend. `POST /query` no acepta ni devuelve identificador de conversación; su contrato declarado
vive en `openspec/specs/api-endpoints/spec.md:177` y su cableado en
`openspec/specs/query-answering/spec.md:213-233`. No hay tabla, ni puerto, ni adaptador, ni
migración. **Y hay un blocker de diseño**: la tabla `users` existe con RLS y `UNIQUE (id, org_id)`
lista para FK compuesta, pero está **vacía en todo entorno real** — `claims.sub` tiene cero
ocurrencias en `apps/backend/src`, `users` sólo aparece en las dos migraciones que la crean, y
`apps/backend/scripts/seed_tenant.py:86,94` siembra `orgs` y `projects` y NO `users`. No existe
mapeo `sub ↔ users.id` en ninguna parte. `UserId` (`domain/value_objects/ids.py:88-104`) tiene cero
consumidores.

**Resultado esperado.** Un turno persistido en la misma transacción que lo produce, una lista de
conversaciones propias ordenada por actividad, y un endpoint de renombrado — todo aislado por RLS
en dos ejes: organización y persona.

## Scope

### In Scope

| # | Entregable |
|---|---|
| 1 | **Fase 0**: test de head único de Alembic (única deuda de backend encontrada, §Fase 0) |
| 2 | `ConversationId` en `domain/value_objects/ids.py` + entidades `Conversation` y `ConversationMessage` en `domain/entities/` |
| 3 | `ports/conversation_repository_port.py` con dataclasses frozen angostas de proyección |
| 4 | `infrastructure/persistence/postgres/conversation_repository.py` (constantes `sa.text(...)` a nivel de módulo) |
| 5 | Migración `f7a8b9c0d1e2`: dos tablas, RLS de dos ejes, trigger de `updated_at`, grants |
| 6 | GUC `app.current_user_sub` en `set_tenant_guc` + política que lo consume (D6, D7) |
| 7 | `api/schemas/conversations.py` + `api/routers/conversations.py` + `include_router` en `main.py` |
| 8 | `POST /query`: `conversation_id` opcional de entrada, `conversation_id` + `message_id` de salida, persistencia en la MISMA transacción (5.1-A) |
| 9 | Suite: unitarios de entidad/puerto + integración de RLS contra PostgreSQL real + reversibilidad de la migración |

### Out of Scope — con su razón, para que un lote posterior no lo redescubra

| Fuera | Por qué |
|---|---|
| **Toda la UI** | Es #2b-2. Ni un archivo de `apps/frontend` se toca en este cambio |
| **Borrado de conversaciones** | Figma no muestra afordancia y el contenido del dropdown del navbar es un hueco abierto del archivo (exploración §9). Sin diseño no hay decisión soft/hard delete que tomar |
| **Persistencia de feedback** | #2a la declaró fuera de alcance con razón explícita. Agregarla acá metería una tercera tabla y una decisión de producto sin diseño |
| **Titulado por LLM** | Costo, latencia y una nueva modalidad de falla para producir una etiqueta. El renombrado inline ya le da control al usuario (D8) |
| **Provisioning de `users`** | Es un change propio: mapeo `sub ↔ id`, idempotencia, cambio de email, `display_name`, RLS en una tabla que nadie escribe. Bloquearía #2b entero (exploración §5.2-C) |
| **Paginación de turnos por cursor** | El primer corte acota con `limit`/`before` y un máximo duro; el cursor opaco es refinamiento posterior |
| **Deuda de frontend (`FIXVAL-001/002`, contradicción de `chat-query`, VER-005/007/009/010)** | Vive en archivos de `apps/frontend`. Es Fase 0 de #2b-2 |
| **`authStore.ts:163` / `chat/page.tsx:60-63`** | Este cambio no transita ese camino: no toca frontend. Sigue siendo change propio |

## Capabilities

### New Capabilities

- `conversation-persistence`: entidad, puerto y adaptador de conversación; las dos tablas con RLS de
  dos ejes (organización y persona); el trigger de `updated_at`; la reversibilidad de la migración.
- `conversation-endpoints`: el contrato HTTP de listado, detalle y renombrado, con su matriz de
  autorización y sus formas de payload.

### Modified Capabilities

- `api-endpoints`: `post-query` (`openspec/specs/api-endpoints/spec.md:177`) declara hoy el payload
  `(question, project_id, top_k)` y el contrato stub de B3. El delta agrega `conversation_id`
  opcional a la entrada y `conversation_id` / `message_id` a la salida, y **deja explícito que el
  endpoint conserva `Action.READ` aunque escriba** (D3).
- `query-answering`: `router-composition-root-set-tenant-guc-antes-de-retrieval`
  (`openspec/specs/query-answering/spec.md:213-233`) fija los **7 pasos exactos** del handler. La
  persistencia del turno agrega pasos dentro de la misma transacción; sin delta, el requirement
  vigente queda contradicho por la implementación.

**Verificado — no hacen falta deltas acá:** `rls-multitenancy:124` dice "el `org_id` y
**opcionalmente** los `project_ids`", y ningún requirement de `guc-runtime-wiring` enumera el
conjunto cerrado de GUCs (`grep` de `current_project_ids` y `set_config` sobre `openspec/specs`:
cero). Agregar un tercer GUC es aditivo y no contradice ningún MUST vigente.
`chat-query`, `frontend-*` y `support-agent-answer-experience` **no cambian**: son de #2b-2.

## Decisions

### D1 — Tenencia por persona: `owner_sub text NOT NULL` sin FK. **Desvío consciente declarado.**

`conversations.owner_sub text NOT NULL`, sin foreign key, más un GUC `app.current_user_sub` y una
política que lo combina con `org_id`. Es la opción **B** de exploración §5.2.

**Razón**: la tabla `users` está vacía en todo entorno real y no existe mapeo `sub ↔ users.id`
(evidencia en §Intent). Una `user_id` con FK compuesta a `users(id, org_id)` —el patrón de cada
tabla del repo— **fallaría en el primer INSERT**. La opción A (sólo `org_id` + `project_id`)
falsifica el producto: Figma dice "TUS consultas" y cada miembro vería las de los demás.

**Costo, en el registro y no al pie**: rompe la simetría de FK compuesta del repo; `owner_sub` es un
string opaco que no se une a nada, así que ninguna consulta puede mostrar un nombre; y si algún día
llega provisioning de `users`, hace falta una migración de backfill `sub → users.id`. Se acepta
porque el costo es de *futuro* y la alternativa es un blocker de *hoy*.

### D2 — La conversación nace con la primera pregunta. **No hay `POST /conversations`.**

`POST /query` con `conversation_id` ausente crea la conversación y devuelve su id; con
`conversation_id` presente agrega el turno. **Razón doble**: (a) un `POST /conversations` explícito
tendría que elegir entre `Action.WRITE` —que deja al `viewer` sin poder tener conversaciones, la
misma regresión que D3 evita— y un segundo endpoint READ-que-escribe, sin beneficio compensatorio;
(b) evita conversaciones fantasma sin turnos en la lista lateral. **Consecuencia para #2b-2**:
`+ Nueva consulta` no llama a ningún endpoint — limpia el composer y la conversación nace al
enviar.

### D3 — `POST /query` conserva `Action.READ` aunque ahora escriba. **Marcado para el review.**

**Razón**: la fila que se escribe es el turno propio de quien pregunta, efecto colateral de una
acción que ya está autorizado a ejecutar. Promoverlo a `Action.WRITE` le negaría al `viewer` la
posibilidad de consultar — una regresión real de producto, no una hipótesis
(`openspec/specs/query-answering/spec.md:255-260` fija por escenario que un `viewer` recibe 200).
Se declara acá para que la lente de review lo evalúe como decisión, no lo descubra como omisión.

### D4 — Todas las rutas de conversación se anidan bajo `/projects/{project_id}`.

**Razón mecánica, no estética**: `api/dependencies/rbac.py:49-90` (`_resolve_project_id`) resuelve
el `project_id` de path o body, y `project_id=""` produce un 403 explícito garantizado por el
guardrail `test_no_protected_endpoint_allows_optional_project_id`. Un `GET /conversations/{id}` no
tiene body ni `project_id` en el path ⇒ 403 sistemático, salvo construyendo maquinaria RBAC nueva
que lea la base antes de autorizar. Anidar reusa el precedente ya probado
`GET /projects/{project_id}/sources` y no toca RBAC.

### D5 — Las rutas de conversación autorizan con `Action.READ`; el límite real lo pone RLS.

`Action.WRITE` en este código gatea cambios al **conocimiento compartido del proyecto** (fuentes,
documentos). El título de la conversación propia no es conocimiento compartido. La frontera real es
`owner_sub`, y la impone la base con RLS, no el código de aplicación. **Requiere confirmación del
usuario** (ver §Proposal question round, pregunta 1): si se prefiere `Action.WRITE` para el
renombrado, un `viewer` podrá tener conversaciones pero no titularlas.

### D6 — El GUC vacío **filtra 0 filas**; el fallo ruidoso vive en el borde.

La política nueva usa `NULLIF(current_setting('app.current_user_sub', true), '')`, el mismo
tratamiento defensivo que `app.current_org_id` — con una corrección real detrás
(`20260605_0001_b3c4d5e6f7a8:21-24` y `20260603_0001:170-177`): tras el reset de `SET LOCAL` en una
conexión de pool el GUC devuelve **string vacío, no NULL**, y un cast crudo levantaría un 500 en vez
de filtrar. `owner_sub` es `text`, así que no hay cast, pero `NULLIF` sigue siendo necesario:
`owner_sub = ''` haría *match* con una fila cuyo dueño sea la cadena vacía, mientras
`owner_sub = NULL` es falso para todas.

**Por qué filtrar y no fallar**: RLS es contención, y fail-closed en RLS significa *cero filas*. El
fallo ruidoso corresponde al borde y ya existe: `require(action)` rechaza una request sin claims
válidos antes de tocar la base. Se agrega, además, una guarda explícita que rechaza un `sub` vacío
ANTES de abrir la transacción, con el mismo criterio que `_resolve_project_id` le da a
`project_id=""`. Así una política que raje donde su hermana filtra deja de ser posible.

### D7 — Un GUC nuevo aterriza SÓLO con política que lo consume y test que la fija.

`app.current_project_ids` se setea en `tenant_guc.py:38,59-62` y **ninguna política lo consume**:
es un GUC decorativo. Para que `app.current_user_sub` no corra la misma suerte, la política que lo
consume viaja en la **misma migración** que la columna, y un test de integración falla si la
política se cae — el negativo explícito: dentro de la misma organización, el dueño A no ve la
conversación del dueño B. Precedentes de forma:
`tests/integration/test_chunks_persistence_rls.py`, `tests/integration/test_reconciler_role_policy.py`.

### D8 — Título derivado de la primera pregunta, truncado. Sin LLM.

Un título es una etiqueta; generarlo con el modelo agrega costo, latencia y una modalidad de falla
nueva a un endpoint que ya es el más caro del sistema. El truncado es determinista y testeable, y el
renombrado (D5) le da control al usuario. El largo exacto y el tratamiento del corte (palabra
completa vs. carácter) los fija `sdd-spec`.

### D9 — `updated_at` por TRIGGER, más un *touch* explícito del padre al insertar un turno.

El patrón es el de `20260816_0001_e6f7a8b9c0d1:96-117`: función `conversations_touch_updated_at()` y
trigger `conversations_set_updated_at BEFORE UPDATE ... FOR EACH ROW WHEN (pg_trigger_depth() = 0)`.
Su razón, textual del precedente: una columna que cada escritor debe recordar tocar va a estar mal
en silencio. **Gotcha que el precedente no cubre**: un INSERT en `conversation_messages` **no**
dispara el `BEFORE UPDATE` de `conversations`, así que ordenar la lista por actividad exige que el
adaptador emita, en la misma transacción, un `UPDATE conversations SET updated_at = now() WHERE
id = :id`. El trigger recalcula el mismo valor y `pg_trigger_depth() = 0` lo mantiene idempotente.

### D10 — Dos tablas; `sources` y `usage` en `jsonb`; se persisten **los dos** campos de confianza.

Opción **A** de exploración §5.3: `chunks` respecto de `sources` es exactamente este patrón, ya
probado con RLS. Un `turns jsonb` reescribiría el array completo en cada turno y no permitiría
índice ni paginación. `sources` y `usage` van a `jsonb` como `sources.config`.
**`confidence` no se puede quitar**: `api/schemas/query.py:84-103` documenta la cadena de fallo
exacta y `retrieval_agreement` (`:130`) es su reemplazo bien nombrado. El turno persistido MUST
seguir emitiendo **los dos**.

## Data model

### `conversations`

| Columna | Tipo | Nota |
|---|---|---|
| `id` | `uuid PRIMARY KEY` | Sin DEFAULT: el id lo genera `ConversationId.generate()`, igual que `sources`. El adaptador devuelve `RETURNING id::text` (corrección RISK-001) |
| `org_id` | `uuid NOT NULL REFERENCES orgs(id)` | Invariante del repo. Siempre de claims, nunca del body |
| `project_id` | `uuid NOT NULL` | Cerrado por FK compuesta, no por REFERENCES simple |
| `owner_sub` | `text NOT NULL` | D1. Sin FK, con `CHECK (owner_sub <> '')` |
| `title` | `text NOT NULL` | D8 |
| `created_at` | `timestamptz NOT NULL DEFAULT now()` | En la entidad, no se persiste desde el caller |
| `updated_at` | `timestamptz NOT NULL DEFAULT now()` | D9. Clave de orden de la lista |

Constraints: `UNIQUE (id, org_id, owner_sub)` — la tupla exacta que la hija referencia;
`FOREIGN KEY (project_id, org_id) REFERENCES projects(id, org_id)`.
Índice: `(org_id, owner_sub, project_id, updated_at DESC)` para la consulta de listado.

### `conversation_messages`

| Columna | Tipo | Nota |
|---|---|---|
| `id` | `uuid PRIMARY KEY` | Ídem |
| `org_id` | `uuid NOT NULL REFERENCES orgs(id)` | Desnormalizado, como `chunks` |
| `owner_sub` | `text NOT NULL` | Desnormalizado: sin él, la política de la hija sólo comprobaría `org_id` y un miembro de la misma organización podría leer los turnos ajenos adivinando el id |
| `conversation_id` | `uuid NOT NULL` | |
| `turn_index` | `integer NOT NULL` | Orden del turno. `UNIQUE (conversation_id, turn_index)` |
| `question` | `text NOT NULL` | |
| `answer` | `text` | Nullable: una respuesta puede no haberse producido |
| `confidence` | `double precision` | D10 |
| `retrieval_agreement` | `double precision` | D10 |
| `sources` | `jsonb NOT NULL DEFAULT '[]'::jsonb` | |
| `usage` | `jsonb NOT NULL DEFAULT '{}'::jsonb` | |
| `created_at` | `timestamptz NOT NULL DEFAULT now()` | |

Constraint que cierra la fuga: `FOREIGN KEY (conversation_id, org_id, owner_sub) REFERENCES
conversations(id, org_id, owner_sub)`. **Una sola constraint cierra los dos ejes**, y la validación
de FK **no** está sujeta a RLS — es exactamente el mecanismo que cierra R3/R7 en
`20260605_0001:19-20,76-80`. Índice: `(conversation_id, turn_index)`.

### RLS — receta de §3 de la exploración, en este orden

`GRANT SELECT, INSERT, UPDATE, DELETE ON <tabla> TO mobeats_app`; `ENABLE` **y**
`FORCE ROW LEVEL SECURITY` en las dos tablas; y una política por tabla, con `USING` **y**
`WITH CHECK` idénticos:

```sql
CREATE POLICY tenant_owner_isolation_conversations ON conversations FOR ALL
    USING      (org_id = NULLIF(current_setting('app.current_org_id',  true), '')::uuid
            AND owner_sub = NULLIF(current_setting('app.current_user_sub', true), ''))
    WITH CHECK (org_id = NULLIF(current_setting('app.current_org_id',  true), '')::uuid
            AND owner_sub = NULLIF(current_setting('app.current_user_sub', true), ''))
```

`WITH CHECK` es lo que impide insertar una conversación con dueño ajeno. `downgrade()` en orden
inverso: políticas → trigger y función → índices → tablas en orden de FK (`conversation_messages`
antes de `conversations`).

## HTTP contract

| Método y ruta | Auth | Entrada | Salida |
|---|---|---|---|
| `POST /query` (**modificado**) | `Action.READ` (D3) | `+ conversation_id?: uuid` | `+ conversation_id`, `+ message_id`; `confidence` y `retrieval_agreement` intactos |
| `GET /projects/{project_id}/conversations` | `Action.READ` | `limit` (default y máximo duro, precedente `top_k` `gt=0, le=100`) | Proyección angosta: `id`, `title`, `updated_at`, `message_count` |
| `GET /projects/{project_id}/conversations/{conversation_id}` | `Action.READ` | `limit`, `before` | Conversación + turnos por `turn_index ASC` |
| `PATCH /projects/{project_id}/conversations/{conversation_id}` | `Action.READ` (D5, a confirmar) | `{ title }` | Conversación actualizada |

Una conversación de otro dueño es invisible por RLS ⇒ la respuesta correcta es **404, no 403**: un
403 confirmaría la existencia de la fila. `sdd-spec` lo fija por escenario.

## Approach

Se sigue el precedente del agregado `Source`, leído completo, sin inventar forma nueva:

- **Entidad**: `@dataclass(frozen=True)`, sólo stdlib, ids como VO tipados, campos con default al
  final y con su razón en el docstring.
- **Puerto**: `abc.ABC`, métodos async, import de la entidad **sólo** bajo `TYPE_CHECKING`. Las
  lecturas NO devuelven la entidad sino dataclasses frozen angostas de proyección — la angostura por
  seguridad es precedente vivo (`ActiveSourceRef` omite `config` a propósito porque puede llevar un
  `api_key`). Contrato repetido en **cada** método: corre dentro de una transacción ya abierta con
  el GUC ya seteado; el caller es dueño del ciclo de vida.
- **Adaptador**: constantes `sa.text(...)` a nivel de módulo. **No hay modelos declarativos de
  SQLAlchemy en ningún lugar del repo** (`env.py:46`, `target_metadata = None`) y este cambio no
  introduce el primero. Nunca commit, nunca rollback, nunca setea el GUC.
- **Migración**: `f7a8b9c0d1e2`, `down_revision = "e6f7a8b9c0d1"` (head verificado: es el archivo
  `20260816_0001_e6f7a8b9c0d1`). Nombre `20260820_0001_f7a8b9c0d1e2_create_conversations.py`. Sin
  autogenerate: todo `op.execute("""…""")`.
- **Import-linter, 3 contratos** (`apps/backend/pyproject.toml:227-313`): capas
  `api→application→rag→ports→domain`; pureza de `domain/application/ports/rag`; sólo los adaptadores
  tocan `mobeats_kb.infrastructure` (`api/` es composition root y sí puede). **Tipar el puerto con
  `AsyncConnection` fuera de `TYPE_CHECKING` rompe el build.**

## Work Breakdown

Unidades para `sdd-spec`, `sdd-design` y `sdd-tasks`. El troceado en PRs se decide por **intención
revisable**, no por tamaño.

| U | Intención | Depende de |
|---|---|---|
| U0 | **Fase 0**: test de head único de Alembic | — |
| U1 | Dominio: `ConversationId`, entidades, puerto + dataclasses de proyección (unitarios) | — |
| U2 | Migración `f7a8b9c0d1e2`: tablas, FK compuesta, RLS de dos ejes, trigger, grants | U0 |
| U3 | GUC `app.current_user_sub` en `set_tenant_guc` + guarda de `sub` vacío en el borde (D6) | U2 |
| U4 | Adaptador Postgres + integración de RLS (aislamiento por organización **y** por dueño) | U1, U2, U3 |
| U5 | Endpoints de listado / detalle / renombrado + esquemas + `include_router` | U4 |
| U6 | `POST /query`: `conversation_id` opcional, persistencia en la misma transacción, salida ampliada | U4 |
| U7 | Reversibilidad: `alembic downgrade e6f7a8b9c0d1` y vuelta a head | U2 |

## Affected Areas

| Área | Impacto | Detalle |
|---|---|---|
| `domain/value_objects/ids.py` | Modified | `ConversationId` (mismo molde que los otros cinco) |
| `domain/entities/conversation.py` | New | Entidad + `ConversationMessage` |
| `ports/conversation_repository_port.py` | New | Puerto + dataclasses de proyección + errores de dominio del puerto |
| `infrastructure/persistence/postgres/conversation_repository.py` | New | Adaptador |
| `infrastructure/persistence/postgres/tenant_guc.py` | Modified | Tercer GUC `app.current_user_sub` (D6, D7) |
| `infrastructure/persistence/postgres/versions/20260820_0001_f7a8b9c0d1e2_*.py` | New | Migración |
| `api/schemas/conversations.py`, `api/routers/conversations.py` | New | Contrato HTTP |
| `api/schemas/query.py`, `api/routers/query.py` | Modified | `conversation_id` de entrada y salida; persistencia en la txn |
| `api/main.py` | Modified | `include_router` |
| `application/use_cases/query_knowledge.py` | Modified | Devuelve el identificador del turno junto a los 4 campos actuales |
| `tests/unit/**`, `tests/integration/**` | New/Modified | Ver §Test strategy |
| `apps/frontend/**` | **Sin cambios** | Explícitamente fuera de alcance |

## Test strategy (Strict TDD: ON)

Test primero en cada unidad, con precedentes reales, no inventados:

| Qué se prueba | Precedente a copiar |
|---|---|
| Head único de Alembic (Fase 0) | Ninguno — es la deuda. `grep` de `alembic heads` da cero |
| Aislamiento cross-tenant de las dos tablas | `tests/integration/test_chunks_persistence_rls.py` |
| Listado bajo RLS con proyección angosta | `tests/integration/test_list_sources_rls.py` |
| Reversibilidad de la migración (`downgrade` a revisión EXPLÍCITA y vuelta a head) | `tests/integration/test_vector_persistence.py:348` (`test_migration_downgrade_removes_column_and_index`, baja en `:385`, vuelve en `:435`) |
| Política nueva que discrimina por identidad, no sólo por tenant | `tests/integration/test_reconciler_role_policy.py` |
| GUC que no se filtra entre conexiones de pool | `test_guc_does_not_leak_across_pooled_connections` (citado en `tenant_guc.py:16-17`) |

Negativos obligatorios: dueño A no ve la conversación de dueño B **dentro de la misma
organización**; INSERT con `owner_sub` ajeno rechazado por `WITH CHECK`; GUC de usuario ausente ⇒
**0 filas y ningún 500**; `viewer` puede consultar y por lo tanto crear su conversación (D3).

Gates, todos desde `apps/backend`: `uv run ruff check .` · `uv run ruff format --check .` ·
`uv run mypy src` (strict) · `uv run lint-imports` · `uv run pytest -v`.

## Fase 0 — deuda que este cambio sí paga

**No existe ningún test de head único de Alembic** (`grep` de `alembic heads`: cero resultados).
Este cambio agrega la primera migración en meses, sobre una rama que va a convivir con `dev` — que
es exactamente el momento en que aparece un segundo head en silencio y el `alembic upgrade head` de
un entorno falla sin explicación. El guard va **antes** de escribir la migración, no después.

La deuda de frontend (`FIXVAL-001/002`, la contradicción del MUST de `chat-query`, VER-005/007/009/
010) **no** se absorbe: vive en archivos que este cambio no toca. Es Fase 0 de #2b-2.

## Acceptance Criteria

- [ ] Test de head único de Alembic en verde, escrito **antes** de la migración
- [ ] `alembic upgrade head` y `alembic downgrade e6f7a8b9c0d1` reversibles, con test
- [ ] Las dos tablas con `ENABLE` **y** `FORCE ROW LEVEL SECURITY` y la FK compuesta de 3 columnas
- [ ] Dueño A no lee ni escribe la conversación de dueño B en la misma organización (test negativo)
- [ ] GUC de usuario ausente o vacío ⇒ 0 filas, **nunca** un 500 (test explícito)
- [ ] `POST /query` con `conversation_id` persiste el turno en la MISMA transacción; si el turno no
      se puede persistir, la respuesta no se emite como si se hubiera guardado
- [ ] `POST /query` sigue emitiendo `confidence` **y** `retrieval_agreement`
- [ ] `viewer` conserva la capacidad de consultar (escenario vigente de `query-answering:255-260`)
- [ ] `uv run lint-imports` en verde: ningún `AsyncConnection` fuera de `TYPE_CHECKING` en el puerto
- [ ] Cero modelos declarativos de SQLAlchemy agregados; `target_metadata` sigue en `None`
- [ ] Cero archivos de `apps/frontend` modificados
- [ ] Los desvíos declarados (D1, D3, D5) documentados en el cambio, no silenciosos

## Risks

| Riesgo | Prob. | Mitigación |
|---|---|---|
| **La transacción larga de `/query` pasa de lectura larga a ESCRITURA larga** y compite por locks de otra manera | Media | Los escritos van al **final** de la transacción, después del retrieval y la generación; se toca una sola fila padre por turno; `sdd-design` fija el orden de statements y evalúa si el *touch* de `updated_at` debe ser el último statement |
| Un segundo head de Alembic aparece en silencio en la rama que convive con `dev` | **Alta** | U0, Fase 0, antes de escribir la migración |
| `app.current_user_sub` queda decorativo como `app.current_project_ids` | Media | D7: política en la misma migración que la columna, más test negativo que falla si la política se cae |
| El caso de GUC vacío levanta un 500 en vez de filtrar | Media | D6: `NULLIF` en los dos términos + guarda de `sub` vacío en el borde + test explícito |
| `Action.READ` que escribe (D3, y D5 si se confirma) se lee como agujero de RBAC | **Alta** | Declarado como decisión con razón y costo, marcado para la lente de review. La frontera real la impone RLS, no el código |
| `owner_sub` opaco: la lista no puede mostrar un nombre y un futuro provisioning exige backfill | Media | D1 lo registra como costo aceptado, no como omisión |
| El delta de `query-answering` es más grande de lo que parece: `:213-233` fija **7 pasos exactos** del handler | Media | Se declara como `MODIFIED` desde la propuesta; un delta parcial deja el corpus contradictorio con la firma de haberlo arreglado |
| Desnormalizar `owner_sub` en la tabla hija abre inconsistencia padre/hija | Baja | La FK compuesta de 3 columnas la hace imposible, y la validación de FK no está sujeta a RLS |
| Contaminación de alcance: la tentación de "ya que estamos" persistir feedback o resolver el borrado | Media | Los dos están en Out of Scope con su razón; sin diseño de Figma no hay decisión que tomar |

## Rollback Plan

Hay cambio de base de datos, así que el rollback tiene dos mitades y un orden:

1. `alembic downgrade e6f7a8b9c0d1` — baja a la revisión **explícita** anterior (no `-1`), en el
   orden inverso de la migración: políticas → trigger y función → índices →
   `conversation_messages` → `conversations`. Cubierto por el test de reversibilidad de U7.
2. `git revert` del rango de commits del cambio. `POST /query` vuelve a su contrato de 4 campos y
   `set_tenant_guc` vuelve a setear dos GUCs.
3. **El orden importa**: revertir el código antes de bajar la migración deja dos tablas huérfanas
   con RLS activo; bajar la migración antes de revertir el código deja a `/query` insertando en una
   tabla inexistente. Primero (1), después (2), y sólo con el servicio desplegado en la versión
   anterior si el revert es en caliente.
4. Pérdida de datos declarada: bajar la migración **borra las conversaciones persistidas**. No hay
   dato previo que preservar (la capacidad es nueva), pero si el rollback ocurre después de uso
   real, el dato se pierde. `sdd-design` decide si el `downgrade` debe volcar a un CSV antes de
   `DROP` o si la pérdida se acepta explícitamente.
5. Correr los cinco gates de §Test strategy; deben volver exactamente al estado previo.

## Dependencies

- **Ninguna dependencia externa nueva**: sin paquetes, sin infraestructura, sin Terraform.
- Ya presentes, sin trabajo nuevo: `set_tenant_guc`, `require(Action)`, `_resolve_project_id`,
  `sm()`, la función y el patrón de trigger de `20260816_0001`, la receta de RLS de
  `20260605_0001`.
- **Bloqueante antes de `sdd-tasks`**: la confirmación de la pregunta 1 del question round (acción
  RBAC del renombrado).
- **Consumidor aguas abajo**: #2b-2 (`figma-conversation-domain-ui`) depende de este contrato HTTP
  cerrado. No arranca antes.

## Contract for #2b-2

Lo que este cambio fija y la mitad de UI hereda sin volver a decidir:

1. **Una conversación es de una persona**, identificada por `owner_sub`, y la base lo impone con
   RLS. La UI no filtra por dueño: no puede ver lo ajeno.
2. **La conversación nace con la primera pregunta.** `+ Nueva consulta` no llama a ningún endpoint;
   limpia el composer y el `conversation_id` llega en la respuesta del primer `POST /query`.
3. **Todas las rutas de conversación están anidadas bajo `/projects/{project_id}`**, por la razón
   mecánica de D4. La UI necesita el `project_id` activo para listar.
4. **El id del turno viene del servidor**, es un UUID (`string`), y llega en la respuesta de
   `/query`. `ChatMessage.id: number` con `Date.now()` deja de ser válido.
5. **La lista se ordena por `updated_at DESC`** y ese campo lo mantiene la base, no el cliente.
6. **El título se deriva de la primera pregunta, truncado**, y el renombrado es un `PATCH`. No hay
   titulado por LLM, ni en este lote ni como deuda implícita.
7. **No hay borrado de conversaciones ni persistencia de feedback.** Si la UI necesita alguno,
   necesita un change de backend propio.
8. **`confidence` y `retrieval_agreement` siguen viniendo los dos** en cada turno, persistido o no.

## Proposal question round

Estas preguntas mejoran la propuesta y no son mecánica de harness. No hay canal directo al usuario
desde esta fase; MUST revisarse antes de `sdd-tasks`. Entre paréntesis, el supuesto con el que se
escribió el documento.

1. **Acción RBAC del renombrado (D5).** ¿El `PATCH` de título autoriza con `Action.READ` —porque el
   título de la conversación propia no es conocimiento compartido del proyecto y la frontera real la
   pone `owner_sub` por RLS— o con `Action.WRITE`, aceptando que un `viewer` tenga conversaciones
   que no puede titular? *(Supuesto: `Action.READ`, con el desvío declarado para el review.)*
2. **Alcance real del aislamiento.** ¿"Tus consultas" significa **por persona dentro del proyecto**
   (dos proyectos ⇒ dos listas para la misma persona) o **por persona dentro de la organización**
   (una sola lista, con el proyecto como metadato)? Cambia el índice y el contrato de listado.
   *(Supuesto: por persona **y** por proyecto — la ruta anidada de D4 lo implica.)*
3. **Pérdida de datos en el rollback (§Rollback 4).** ¿Se acepta que `alembic downgrade` borre las
   conversaciones persistidas, o el `downgrade` debe volcarlas antes del `DROP`?
   *(Supuesto: se acepta y se declara; la capacidad es nueva y no hay dato previo.)*
4. **Turnos sin respuesta.** Si el RAG falla a mitad de camino, ¿se persiste la pregunta con
   `answer` nulo —dejando en la lista un turno visiblemente fallido que el usuario puede reintentar—
   o no se persiste nada y el turno se pierde como hoy? *(Supuesto: se persiste con `answer` nulo;
   por eso la columna es nullable.)*
5. **Techo de turnos por conversación.** ¿Hay un máximo de turnos, o una conversación puede crecer
   sin límite hasta que el listado de detalle se vuelva caro? *(Supuesto: sin techo en este lote; el
   detalle se acota con `limit` y un máximo duro, y la paginación por cursor queda diferida.)*
