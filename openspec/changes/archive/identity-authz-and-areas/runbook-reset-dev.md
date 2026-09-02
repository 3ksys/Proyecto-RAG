# Runbook: reset total de datos en dev (D1, S1c)

> **Estado de hecho de esta tarea (3.1): runbook escrito y revisado — el reset NO se ejecuta en
> este ciclo.** Este documento es la referencia que el usuario corre manualmente contra `dev`
> cuando decida hacerlo. Ningún agente de este batch ejecuta ninguno de estos comandos.

## Por qué existe este reset

D1 (`proposal.md`) es una precondición explícita, no un efecto colateral: **se borran
conversaciones y fuentes ingestadas; las collections se recrean vacías.** La consecuencia de
diseño es que **no hace falta backfill** para las columnas con semántica nueva
(`conversations.owner_user_id` tras el rename D9, `users.status`, `users.idp_subject`,
`users.tokens_valid_from`) — un backfill inventado sobre datos de prueba sin valor es peor que
una tabla vacía. El contenido actual de `dev` es material de prueba; no hay pérdida real.

**Esto NO es parte de ninguna migración de Alembic.** Las migraciones de este cambio
(`b9c0d1e2f3a4`, `c0d1e2f3a4b5`) son válidas con datos existentes o sin ellos — el reset es una
decisión operativa independiente, no un requisito técnico de `ALTER TABLE`. Se documenta acá
porque D1 lo declara como precondición del ciclo completo (S1–S4), no porque el esquema lo exija.

## Orden de ejecución

Ejecutar en este orden — cada paso depende de que el anterior haya terminado, por las FK:

### 1. Backend en modo mantenimiento (opcional pero recomendado)

Si hay tráfico real en `dev`, escalar el backend a 0 réplicas o anunciar la ventana. Este reset
borra conversaciones y fuentes de cualquier usuario conectado en ese momento.

### 2. Borrar los turnos de conversación (tabla hija primero)

```sql
BEGIN;
DELETE FROM conversation_messages;
```

Sin `WHERE`: es un reset total, no selectivo. La tabla hija se borra **antes** que la tabla padre
porque `conversation_messages` tiene una FK compuesta hacia `conversations`
(`(conversation_id, org_id, owner_user_id) REFERENCES conversations(id, org_id, owner_user_id)`) —
borrar el padre primero violaría esa FK.

### 3. Borrar las conversaciones

```sql
DELETE FROM conversations;
```

### 4. Borrar los chunks ingeridos (tabla hija de `sources`)

```sql
DELETE FROM chunks;
```

Igual razón que el paso 2: `chunks` referencia `sources` por FK compuesta.

### 5. Borrar las fuentes ingeridas

```sql
DELETE FROM sources;
```

### 6. Confirmar la transacción

```sql
COMMIT;
```

Los cuatro `DELETE` van en **una sola transacción** — si algo falla a mitad de camino (por ejemplo
una FK que este runbook no previó porque el esquema cambió), `ROLLBACK` deja la base exactamente
como estaba, sin un estado a medio borrar.

### 6b. Vaciar el índice de OpenSearch — NO OMITIR

**Este paso faltaba y es el que deja el sistema en un estado incoherente si se saltea.** Los chunks
se escriben en DOS lados (ADR-024, dual-write): las filas de `chunks` en Postgres y los documentos
del índice `mobeats-kb-chunks` en OpenSearch. El paso 4 borró solo las filas.

Si se omite este paso, el retrieval queda partido: la pata **semántica** lee pgvector sobre
`chunks` y devuelve vacío, mientras la pata **léxica** consulta OpenSearch y sigue devolviendo
contenido de fuentes borradas. El síntoma es una respuesta fundamentada en documentos que ya no
existen, y nada en Postgres lo señala.

**No se hace con un `curl` desde una laptop.** En dev, OpenSearch es AWS OpenSearch Service
**dentro de la VPC** y con auth **SigV4** (`values-dev.yaml:33-36`), así que el endpoint no es
alcanzable desde afuera y las requests hay que firmarlas. Corre desde adentro de la VPC — un
`kubectl exec` en el pod de la API, que ya tiene el adaptador con SigV4 resuelto.

Dos opciones, y la elección importa:

| Opción | Mecanismo | Cuándo |
|---|---|---|
| **Borrar documentos** | `delete_by_term(DEFAULT_INDEX, "org_id", "<uuid-org>")` — usa `delete_by_query` con `refresh=True` (`opensearch_adapter.py:336-363`) | Si querés conservar el mapping actual del índice |
| **Borrar el índice entero** | `DELETE /mobeats-kb-chunks` contra el endpoint de la VPC | **Recomendado para un reset total** |

Por qué se recomienda borrar el índice: `ensure_index` hace `indices.create(..., ignore=400)`
(`opensearch_adapter.py:224-226`), que sobre un índice existente es un **no-op silencioso**. O sea
que un mapping nuevo NUNCA se aplica a un índice que ya existe, y no hay ningún `put_mapping` en el
backend. Borrar el índice es la única forma de que se recree con el mapping vigente en la próxima
ingesta — y es exactamente lo que querés después de un reset que precede a cambios de esquema.

Verificación: el conteo de documentos del índice tiene que dar **0** (o el índice no debe existir,
si se eligió borrarlo).

### 7. Recrear las collections (`projects`) vacías

Las filas de `projects` (las "collections" de cara al producto) **no se borran** — quedan como
contenedores vacíos, listos para que se les asigne contenido nuevo. Si el objetivo es partir de
collections con nombres/organización distinta a la actual, es acá donde se insertan las filas
nuevas de `projects` (mismo patrón que `scripts/seed_tenant.py`, con el `org_id` real de `dev`, no
el UUID fijo de ese script — ese es solo para el realm local de Keycloak).

No hay comando único para este paso: depende de qué collections quiere el usuario en `dev`
después del reset, y eso es una decisión de producto, no un valor fijo que este runbook pueda
adivinar.

### 8. Verificación post-reset

Correr las verificaciones siguientes contra `dev` y confirmar que el resultado es el esperado:

```sql
-- (a) las tablas de conversación quedaron en cero
SELECT count(*) FROM conversations;          -- esperado: 0
SELECT count(*) FROM conversation_messages;  -- esperado: 0

-- (b) las fuentes ingeridas quedaron en cero
SELECT count(*) FROM sources;  -- esperado: 0
SELECT count(*) FROM chunks;   -- esperado: 0

-- (c) las collections existen y están vacías de contenido, pero NO fueron borradas
SELECT id, name FROM projects;  -- esperado: las filas que el paso 7 dejó, no cero filas

-- (d) OpenSearch: el conteo del indice `mobeats-kb-chunks` tiene que dar 0, o el
--     indice no debe existir. NO se verifica con SQL — es el paso 6b, contra el
--     endpoint de la VPC. Si este conteo no es 0, la pata lexica del retrieval
--     sigue devolviendo contenido borrado y la semantica no: estado incoherente.

-- (e) el storage de MinIO/S3 para los objetos crudos de las fuentes borradas
--     NO se limpia con este runbook — es un bucket aparte, sin FK a Postgres.
--     Si hace falta liberar ese espacio, es un paso operativo distinto (fuera
--     de este runbook) contra el bucket `mobeats-kb-raw` (o su equivalente S3).
```

El punto (e) se declara para que nadie asuma que este runbook también vació el storage de
objetos — no lo hace, y confundir "la fila de Postgres desapareció" con "el archivo también
desapareció" deja bytes huérfanos en el bucket sin que nada lo señale.

## Qué este runbook NO cubre, y por qué

- **No toca `users`, `role_grants`, `orgs`.** El reset de D1 es sobre contenido de producto
  (conversaciones, fuentes), no sobre identidad — borrar usuarios reales rompería el bootstrap del
  primer admin (tarea 2.6) y a cualquiera que ya haya iniciado sesión.
- **No es un `TRUNCATE ... CASCADE`.** Un `CASCADE` ciego borraría filas de tablas que este runbook
  no enumeró explícitamente si alguna migración futura agrega una FK nueva hacia `conversations` o
  `sources` — el `DELETE` explícito por tabla, en el orden de FK conocido hoy, es más lento pero
  no puede borrar de más por sorpresa.
- **No corre contra un backup.** Si el usuario quiere preservar el estado actual "por si acaso"
  antes de este reset, es un `pg_dump` operativo aparte, con el mismo criterio que
  `20260820_0001_f7a8b9c0d1e2`'s módulo docstring ya documentó para su propio rollback: "the
  honest mechanism is an operational `pg_dump` BEFORE the rollback."

## Quién lo ejecuta

El usuario, manualmente, contra `dev`, cuando decida que es el momento. Ningún agente de este
batch corre estos comandos — es la instrucción explícita que abrió este batch.
