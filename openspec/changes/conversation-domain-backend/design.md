# Design: conversation-domain-backend (lote #2b-1)

> Mitad **backend** del lote #2b. **Cero UI** — ningún archivo de `apps/frontend` se toca.
> Espejo openspec del topic de Engram `sdd/conversation-domain-backend/design`.
> Insumos leídos completos: `openspec/changes/conversation-domain-backend/proposal.md` (D1..D10 y su
> ronda de preguntas, ya respondida) y `openspec/changes/figma-conversation-domain/exploration.md`
> (§2 precedente `Source`, §3 Alembic, §4 cómo llegan `org_id` y el usuario).
> Código leído antes de diseñar: `api/routers/query.py`, `api/routers/sources.py`,
> `api/dependencies/rbac.py`, `infrastructure/persistence/postgres/tenant_guc.py`,
> `.../source_repository.py`, `ports/source_repository_port.py`, `domain/entities/source.py`,
> `domain/value_objects/ids.py`, `application/use_cases/query_knowledge.py`, `api/schemas/query.py`,
> `api/main.py`, `infrastructure/workers/ingest.py`, las migraciones `20260605_0001_b3c4d5e6f7a8` y
> `20260816_0001_e6f7a8b9c0d1`, y el requirement vigente
> `router-composition-root-set-tenant-guc-antes-de-retrieval` (`openspec/specs/query-answering/spec.md:213-233`).
> Árbol: `dev` @ `a19a9e8`, limpio. Strict TDD: **ON**.
>
> Las decisiones de producto están cerradas en la propuesta. Este documento decide **cómo**, y en
> particular las tres cosas que la propuesta delegó explícitamente: el orden exacto de statements
> dentro de la transacción de `/query`, la forma del puerto y del adaptador, y la estructura de la
> migración.

## Enfoque técnico

Tres frases:

1. **El turno se escribe al final de la transacción que ya existe**, no en una transacción nueva y
   no antes de la generación. La transacción de `/query` sigue abierta el mismo tiempo que hoy, pero
   sólo se convierte en *escritora* en los últimos milisegundos, justo antes del `COMMIT`.
2. **La identidad de la persona viaja por el mismo canal que la organización**: un tercer GUC dentro
   de la MISMA llamada a `set_tenant_guc`, consumido por una política que viaja en la MISMA
   migración que la columna. Nada nuevo que un endpoint futuro pueda olvidar.
3. **La forma del agregado es la de `Source`, copiada, no reinventada**: entidad frozen de stdlib,
   puerto `abc.ABC` que devuelve proyecciones angostas, adaptador con constantes `sa.text(...)` a
   nivel de módulo, migración escrita a mano con la receta de RLS de §3.

## Desvíos declarados respecto de la propuesta

Se registran arriba, no al pie, porque cambian el inventario de archivos y por lo tanto el ledger de
`sdd-tasks`.

| # | La propuesta dice | Este diseño decide | Por qué |
|---|---|---|---|
| A | `application/use_cases/query_knowledge.py` **Modified** — "devuelve el identificador del turno junto a los 4 campos actuales" | **Sin cambios.** La persistencia vive en el router | Decisión 4. La secuencia que exige el turno fallido (capturar la excepción, escribir, **salir limpio** del bloque de transacción, re-lanzar después del `COMMIT`) es imposible desde el use case sin que el use case sea dueño de la transacción, lo que rompe el contrato hexagonal del repo |
| B | "Índice: `(conversation_id, turn_index)`" en `conversation_messages` | **No se crea un índice adicional**: `UNIQUE (conversation_id, turn_index)` ya materializa ese índice | Un segundo índice sobre las mismas columnas es peso muerto en cada INSERT. Decisión 10 |
| C | `GRANT SELECT, INSERT, UPDATE, DELETE ... TO mobeats_app` (receta de §3) | `GRANT SELECT, INSERT, UPDATE` — **sin DELETE** | El borrado está fuera de alcance con una decisión de producto abierta (soft vs. hard). Que Postgres rechace el statement es más fuerte que una convención, y hay precedente exacto de test: `tests/integration/test_reconciler_role_policy.py:293-300` (`test_cannot_delete_or_insert`). Decisión 10 |
| D | "`sdd-design` decide si el `downgrade` debe volcar a un CSV antes de `DROP`" | **No hay volcado.** Pérdida de datos aceptada y declarada | Decisión 10. Un `COPY ... TO` desde `downgrade()` escribe en el filesystem del **servidor** (requiere superusuario o `pg_write_server_files`) y `\copy` es una facilidad de `psql` que Alembic no tiene. El mecanismo honesto es un `pg_dump -t` operativo previo al rollback, documentado en el plan, no código en la migración |

Ninguno de estos desvíos contradice un `MUST` vigente del corpus. El desvío A sí contradice la
tabla *Affected Areas* de la propuesta: `sdd-spec` y `sdd-tasks` deben tomar **este** inventario.

## Decisiones de arquitectura

### Decisión 1 — El orden exacto de statements de `/query`: las escrituras van al final, y la resolución de la conversación es una LECTURA temprana

**Elección**. El requirement vigente fija siete pasos con un `MUST` cada uno
(`query-answering/spec.md:213-233`). Los siete se conservan en el mismo orden relativo; se agrega un
paso 0 antes de la transacción, un 4b de lectura, un 6b de escritura y un 7b posterior al `COMMIT`:

| # | Statement / acción | Escribe | Nota |
|---|---|---|---|
| 0 | `require(Action.READ)` → `claims`; **guarda de `sub` vacío ⇒ 403** | — | ANTES de abrir la transacción (Decisión 6) |
| 1 | `async with sm() as session: async with session.begin():` | — | Paso 1 vigente, intacto |
| 2 | `conn = await session.connection()` | — | Paso 2 vigente, intacto |
| 3 | `await set_tenant_guc(conn, claims)` | — | Paso 3 vigente, intacto. Ahora arma **tres** GUCs en una sola llamada (Decisión 5) |
| 4 | `PgVectorRetrievalAdapter(conn)`, `PostgresSourceFormatReader(conn)`, **`PostgresConversationRepository(conn)`** | — | Paso 4 vigente + un adaptador más, por-request, por la misma razón: lleva la conexión de la txn |
| 4b | **Resolución de la conversación, SÓLO LECTURA**: si vino `conversation_id`, `repo.find_own(...)` (`SELECT`, **sin `FOR UPDATE`**) ⇒ `None` es 404. Si no vino, `ConversationId.generate()` y título derivado, en memoria | — | Falla barato antes de gastar el LLM. Cero escrituras: la transacción sigue siendo **virtual** |
| 5 | `QueryKnowledgeUseCase(...)` | — | Paso 5 vigente, intacto |
| 6 | `result = await uc.execute(...)` dentro de `try/except` | — | Paso 6 vigente. El `except` **no re-lanza acá** (Decisión 2) |
| 6b.i | `INSERT INTO conversations ... RETURNING id::text` — sólo si la conversación es nueva | ✔ | **Acá se asigna el XID real**, milisegundos antes del `COMMIT` |
| 6b.ii | `INSERT INTO conversation_messages ... RETURNING id::text, turn_index` | ✔ | Padre antes que hija: la FK compuesta lo exige |
| 6b.iii | `UPDATE conversations SET updated_at = now() ...` — sólo si la conversación era preexistente | ✔ | Último statement (Decisión 3) |
| 7 | Salida del `async with session.begin()` ⇒ `COMMIT` | — | Paso 7 vigente se parte en 7 y 8 |
| 7b | Si hubo `failure`, re-lanzar ⇒ Problem Detail | — | DESPUÉS del `COMMIT`, o el turno fallido se perdería |
| 8 | `return QueryResponse(..., conversation_id=..., message_id=...)` | — | Es el "7. Retornar `QueryResponse(...)`" vigente, con dos campos más |

**Ningún paso se mueve antes de `set_tenant_guc`.** El único agregado que lo precede es la guarda
del paso 0, que no toca la base. Y el 4b **MUST** quedar después del 3: una lectura de
`conversations` con los GUCs sin armar es una lectura sin RLS.

**Alternativas rechazadas.**

| Alternativa | Por qué se rechaza |
|---|---|
| (a) `INSERT` del padre temprano, justo después del paso 3 | Es la que parece más segura y es la peor. No salva nada: si la generación explota, el `ROLLBACK` borra igual ese `INSERT`. A cambio, cada `/query` mantendría un XID real y un lock de fila abiertos durante toda la llamada al LLM. Todo el costo, cero durabilidad |
| (b) Dos transacciones: una corta de lectura para el retrieval y otra corta de escritura | Es exploración §5.1-B con otro nombre: si la segunda falla, el turno se pierde en silencio. Además exige un segundo `set_tenant_guc` y otro checkout de conexión. Contradice el criterio de aceptación de "la MISMA transacción" |
| (c) `SAVEPOINT` (`session.begin_nested()`) alrededor del paso 6 | Permitiría recuperar incluso de un error de base y escribir el turno fallido. Se rechaza por dos razones: (i) `ROLLBACK TO SAVEPOINT` revierte los `SET LOCAL` hechos **después** del savepoint, así que el patrón invita a que un reordenamiento futuro mueva `set_tenant_guc` adentro y convierta el `INSERT` de recuperación en un no-op filtrado por RLS — una trampa silenciosa para un camino raro; (ii) si lo que falló es la base, una fila de turno no es el artefacto útil |
| (d) `SELECT ... FOR UPDATE` en el paso 4b | Tomaría un lock de fila sobre el padre y lo sostendría durante toda la generación. No compra nada: no hay lectura-modificación-escritura que proteger; el `turn_index` se calcula en SQL (Decisión 3) y la unicidad la impone una constraint |

**Consecuencia de duración de lock, en términos llanos.** La transacción está abierta los mismos
5-30 segundos que hoy, pero con las escrituras al final es una transacción **virtual** durante la
generación: no tiene XID real asignado, no sostiene ningún lock de fila, no bloquea a ningún otro
escritor y no aparece como escritora de larga duración. El XID se asigna en 6b.i y vive hasta el
`COMMIT`, del orden de milisegundos. Con el orden (a), en cambio, cada consulta habría dejado una
transacción **escritora** abierta durante toda la llamada al LLM: `pg_stat_activity` mostraría
escritores de decenas de segundos, `VACUUM` no podría reclamar tuplas muertas más nuevas que el XID
más viejo de esa población mientras durase, y un `PATCH` de título de la misma conversación desde
otra pestaña se habría quedado esperando el lock hasta que terminara de generarse la respuesta. Eso
es la regresión que el orden evita, y es exactamente la clase de cosa que una suite verde no ve.

### Decisión 2 — El turno fallido: `answer NULL` en la misma transacción; el `except` NO re-lanza dentro del bloque; los errores de base quedan afuera

**Elección**. Dos clases de falla, tratadas distinto y a propósito:

- **Falla blanda** — el grafo resuelve con `answer = None` (el camino de rechazo del
  aggregate-guard y el de "no se produjo respuesta" ya existen y ya devuelven 200 con
  `answer: null`; `QueryResponse.answer` es `str | None` desde F6). No hay nada especial: el paso
  6b.ii escribe la fila con `answer = NULL`. Esto es lo que vuelve *load-bearing* la columna
  nullable en lugar de defensiva.
- **Falla dura** — el adaptador de LLM, de embedding o de search levanta una excepción. Se captura
  en el paso 6, se guarda en una variable local, el paso 6b corre igual con `answer = NULL`, la
  transacción **commitea**, y la excepción se re-lanza en 7b, ya fuera del `async with`.

**La mecánica crítica**: re-lanzar *dentro* del bloque haría que `session.begin()` haga `ROLLBACK`,
es decir que la persistencia del turno fallido se deshaga en silencio. Todo el sentido de capturar
es dejar que el bloque salga limpio.

**Excluido del `except`, explícitamente**: `sqlalchemy.exc.DBAPIError` y subclases. Tras un statement
fallido asyncpg deja la transacción abortada y cualquier `INSERT` posterior levanta
`InFailedSQLTransaction` (25P02). No es una hipótesis: el repo ya documenta esta mecánica exacta en
`api/routers/sources.py` (comentario de `_failure_code`, "after a failed INSERT asyncpg leaves the
transaction aborted so an inner `update_source_status` would raise `InFailedSQLTransaction`"). Ante
un error de base, la transacción entera se cae y **el turno se pierde**: declarado, no escondido.

**Alternativas rechazadas**: (a) no persistir nada cuando hay falla dura — deja al usuario sin
rastro de una consulta que sí ocurrió y contradice la pregunta 4 ya respondida; (b) persistir el
turno fallido en una transacción aparte tras el `ROLLBACK` — es la opción (b) de la Decisión 1 con
otra excusa, y además necesitaría una conexión limpia; (c) capturar `Exception` a secas incluyendo
los errores de base — convierte un 25P02 garantizado en un 500 con traza confusa y da la impresión
de cubrir un caso que no cubre.

**Y la respuesta nunca se emite como si se hubiera guardado**: el `QueryResponse` se construye
*después* del bloque, así que una falla de escritura (`WITH CHECK` de RLS, violación de unicidad de
`turn_index`, violación de FK) se propaga como error y no hay 200. El criterio de aceptación se
cumple literalmente, no por convención.

### Decisión 3 — El bloque de escritura: `turn_index` se calcula en SQL, y el *touch* del padre es el último statement y condicional

**Elección**. Tres statements, en ese orden, y ninguno más.

`turn_index` se calcula **dentro del propio `INSERT`**, con un agregado:

```sql
INSERT INTO conversation_messages
    (id, org_id, owner_sub, conversation_id, turn_index, question, answer,
     confidence, retrieval_agreement, sources, usage)
SELECT :id, :org_id, :owner_sub, :conversation_id,
       COALESCE(MAX(m.turn_index) + 1, 0),
       :question, :answer, :confidence, :retrieval_agreement,
       CAST(:sources AS jsonb), CAST(:usage AS jsonb)
FROM conversation_messages m
WHERE m.conversation_id = :conversation_id
RETURNING id::text, turn_index
```

**La trampa que hay que nombrar**: el agregado es lo que hace que este `SELECT` devuelva
**exactamente una fila** incluso cuando el `WHERE` no matchea nada (conversación nueva ⇒
`MAX(...)` es `NULL` ⇒ `COALESCE` ⇒ `0`). Sin agregado, un `SELECT` sin filas convertiría el
`INSERT` en un no-op **silencioso**: 200, `message_id` vacío y ningún turno guardado. El subselect
está sujeto a RLS, que es justo lo que se quiere (cuenta sólo turnos propios).

El *touch* (`UPDATE conversations SET updated_at = now() WHERE id = :id`) va **último** y **sólo si
la conversación era preexistente**. Último, porque el `UPDATE` es el único statement que toma un lock
de fila sobre una fila que otros pueden ver, y así ese lock vive hasta el `COMMIT` inmediato.
Condicional, porque en una conversación nueva el `INSERT` ya dejó `updated_at = now()` por `DEFAULT`
y `now()` es el timestamp de la transacción: el `UPDATE` escribiría el mismo valor y sólo produciría
una tupla muerta. Su necesidad es la gotcha de D9: un `INSERT` en la hija **no** dispara el
`BEFORE UPDATE` del padre, así que sin este statement no hay evento de trigger y la lista no se
ordena por actividad. El trigger recalcula el mismo valor y `pg_trigger_depth() = 0` lo mantiene
idempotente.

**Alternativas rechazadas**: (a) `SELECT max(turn_index)` en Python y después `INSERT` — un round
trip más y una ventana de carrera más ancha, sin ganar nada; (b) `turn_index` desde una `SEQUENCE`
por conversación — un objeto de base por conversación es absurdo; (c) `ON CONFLICT DO NOTHING` sobre
`UNIQUE (conversation_id, turn_index)` — se tragaría un doble-submit real y devolvería el `id` del
turno anterior como si fuera el nuevo; (d) *touch* incondicional — una tupla muerta por cada
conversación nueva, a cambio de una línea menos.

**Consecuencia declarada del trigger**: el `PATCH` de título también dispara el trigger, así que
renombrar una conversación la sube al tope de la lista ordenada por `updated_at DESC`. Se acepta:
suprimirlo exigiría deshabilitar el trigger en ese statement, que es exactamente la clase de cosa
que cada escritor tendría que recordar — la razón textual por la que el precedente eligió un
trigger. `sdd-spec` debe fijarlo por escenario para que #2b-2 no lo lea como bug.

### Decisión 4 — La persistencia vive en el router; `QueryKnowledgeUseCase` no se toca

**Elección**. El router `api/routers/query.py` llama al puerto directamente. `QueryKnowledgeUseCase`
conserva su firma y su retorno de 4 claves. Desvío A de la tabla de arriba.

**Alternativas rechazadas**: (a) inyectar `ConversationRepositoryPort` en el use case y que él
persista — la secuencia de la Decisión 2 (capturar, escribir, salir limpio, re-lanzar después del
`COMMIT`) sólo la puede ejecutar quien es dueño de la transacción, y el contrato de todos los
puertos del repo dice lo contrario ("el caller es dueño del ciclo de vida"); para lograrlo el use
case tendría que dejar de re-lanzar y devolver la falla como dato, es decir tragarse un `TypeError`
del grafo y convertirlo en `answer: null` en lugar de un 500 con traza; (b) un
`PersistConversationTurnUseCase` nuevo entre el router y el puerto — una capa de indirección que no
decide nada, sobre un puerto que ya expresa la operación.

**Razonamiento adicional**: `POST /sources` ya llama a `SourceRepositoryPort` desde el router; es el
precedente de este repo, no una excusa. Y el contrato de 4 claves de `execute` está fijado por los
escenarios vigentes de `query-answering/spec.md:196-209` y por
`tests/unit/use_cases/test_query_knowledge_use_case.py`: ensancharlo obliga a tocar todos esos
para cero ganancia de comportamiento. La testeabilidad del orden se conserva con un spy, que es la
forma que la suite ya usa (`test_set_tenant_guc_called_before_semantic_search`).

### Decisión 5 — El tercer GUC va DENTRO de `set_tenant_guc`; la firma no cambia

**Elección**. Una constante más y una ejecución más en el mismo helper:

```python
_SET_USER_SUB = text("SELECT set_config('app.current_user_sub', :sub, true)")
```

La firma queda `set_tenant_guc(connection: AsyncConnection, claims: Claims) -> None`, **idéntica**:
`Claims.sub` ya existe (`ports/auth_port.py:18`) y ya llega a todos los callers. Cero cambios en
`api/routers/{query,sources,generate,validate,projects}.py` y cero en
`infrastructure/workers/ingest.py`.

**Alternativas rechazadas**: (a) un `set_user_guc(conn, claims)` aparte que llamen `/query` y las
rutas de conversación — el próximo endpoint que toque `conversations` se olvida y obtiene 0 filas en
silencio; que una sola llamada arme todos los GUCs es la razón de existir del helper; (b) un
parámetro `include_user: bool = False` — un flag cuyo default es el valor inseguro; (c) leer el
`sub` del request en vez de los claims — rompe el invariante de que la identidad viene de claims
verificados.

**Consecuencia declarada**: las transacciones del worker ahora setean
`app.current_user_sub = 'worker'` (`infrastructure/workers/ingest.py:141-148,175-182` construye
`Claims(sub="worker", ...)`). Es inocuo — ninguna política de `sources`/`chunks` consume ese GUC y
el worker nunca toca las tablas de conversación — pero se declara para que nadie lo descubra como
sorpresa. Y es la razón por la que la guarda de `sub` vacío **no** puede vivir dentro de
`set_tenant_guc`: un `raise` ahí acoplaría el worker a una preocupación HTTP.

**Cómo se evita que el GUC quede decorativo** (D7, el precedente de `app.current_project_ids`, que
se setea en `tenant_guc.py:38,59-62` y ninguna política consume): la política que lo consume viaja
en la misma migración que la columna, y el negativo de RLS (dueño A no ve la conversación de dueño B
dentro de la misma organización) falla si la política se cae. Ese test es el que hace que el tercer
GUC no pueda correr la suerte del segundo.

### Decisión 6 — La guarda de `sub` vacío vive en `require(action)`

**Elección**. Dentro de `_dep`, antes de `rbac.authorize(...)`: si `not claims.sub`, `ForbiddenError`
⇒ 403. Es el mismo trato que `_resolve_project_id` le da a `project_id=""`
(`api/dependencies/rbac.py:69-83`, con su comentario de por qué un falsy no puede seguir hacia
adelante).

**Razonamiento**. Una sola guarda cubre `/query`, las tres rutas de conversación y todo endpoint
protegido futuro. D6 dice que RLS filtra y el borde falla ruidoso; sin esta guarda, un `sub` vacío
produce un `SELECT` de 0 filas (404 engañoso) o una violación de `WITH CHECK` (500). Verificado que
no rompe nada verde: los únicos literales `sub=` en `apps/backend/src` son
`infrastructure/workers/ingest.py:142,176`, ambos `"worker"`, y el worker no pasa por `require`.

**Alternativas rechazadas**: (a) una guarda por router — cuatro sitios hoy, N mañana, y el que se
olvide devuelve un error de RLS en lugar de un 403; (b) validar `sub` no vacío en la verificación
del token (`OidcAdapter`) — correcto en principio, pero mueve la frontera 401/403 para todo token
existente y todo fixture de test: radio de explosión mayor del que este cambio necesita. Se registra
como endurecimiento futuro; (c) no poner guarda y dejar que RLS filtre — es justo lo que D6 prohíbe.

### Decisión 7 — `owner_sub` es un `str` pelado; `UserId` sigue sin consumidores

**Elección**. `Conversation.owner_sub: str`. No se usa `UserId`
(`domain/value_objects/ids.py:88-104`) ni se crea un VO nuevo.

**Razonamiento**. `UserId` es el id de una fila de `users`: su `generate()` acuña un UUID v4.
`owner_sub` es un *subject* OIDC — una cadena opaca, con alcance de issuer, que nunca acuñamos
nosotros. Un `UserId.generate()` sobre eso sería semánticamente falso, y el único invariante que
`UserId` aporta (no vacío) ya lo dan el `CHECK (owner_sub <> '')` y la guarda de la Decisión 6.
Envolverlo en `UserId` produciría exactamente la confusión que D1 advierte: sugerir un mapeo
`sub ↔ users.id` que **no existe en ninguna parte**.

**Alternativas rechazadas**: (a) reusar `UserId` — confunde dos identificadores cuya futura migración
de backfill es el costo declarado de D1; (b) un VO nuevo `OwnerSub` — un wrapper sin invariante
propio, usado por exactamente un campo, con conversiones en cada frontera de SQL.

La asimetría con `Source` (que tipa `org_id`, `project_id` y `id`) es deliberada: `Conversation` tipa
`ConversationId`, `OrgId` y `ProjectId`, y deja `owner_sub` sin tipar porque es el único campo que
no es un id nuestro. Si algún día llega provisioning de `users`, ese cambio introduce `UserId` acá y
hace el backfill; el `str` pelado es lo que vuelve honesta esa migración en vez de una
reinterpretación silenciosa de tipos.

### Decisión 8 — El puerto: siete métodos, cinco proyecciones, y una lista explícita de lo que NUNCA se expone

**Elección**. `ports/conversation_repository_port.py`, `abc.ABC`, métodos async, import de las
entidades **sólo** bajo `TYPE_CHECKING`, contrato repetido en cada docstring (corre dentro de una
transacción ya abierta con los GUCs ya seteados; el caller es dueño del ciclo de vida; nunca
commitea, nunca hace rollback, nunca setea el GUC). Las lecturas **nunca** devuelven la entidad.

**Lo que una proyección de conversación MUST NOT exponer, y por qué** — la angustura por seguridad es
precedente vivo (`ActiveSourceRef` omite `config` porque puede llevar un `api_key`):

| Campo | Regla | Razón |
|---|---|---|
| `owner_sub` | **Nunca**, en ninguna proyección ni en ningún response model | Es el subject OIDC de una persona real: un identificador estable con alcance de issuer. Emitirlo convierte la lista de conversaciones en un directorio de identificadores internos, permite correlacionar a la misma persona entre sistemas, y le entrega a quien encuentre CUALQUIER camino de escritura la cadena literal exacta que necesita para pasar el `WITH CHECK`. Y la UI no lo necesita: la lista ya viene acotada al caller por RLS (contrato #1 para #2b-2) |
| `org_id` | **Nunca** | Misma razón por la que nunca se acepta del body: es un hecho de tenencia que el cliente no debe aprender ni repetir |
| La entidad completa | Nunca se devuelve desde una lectura | Lleva los dos campos de arriba; devolverla los deja a un acceso de atributo de distancia de un response model |
| `sources` / `usage` del turno | Se re-emiten **tal cual se persistieron**, nada más | Son una copia guardada de una respuesta que ese mismo dueño ya vio, así que re-emitirla no es exposición nueva. Invariante que queda fijado: `conversation_messages.sources` MUST contener sólo lo que `QueryResponse.sources` ya le emitió a ese dueño; si un `/query` futuro mete ahí ids internos o una URL firmada, hace falta una proyección que filtre |

Nada de esto llega tampoco a un span de OTel: un span sale del proceso, así que `owner_sub` está
prohibido ahí por la misma razón (ver Migración / rollout).

**Métodos y proyecciones**:

```python
@dataclass(frozen=True)
class ConversationRef:          # sonda de existencia/pertenencia del camino caliente
    id: str                     # id::text canónico, leído de la fila (RISK-001)

@dataclass(frozen=True)
class InsertedMessageRef:
    id: str
    turn_index: int             # lo calcula el servidor (Decisión 3); el caller no puede saberlo

@dataclass(frozen=True)
class ConversationSummary:
    id: str
    title: str
    updated_at: datetime
    message_count: int

@dataclass(frozen=True)
class ConversationTurn:
    id: str
    turn_index: int
    question: str
    answer: str | None
    confidence: float | None
    retrieval_agreement: float | None
    sources: list[dict[str, object]]
    usage: dict[str, object] | None
    created_at: datetime

@dataclass(frozen=True)
class ConversationDetail:
    id: str
    title: str
    updated_at: datetime
    turns: tuple[ConversationTurn, ...]   # SIEMPRE en orden turn_index ASC

class ConversationTurnConflictError(Exception):
    """SQLSTATE 23505 sobre UNIQUE (conversation_id, turn_index) — doble submit."""

class ConversationRepositoryPort(abc.ABC):
    async def find_own(self, conversation_id: str, project_id: str) -> ConversationRef | None: ...
    async def insert_conversation(self, conversation: Conversation) -> str: ...
    async def insert_message(self, message: ConversationMessage) -> InsertedMessageRef: ...
    async def touch(self, conversation_id: str, project_id: str) -> bool: ...
    async def list_own(self, project_id: str, limit: int) -> tuple[ConversationSummary, ...]: ...
    async def get_own_detail(self, conversation_id: str, project_id: str, limit: int,
                             before: int | None) -> ConversationDetail | None: ...
    async def rename(self, conversation_id: str, project_id: str,
                     title: str) -> ConversationSummary | None: ...
```

`ConversationRef` lleva **sólo** `id`: `/query` no necesita el título de una conversación
preexistente, y una proyección que no tiene un campo no lo puede filtrar mal.

`touch()` devolviendo `False` es inalcanzable por construcción (la FK compuesta de tres columnas
exige un padre con nuestra `(id, org_id, owner_sub)`, y esa tupla es visible bajo nuestra propia
política), así que el caller lo trata como aserción y no como rama de control: si alguna vez pasa,
es un invariante roto y debe fallar ruidoso, no degradar.

**Alternativas rechazadas**: (a) devolver la entidad desde las lecturas — rompe el precedente y
arrastra `owner_sub`/`org_id`; (b) un solo método `save(conversation, message)` que haga los tres
statements — esconde el orden que la Decisión 1 declara load-bearing y vuelve intesteable el caso
"conversación preexistente"; (c) `ConversationTurnConflictError` no existiría y el doble-submit
sería un 500 — un doble click no debería paginar a nadie; el adaptador traduce el SQLSTATE, igual
que `source_repository.py` traduce `55P03`, y el router responde 409.

### Decisión 9 — El adaptador: ocho constantes `sa.text`, y la página de turnos se lee DESC y se invierte

**Elección**. `infrastructure/persistence/postgres/conversation_repository.py`: constantes
`sa.text(...)` a nivel de módulo (`_FIND_OWN_CONVERSATION_SQL`, `_INSERT_CONVERSATION_SQL`,
`_INSERT_MESSAGE_SQL`, `_TOUCH_CONVERSATION_SQL`, `_LIST_CONVERSATIONS_SQL`,
`_GET_CONVERSATION_SQL`, `_LIST_TURNS_SQL`, `_RENAME_CONVERSATION_SQL`), `AsyncConnection`
importado **sólo** bajo `TYPE_CHECKING`, `RETURNING id::text` en todo lo que devuelve un id,
`CAST(:x AS jsonb)` con `json.dumps` para `sources`/`usage` (precedente
`_REPOINT_MANUAL_PAYLOAD_SQL`), `project_id` en el `WHERE` como defensa en profundidad junto a RLS
(precedente `soft_delete`), y **cero** modelos declarativos: `env.py:46` sigue con
`target_metadata = None`.

**Dos decisiones de SQL que una suite verde no atraparía:**

1. **La página de turnos se ordena `DESC` en SQL y se invierte a `ASC` en el adaptador.**
   `_LIST_TURNS_SQL` es `... WHERE conversation_id = :cid [AND turn_index < :before]
   ORDER BY turn_index DESC LIMIT :limit`, y el adaptador da la vuelta a la tupla antes de armar
   `ConversationDetail`. Así el contrato del puerto ("`turn_index ASC`") se cumple **y** la página
   es la **más reciente**, que es la que un chat necesita abrir. Con `ORDER BY turn_index ASC LIMIT
   :limit` directo, una conversación larga abriría por sus turnos más viejos. **Un test con menos
   turnos que `limit` pasa con las dos formas**: el RED tiene que sembrar `limit + 1` turnos.
2. **`message_count` se calcula con una subconsulta escalar correlacionada, no con
   `LEFT JOIN ... GROUP BY`.** Desvío consciente del precedente `_LIST_SOURCES_SQL`
   (`api/routers/sources.py`): ahí no hay `LIMIT` ni orden por actividad. Acá sí, y agrupar antes de
   limitar obliga a agregar **todas** las conversaciones del dueño en el proyecto antes de poder
   aplicar el `ORDER BY updated_at DESC LIMIT :limit`, tirando el orden que el índice ya ofrece. Con
   la subconsulta, el planner conserva la opción de recorrer
   `ix_conversations_owner_activity (org_id, owner_sub, project_id, updated_at DESC)` en orden,
   cortar en `LIMIT` y contar sólo las filas sobrevivientes — como máximo 100, cada una por el
   índice único `(conversation_id, turn_index)`. Con tres filas de fixture las dos formas son
   igual de rápidas, que es exactamente por qué esto no se descubre en test.

El orden de columnas del índice es el correcto y conviene decir por qué: las tres columnas de
igualdad primero (`org_id` y `owner_sub` los pone la política, `project_id` el `WHERE`) y la de
orden al final con su `DESC`.

**Alternativas rechazadas**: (a) SQL inline en el router como `_LIST_SOURCES_SQL` — hay precedente de
las dos formas y la documentada como correcta es el puerto ("deuda #1 / B3 refactor", exploración
§2); (b) un `SELECT` con `LEFT JOIN` para el detalle en un solo statement — repetiría la cabecera
por turno y volvería ambiguo el `limit`; se usan dos statements, cabecera y página; (c) devolver el
`id` que mandó el caller en lugar del `RETURNING id::text` — es literalmente la corrección RISK-001.

### Decisión 10 — La migración: `f7a8b9c0d1e2`, `FOR ALL` justificado, sin índice duplicado, sin `DELETE` y sin volcado

**Elección**. `versions/20260820_0001_f7a8b9c0d1e2_create_conversations.py`, `revision =
"f7a8b9c0d1e2"`, `down_revision = "e6f7a8b9c0d1"` (head verificado), todo `op.execute("""…""")`,
plantilla `postgres/script.py.mako`, sin autogenerate.

`upgrade()` en este orden — la receta de exploración §3 aplicada a dos tablas:

```sql
CREATE TABLE conversations (
    id          uuid PRIMARY KEY,
    org_id      uuid NOT NULL REFERENCES orgs(id),
    project_id  uuid NOT NULL,
    owner_sub   text NOT NULL CHECK (owner_sub <> ''),
    title       text NOT NULL,
    created_at  timestamptz NOT NULL DEFAULT now(),
    updated_at  timestamptz NOT NULL DEFAULT now(),
    UNIQUE (id, org_id, owner_sub),
    FOREIGN KEY (project_id, org_id) REFERENCES projects(id, org_id)
);

CREATE TABLE conversation_messages (
    id                  uuid PRIMARY KEY,
    org_id              uuid NOT NULL REFERENCES orgs(id),
    owner_sub           text NOT NULL,
    conversation_id     uuid NOT NULL,
    turn_index          integer NOT NULL,
    question            text NOT NULL,
    answer              text,
    confidence          double precision,
    retrieval_agreement double precision,
    sources             jsonb NOT NULL DEFAULT '[]'::jsonb,
    usage               jsonb NOT NULL DEFAULT '{}'::jsonb,
    created_at          timestamptz NOT NULL DEFAULT now(),
    UNIQUE (conversation_id, turn_index),
    FOREIGN KEY (conversation_id, org_id, owner_sub)
        REFERENCES conversations(id, org_id, owner_sub)
);

CREATE INDEX ix_conversations_owner_activity
    ON conversations (org_id, owner_sub, project_id, updated_at DESC);

-- función + trigger, table-specific, calcados de sources_touch_updated_at()
CREATE OR REPLACE FUNCTION conversations_touch_updated_at() RETURNS trigger AS $$
BEGIN NEW.updated_at = now(); RETURN NEW; END;
$$ LANGUAGE plpgsql;
CREATE TRIGGER conversations_set_updated_at
    BEFORE UPDATE ON conversations FOR EACH ROW
    WHEN (pg_trigger_depth() = 0)
    EXECUTE FUNCTION conversations_touch_updated_at();

GRANT SELECT, INSERT, UPDATE ON conversations         TO mobeats_app;
GRANT SELECT, INSERT, UPDATE ON conversation_messages TO mobeats_app;

ALTER TABLE conversations         ENABLE ROW LEVEL SECURITY;
ALTER TABLE conversations         FORCE  ROW LEVEL SECURITY;
ALTER TABLE conversation_messages ENABLE ROW LEVEL SECURITY;
ALTER TABLE conversation_messages FORCE  ROW LEVEL SECURITY;

CREATE POLICY tenant_owner_isolation_conversations ON conversations FOR ALL
    USING      (org_id = NULLIF(current_setting('app.current_org_id',   true), '')::uuid
            AND owner_sub = NULLIF(current_setting('app.current_user_sub', true), ''))
    WITH CHECK (org_id = NULLIF(current_setting('app.current_org_id',   true), '')::uuid
            AND owner_sub = NULLIF(current_setting('app.current_user_sub', true), ''));
-- idéntica, mutatis mutandis, para conversation_messages
```

**Cinco puntos que no son obvios y que el implementador necesita:**

1. **`FOR ALL` es correcto acá**, aunque `20260816_0001` haya tenido que partir su política en
   `FOR SELECT` + `FOR UPDATE`. Esa división existió porque su `USING` describía una ventana
   (`status IN ('queued','processing')`) de la que la fila NUEVA salía, y `FOR ALL` re-aplica el
   `USING` a la fila nueva. Acá `USING` y `WITH CHECK` son idénticos y ninguna escritura mueve una
   fila fuera del predicado (`org_id` y `owner_sub` no cambian nunca), así que la salvedad del
   precedente no aplica.
2. **`NULLIF` en los dos ejes, por dos razones distintas.** En `org_id` evita un 500: tras el reset
   de `SET LOCAL` en una conexión de pool el GUC devuelve string vacío, no `NULL`, y `''::uuid`
   revienta (`20260603_0001:170-177`). En `owner_sub` no hay cast que reventar — es `text` — pero
   `owner_sub = ''` **matchearía** una fila cuyo dueño fuese literalmente la cadena vacía, mientras
   `owner_sub = NULL` es falso para todas. El `CHECK (owner_sub <> '')` cierra la puerta por el otro
   lado, y la guarda de la Decisión 6 la cierra en el borde. Resultado diseñado del GUC ausente o
   vacío: **0 filas y ningún 500**.
3. **No se crea un índice extra para `(conversation_id, turn_index)`**: la constraint `UNIQUE` ya lo
   materializa (desvío B). Un segundo índice sobre las mismas columnas es peso muerto en cada
   `INSERT`.
4. **`GRANT` sin `DELETE`** (desvío C). Y `conversation_messages` no lleva `project_id` ni FK a
   `projects`: hereda el proyecto por el padre, y la FK de tres columnas es la que cierra los dos
   ejes de una vez — la validación de FK **no** está sujeta a RLS, que es el mecanismo que cierra
   R3/R7 en `20260605_0001:19-20,76-80`.
5. **Sólo `conversations` lleva trigger.** Un turno es inmutable: no tiene `updated_at`, así que no
   hay nada que tocar en la hija.

`downgrade()`, en orden inverso: políticas (hija, después padre) → trigger → función →
`DROP INDEX ix_conversations_owner_activity` → `DROP TABLE conversation_messages` →
`DROP TABLE conversations`. El `DROP INDEX` es redundante frente al `DROP TABLE` y se conserva a
propósito, igual que en `20260605_0001`: hace legible el orden inverso. **Sin volcado a CSV**
(desvío D): la pérdida de datos se acepta y se declara; el mecanismo honesto es un
`pg_dump -t conversations -t conversation_messages` operativo antes del rollback.

### Decisión 11 — El título: una función pura en `application/services/`, con una única constante de largo

**Elección**. `application/services/conversation_title.py` con `derive_title(question: str) -> str`
y la constante `CONVERSATION_TITLE_MAX_LEN`. Precedente exacto de ubicación:
`application/services/source_naming.py`. La constante la importan **el router** (para derivar) y
**el schema** (para el `max_length` del `PATCH`), así que el largo tiene un solo dueño y una
divergencia entre spec y código es un cambio de una línea.

`derive_title` es total y determinista: normaliza espacios, corta en frontera de palabra si hay una
dentro del límite y con corte duro si no, y **nunca devuelve vacío** — una pregunta vacía o sólo de
espacios cae en una constante de fallback. `/query` **no** gana un `min_length` en `question` en
este cambio: sería un cambio de contrato de un endpoint vivo (un 422 donde hoy hay 200), fuera de
alcance. El largo exacto y el tratamiento del corte los fija `sdd-spec` (D8); este diseño fija dónde
viven.

**Alternativas rechazadas**: (a) derivar en el router — la regla queda sin test unitario propio y sin
un lugar donde el largo sea único; (b) ponerlo en `domain/` — no hay `domain/services/` en el repo y
el precedente de lógica de nombres es `application/services/`; (c) título por LLM — D8 ya lo
descartó por costo, latencia y una modalidad de falla nueva.

### Decisión 12 — Fase 0: el test de head único es unitario y su RED es un árbol de dos heads

**Elección**. `tests/unit/test_alembic_single_head.py`: construye un `ScriptDirectory` sobre
`src/mobeats_kb/infrastructure/persistence/postgres` y afirma `len(heads) == 1`. Es **unitario**: no
necesita contenedor ni base, corre en milisegundos y por lo tanto puede correr en cada commit, que
es la única forma de que atrape un segundo head *cuando aparece*.

Dos gotchas que el implementador necesita:

1. `script_location` en `alembic.ini:11` es **relativo**, así que resolverlo desde el CWD del proceso
   hace que el test pase o falle según desde dónde se invoque `pytest`. La ruta se construye desde
   `pathlib.Path(__file__)`.
2. Un guard que pasa el día que nace no es RED. El RED es un **árbol de fixture con una bifurcación
   deliberada** (`tests/fixtures/alembic_two_heads/`: dos revisiones con el mismo `down_revision`),
   contra el que el mismo helper debe reportar 2. Sin ese segundo test, un helper que devuelva
   siempre 1 pasa para siempre.

**Alternativa rechazada**: un test de integración que corra `alembic heads` como subproceso — más
lento, dependiente del entorno y sin forma de fabricar el caso de dos heads.

## Flujo de datos

```
POST /query
  require(Action.READ) ── claims (sub, org_id, project_ids, roles)
        │
        └─ 0. guarda: claims.sub vacío ⇒ 403          (antes de abrir la transacción)
           ▼
  async with sm() as session:                          ← 1
    async with session.begin():
      conn = await session.connection()                ← 2
      await set_tenant_guc(conn, claims)               ← 3  org_id · project_ids · user_sub
      PgVectorRetrievalAdapter(conn)                   ← 4  + SourceFormatReader
      PostgresConversationRepository(conn)             ← 4  per-request (lleva la conn de la txn)
      repo.find_own(...)  ó  ConversationId.generate() ← 4b SELECT sin FOR UPDATE · 0 escrituras
      QueryKnowledgeUseCase(...)                       ← 5
      try: result = await uc.execute(...)              ← 6  ~5-30 s · SIN XID · SIN locks
      except (no DBAPIError): failure = exc                 (no re-lanza acá)
      ┌──────────── bloque de escritura ─────────────┐ ← 6b  acá se asigna el XID real
      │ INSERT conversations         (si es nueva)   │
      │ INSERT conversation_messages (turn_index SQL)│
      │ UPDATE conversations (touch) (si preexistía) │       último statement
      └──────────────────────────────────────────────┘
    COMMIT                                             ← 7  (salida limpia del bloque)
  if failure: raise                                    ← 7b DESPUÉS del COMMIT
  return QueryResponse(+conversation_id, +message_id)  ← 8

GET|PATCH /projects/{project_id}/conversations[/{id}]
  require(Action.READ) ─→ sm() ─→ session.begin() ─→ conn ─→ set_tenant_guc
                              ─→ PostgresConversationRepository(conn) ─→ puerto ─→ proyección
                              ─→ COMMIT ─→ response model      (None ⇒ 404, nunca 403)
```

`404 y no 403` para una conversación ajena: es invisible por RLS, y un 403 confirmaría que la fila
existe. `sdd-spec` lo fija por escenario.

## Cambios de archivos

Rutas relativas a `apps/backend/` salvo indicación. **17 crear, 8 modificar, 0 borrar** (25 filas
con acción), más 3 filas declaradas sin cambios.

| Archivo | Acción | Detalle |
|---|---|---|
| `tests/unit/test_alembic_single_head.py` | Crear | Fase 0, Decisión 12 |
| `tests/fixtures/alembic_two_heads/**` | Crear | el RED de la Fase 0 (bifurcación deliberada) |
| `src/mobeats_kb/domain/value_objects/ids.py` | Modificar | `+ ConversationId` (mismo molde que los otros cinco) |
| `src/mobeats_kb/domain/entities/conversation.py` | Crear | `Conversation` + `ConversationMessage`, frozen, stdlib, defaults al final con su razón; `created_at` en la entidad y NO persistido |
| `src/mobeats_kb/ports/conversation_repository_port.py` | Crear | puerto + 5 proyecciones + `ConversationTurnConflictError` (Decisión 8) |
| `src/mobeats_kb/infrastructure/persistence/postgres/conversation_repository.py` | Crear | adaptador, 8 constantes `sa.text` (Decisión 9) |
| `src/mobeats_kb/infrastructure/persistence/postgres/versions/20260820_0001_f7a8b9c0d1e2_create_conversations.py` | Crear | migración (Decisión 10) |
| `src/mobeats_kb/infrastructure/persistence/postgres/tenant_guc.py` | Modificar | `_SET_USER_SUB` + tercera ejecución; firma intacta (Decisión 5) |
| `src/mobeats_kb/api/dependencies/rbac.py` | Modificar | guarda de `sub` vacío ⇒ 403 (Decisión 6) |
| `src/mobeats_kb/application/services/conversation_title.py` | Crear | `derive_title` + `CONVERSATION_TITLE_MAX_LEN` (Decisión 11) |
| `src/mobeats_kb/api/schemas/conversations.py` | Crear | `ConversationSummaryOut`, `ListConversationsResponse`, `ConversationTurnOut`, `ConversationDetailResponse`, `RenameConversationRequest` |
| `src/mobeats_kb/api/routers/conversations.py` | Crear | listado, detalle y renombrado, los tres `Action.READ` (D5 confirmado) |
| `src/mobeats_kb/api/main.py` | Modificar | import + `include_router(conversations.router, tags=["conversations"])` |
| `src/mobeats_kb/api/schemas/query.py` | Modificar | `+ conversation_id?` de entrada; `+ conversation_id`, `+ message_id` de salida |
| `src/mobeats_kb/api/routers/query.py` | Modificar | la secuencia de la Decisión 1 + atributos de span |
| `tests/unit/test_conversation_entity.py` | Crear | entidad + `ConversationId` (precedente `test_source_entity.py`) |
| `tests/unit/test_conversation_title.py` | Crear | `derive_title` (precedente `test_source_naming.py`) |
| `tests/unit/test_conversation_repository_port.py` | Crear | forma del puerto y angostura de proyecciones (precedente `test_retrieval_port.py`) |
| `tests/unit/test_conversations_endpoint.py` | Crear | rutas y schemas (precedente `test_list_sources_endpoint.py`) |
| `tests/unit/test_query_schema.py` | Modificar | campos nuevos de `QueryRequest`/`QueryResponse` |
| `tests/unit/test_require_dependency.py` | Modificar | la guarda de `sub` vacío |
| `tests/integration/test_conversation_persistence_rls.py` | Crear | aislamiento por organización **y** por dueño (precedente `test_chunks_persistence_rls.py`) |
| `tests/integration/test_conversation_endpoints.py` | Crear | 200/404/409 y proyección angosta (precedente `test_list_sources_rls.py`) |
| `tests/integration/test_query_persists_turn.py` | Crear | turno en la misma transacción, turno fallido, orden de statements |
| `tests/integration/test_conversations_migration.py` | Crear | reversibilidad a revisión EXPLÍCITA y vuelta a head (precedente `test_vector_persistence.py:348`) |
| `src/mobeats_kb/application/use_cases/query_knowledge.py` | **Sin cambios** | desvío A: la persistencia vive en el router |
| `src/mobeats_kb/infrastructure/persistence/postgres/env.py` | **Sin cambios** | `target_metadata = None` sigue igual: cero modelos declarativos |
| `apps/frontend/**` | **Sin cambios** | es #2b-2 |

## Interfaces / contratos

```python
# api/schemas/query.py — aditivo, con default, misma disciplina que retrieval_agreement/usage
class QueryRequest(BaseModel):
    conversation_id: str | None = None   # ausente ⇒ la conversación nace en este request (D2)

class QueryResponse(BaseModel):
    conversation_id: str | None = None   # en un 200 SIEMPRE viene poblado
    message_id: str | None = None        # idem — es el id del turno, UUID del servidor
```

`str | None = None` por compatibilidad de schema (hay stubs y tests que construyen `QueryResponse`
con pocos campos), pero el contrato es más fuerte que el tipo: **en un 200 los dos vienen
poblados**, incluido el turno con `answer: null`. Es de lo que depende el punto 4 del contrato para
#2b-2 (`ChatMessage.id: number` con `Date.now()` deja de ser válido). `sdd-spec` lo fija por
escenario.

```
GET   /projects/{project_id}/conversations              ?limit  (gt=0, le=100, default 20)
GET   /projects/{project_id}/conversations/{id}         ?limit  (gt=0, le=100, default 50)
                                                        &before (turn_index exclusivo, opcional)
PATCH /projects/{project_id}/conversations/{id}         {"title": str}  (1..CONVERSATION_TITLE_MAX_LEN)
```

Los tres con `Depends(require(Action.READ))`. Cotas `gt=0, le=100` por el precedente de `top_k`
(`api/schemas/query.py:58`). `updated_at` viaja como `datetime` en la proyección y como ISO-8601 con
offset en el response model; la columna es `timestamptz`, así que el valor no es ambiguo — es la
clave de orden que #2b-2 hereda.

**El `PATCH` autoriza con `Action.READ`** (pregunta 1 respondida, consistente con D3 y D5): el
título de la conversación propia no es conocimiento compartido del proyecto y la frontera real es
`owner_sub` por RLS. Es un desvío declarado y el docstring del handler lo dice, para que nadie lo
lea como un copy-paste.

## Multi-tenancy y RBAC

| Eje | Mecanismo | Dónde se impone | Si falla |
|---|---|---|---|
| Organización | `org_id = NULLIF(current_setting('app.current_org_id', true), '')::uuid` | política de las dos tablas | 0 filas (fail-safe), nunca 500 |
| Persona | `owner_sub = NULLIF(current_setting('app.current_user_sub', true), '')` | política de las dos tablas, GUC nuevo | 0 filas; y la guarda del borde devuelve 403 antes de llegar |
| Proyecto | `project_id` en el `WHERE` + ruta anidada + `require(Action.READ)` sobre el path param | RBAC + defensa en profundidad en SQL | 403 de `_resolve_project_id` (`project_id=""`) |
| Integridad cruzada | `FOREIGN KEY (conversation_id, org_id, owner_sub)` y `(project_id, org_id)` | la base; la validación de FK **no** está sujeta a RLS | error de FK, imposible una hija de otro dueño |
| Escritura ajena | `WITH CHECK` idéntico al `USING` | las dos políticas | rechazo del `INSERT`/`UPDATE` |
| Privilegio | `GRANT SELECT, INSERT, UPDATE` (sin `DELETE`), `mobeats_app` sin `BYPASSRLS` | grants + `FORCE ROW LEVEL SECURITY` | `permission denied` |

Acción RBAC: `POST /query` y las tres rutas de conversación usan `Action.READ`. `/query` escribe con
`Action.READ` (D3) y el `PATCH` renombra con `Action.READ` (D5): los dos desvíos están declarados
para la lente de review, no escondidos. `Action.WRITE` en este código gatea cambios al conocimiento
**compartido** del proyecto; una conversación propia no lo es, y promover `/query` a `WRITE` le
negaría la consulta al `viewer` — regresión fijada por escenario en `query-answering:255-260`.

## Estrategia de testing (Strict TDD: ON — RED antes de cada unidad)

| Capa | Qué se prueba | Cómo / precedente |
|---|---|---|
| Unit | head único de Alembic | `ScriptDirectory` + fixture de dos heads (Decisión 12) |
| Unit | `ConversationId` (guard de vacío, `generate`, `__str__`) y las dos entidades frozen | `test_source_entity.py` |
| Unit | `derive_title`: frontera de palabra, corte duro, pregunta vacía ⇒ fallback, idempotencia | `test_source_naming.py` |
| Unit | el puerto no expone `owner_sub` ni `org_id` en ninguna proyección | `test_retrieval_port.py`; aserción por **nombre de campo** sobre los `dataclasses.fields` |
| Unit | `set_tenant_guc` ejecuta tres statements y el tercero lleva `claims.sub` | spy de conexión |
| Unit | `sub` vacío ⇒ 403 antes de abrir transacción | `test_require_dependency.py` |
| Unit | schemas: `conversation_id` opcional de entrada, dos campos nuevos de salida, cotas de `limit`/`title` | `test_query_schema.py`, `test_endpoint_schemas.py` |
| Integración | **negativo obligatorio**: dueño A no lee ni escribe la conversación de dueño B **en la misma organización** | `test_chunks_persistence_rls.py` + `test_reconciler_role_policy.py` |
| Integración | `INSERT` con `owner_sub` ajeno rechazado por `WITH CHECK` | idem |
| Integración | GUC de usuario ausente **o vacío** ⇒ 0 filas y **ningún 500** | idem |
| Integración | `mobeats_app` no puede `DELETE` una conversación | `test_reconciler_role_policy.py:293-300` |
| Integración | el turno se persiste en la MISMA transacción; y si la escritura falla, no hay 200 | httpx + Postgres real |
| Integración | turno fallido: excepción del LLM ⇒ fila con `answer NULL` **y** respuesta de error | fake de LLM que levanta |
| Integración | orden: `set_tenant_guc` antes del retrieval **y** las escrituras después de la generación | spies, forma de `test_set_tenant_guc_called_before_semantic_search` |
| Integración | detalle con `limit + 1` turnos devuelve la página **más reciente** en orden ASC | siembra de `limit + 1` (Decisión 9.1) |
| Integración | reversibilidad: `alembic downgrade e6f7a8b9c0d1` y vuelta a head | `test_vector_persistence.py:348-435` |
| Integración | `viewer` conserva la capacidad de consultar y por lo tanto de tener conversaciones | escenario vigente `query-answering:255-260` |

Gates, todos desde `apps/backend`: `uv run ruff check .` · `uv run ruff format --check .` ·
`uv run mypy src` (strict) · `uv run lint-imports` · `uv run pytest -v`.

**`lint-imports` es el gate que rompe primero si el puerto se tipa mal**: `AsyncConnection` (y
cualquier símbolo de `sqlalchemy`) en `ports/` viola el contrato de pureza de
`apps/backend/pyproject.toml:227-313`.

**Corrección medida durante el apply.** La Decisión 8 de este documento pedía importar
`AsyncConnection` "sólo bajo `TYPE_CHECKING`". Ese mecanismo **no existe**: con
`include_external_packages = true` y `exclude_type_checking_imports` sin declarar (default `False`),
import-linter analiza los imports guardados igual que los normales. Probado por mutación — el import
guardado lleva el contrato de `3 kept, 0 broken` a `2 kept, 1 broken`. La decisión sobrevive en su
intención (el puerto no depende de `sqlalchemy`); lo que cambia es cómo se cumple: el puerto no
nombra tipo de conexión alguno, como `SourceRepositoryPort`, que tampoco lo hace.

## Matriz de amenazas

La matriz de `references/threat-matrix.md` cubre fronteras de shell, subproceso y automatización de
VCS/PR. Este cambio no tiene ninguna: es HTTP, SQL y una migración de Alembic.

| Frontera | Aplicabilidad |
|---|---|
| Rutas tipo documentación (`requirements.txt`, Markdown ejecutable) | **N/A** — no se clasifica ni ejecuta ningún archivo por su ruta |
| Selección de repositorio Git (`git -C`, rutas relativas) | **N/A** — no se ejecuta Git |
| Estado de commit (staged, `commit -a`, índice vacío) | **N/A** — no se ejecuta Git |
| Estado de push (tracking branch, primer push, refspec) | **N/A** — no se ejecuta Git |
| Comandos de PR (`--head`, prefijo de entorno, comandos compuestos) | **N/A** — no se automatiza ningún PR |

El riesgo real de este cambio es de autorización y aislamiento, y vive en §Multi-tenancy y RBAC con
su fila de test por cada afirmación.

## Unidades de trabajo

Unidades de la propuesta, con los archivos de la tabla repartidos. Suma verificada: 17 crear
(2+4+2+2+6+1) y 8 modificar (1+3+1+3) = 25.

| U | Qué aterriza | Crear / Modificar | Depende de | Decisiones |
|---|---|---|---|---|
| U0 | test de head único + fixture de dos heads | 2 / 0 | — | 12 |
| U1 | `ConversationId`, entidades, puerto y proyecciones + unitarios | 4 / 1 | — | 7, 8 |
| U2 | migración `f7a8b9c0d1e2` + test de reversibilidad | 2 / 0 | U0 | 10 |
| U3 | tercer GUC + guarda de `sub` vacío (con su unitario modificado) | 0 / 3 | U2 | 5, 6 |
| U4 | adaptador + integración de RLS de dos ejes | 2 / 0 | U1, U2, U3 | 9 |
| U5 | título, schemas, router de conversaciones, `include_router` + tests | 6 / 1 | U4 | 11, 8 |
| U6 | `POST /query`: entrada, secuencia de escritura, salida ampliada | 1 / 3 | U4 | 1, 2, 3, 4 |
| U7 | reversibilidad verificada de punta a punta | 0 / 0 | U2 | 10 |

U7 no agrega archivos: su test nace en U2 y U7 es la corrida `downgrade` → `upgrade` completa con
los cinco gates.

## Migración / rollout

Sin feature flag y sin rollout por fases: la capacidad es nueva y aditiva. `POST /query` sin
`conversation_id` se comporta como hoy más dos campos en la respuesta, así que un frontend viejo
sigue funcionando sin cambios (la disciplina aditiva de `confidence`/`retrieval_agreement`/`usage`,
otra vez).

Orden de rollback, de la propuesta: (1) **respaldo de las dos tablas si hubo uso real** —el volcado
es operativo, no código de la migración—; (2) `alembic downgrade e6f7a8b9c0d1`; (3) `git revert` del
rango. Invertir (2) y (3) deja dos tablas huérfanas con RLS activo o `/query` insertando en una tabla
inexistente.

**El paso 1 NO es `pg_dump -t` a secas, y esta corrección del texto es el arreglo del hallazgo W3 del
review acotado.** `conversations` y `conversation_messages` tienen `ENABLE` **y** `FORCE ROW LEVEL
SECURITY` (`f7a8b9c0d1e2:227-230`) y sus políticas exigen los dos GUCs (`app.current_org_id`,
`app.current_user_sub`). `pg_dump` fija `row_security = off`, cosa que sólo puede hacer un rol
superusuario o con `BYPASSRLS`. Medido en el contenedor `pgvector/pgvector:pg16` con la migración
aplicada y una conversación sembrada:

| Invocación | Resultado medido |
|---|---|
| `pg_dump -U mobeats_app -t conversations -t conversation_messages` | **exit 1**, `pg_dump: error: query failed: ERROR: query would be affected by row-level security policy for table "conversation_messages"`. No se escribe ningún volcado. |
| idem `--enable-row-security`, sin GUCs seteados | **exit 0**, volcado estructuralmente completo con los `COPY`, y **cero filas de datos**. |
| `pg_dump -U postgres` (el superusuario) | **exit 0**, **1 fila**: la sembrada. |

La fila del medio es la peligrosa: un comando que **termina con éxito** y produce un archivo que
parece un respaldo y no contiene datos. Si el paso 2 se ejecuta confiando en él, las dos tablas se
destruyen sin recuperación posible.

**Por entorno, entonces:**

- **Local (CNPG).** El rol dueño recibe `SUPERUSER` en `postInitSQL`
  (`charts/mobeats-kb/templates/postgres-cluster.yaml:76-83`, rotulado **LOCAL-ONLY**), así que
  `pg_dump -t` corre y trae todas las filas. Es la única fila verde de la tabla, y sólo acá.
- **Gestionado (RDS externo; ese `Cluster` CR queda deshabilitado, misma plantilla:69-70).** La
  concesión de arriba **no aplica** y el rol de runtime es `NOSUPERUSER / NOBYPASSRLS` por
  construcción de la migración B2. Con ese rol, `pg_dump -t` de esas dos tablas **no es ejecutable**:
  o aborta, o miente con cero filas.

**Qué puede hacer un operador del entorno gestionado, dicho sin eufemismos.** Dos caminos, y ninguno
es `pg_dump -t`:

1. **Snapshot o PITR del motor gestionado, tomado antes del paso 2.** Corre por debajo de la capa de
   RLS, no depende de ningún GUC y es el único respaldo que cubre las dos tablas completas. Es el
   camino por defecto del entorno gestionado. Requiere que el rol que lo toma tenga el privilegio del
   proveedor, no un privilegio de Postgres de este repo.
2. **`pg_dump --enable-row-security` con los dos GUCs seteados por conexión** (`PGOPTIONS='-c
   app.current_org_id=… -c app.current_user_sub=…'`), que rescata **las conversaciones de UNA persona
   en UNA organización** y nada más: las políticas son por org **y** por persona, así que por esta vía
   un volcado completo no existe. Sirve para un rescate puntual, no como respaldo del paso 1.

**Y qué NO puede hacer:** obtener por sí mismo un volcado lógico completo de las dos tablas con las
credenciales de la aplicación. Si ni el snapshot del proveedor ni un `BYPASSRLS` otorgado
explícitamente están disponibles, el paso 1 MUST declararse **no ejecutable** y la decisión pasa a
ser explícita —hacer el `downgrade` aceptando la pérdida de ambas tablas, o no hacerlo— en vez de
quedar escondida detrás de un comando que aparenta respaldar.

**Observabilidad** (`rules.apply`: spans en código nuevo). El span `rag.pipeline` que ya existe suma
tres atributos: `conversation.id`, `conversation.created` (bool) y `conversation.turn_index`.
**`owner_sub` no va a ningún span ni a ningún log**: un span sale del proceso, así que aplica la
misma prohibición que a las proyecciones (Decisión 8). Las rutas de conversación no necesitan span
propio: `FastAPIInstrumentor` ya las envuelve (`configure_otel(app)`, `api/main.py:103`).

## Lo que NO se diseña acá

- **Toda la UI** — es #2b-2. Ni un archivo de `apps/frontend`.
- **El texto de los deltas de spec** — lo escribe `sdd-spec` en paralelo, desde la misma propuesta.
- **El troceado en tareas y en PRs** — es `sdd-tasks`, con el guard de 400 líneas.
- **El largo exacto del título y el tratamiento del corte** (D8) y los defaults de `limit`: acá se
  fija dónde vive la constante y cuáles son las cotas; los números los pin `sdd-spec`.
- **Borrado de conversaciones** (y por eso no hay `GRANT DELETE`), **persistencia de feedback**,
  **titulado por LLM**, **provisioning de `users`**, **paginación por cursor**: todos con su razón en
  la propuesta.
- **`min_length` en `QueryRequest.question`** — cambiar eso es tocar el contrato de un endpoint vivo.
- **Endurecer `sub` no vacío en la verificación del token** — se registra en la Decisión 6 como
  endurecimiento futuro con menor radio de explosión que este cambio.
- **La sección de persistencia de conversación del PRD** — la propuesta la deja identificada; se
  escribe al archivar.

## Supuestos y preguntas abiertas

Ninguna pregunta bloquea el diseño. Se registran tres supuestos que `sdd-spec` o `sdd-tasks` pueden
contradecir con un cambio de una línea:

1. **`limit` default 20 (listado) y 50 (detalle)**, cotas `gt=0, le=100`. Si `sdd-spec` elige otros
   números, ganan los del spec; el diseño ya los concentró en constantes de módulo de
   `api/schemas/conversations.py` para que la divergencia sea de una línea y no de tres archivos.
2. **La constante de fallback del título** (pregunta vacía) es la única copia visible al usuario que
   este backend posee. Se deja como constante de módulo para que #2b-2 pueda decidir renderizar su
   propio placeholder.
3. **`before` es un `turn_index` exclusivo**, no un cursor opaco: la paginación por cursor está
   explícitamente diferida y un entero es lo que el detalle acotado necesita hoy.
