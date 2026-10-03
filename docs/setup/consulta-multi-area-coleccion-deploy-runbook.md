# Runbook — deploy de `consulta-multi-area-coleccion` (migración `a6b7c8d9e0f1`)

| Campo | Valor |
|-------|-------|
| Aplica a | El primer deploy a `dev` que incluya la revisión `a6b7c8d9e0f1` (`conversation_scope_selection`) |
| Por qué hace falta | La migración borra `conversations.area_id` y `conversations.collection_id` en el mismo paso que agrega el alcance por selección. El código anterior deja de funcionar contra el schema nuevo |
| Regla central | **Fix forward. Nunca volver a la imagen anterior después de que la migración commiteó** |
| Quién lo corre | Quien dispara el job manual `deploy:dev` |
| Decisión de origen | RESILIENCE-001, opción B (`openspec/changes/archive/2026-10-02-consulta-multi-area-coleccion/exploration.md`, Q4 del 4R) |

> **Por qué este runbook vive en `docs/setup/` y no dentro de `openspec/changes/`.** El
> mensaje de rechazo del downgrade de la migración apunta a esta ruta, y la migración es
> historia inmutable: sigue existiendo cuando el cambio ya está archivado. Un runbook
> guardado dentro de la carpeta del cambio se archivaría con él y el mensaje quedaría
> apuntando a nada. Un test de integración verifica que este archivo exista.

---

## 1. Qué cambia y por qué no hay vuelta atrás simple

La revisión `a6b7c8d9e0f1` hace, en **una sola transacción**:

1. crea `conversation_scope_entries` (una fila por área de la selección, con sus carpetas);
2. convierte cada conversación legacy `area` en una selección de una entrada "toda el área";
3. **borra** `conversations.area_id` y `conversations.collection_id`;
4. agrega `conversation_messages.source_collection_ids` y la completa (backfill Q2) para
   cada turno existente.

Se eligió borrar las columnas en el mismo paso, y no en dos (expand/contract), porque es
la convención del repo para un entorno que solo se deploya a `dev`. El costo de esa
elección es este runbook: **el código anterior consulta columnas que ya no existen**. Si
en algún momento el cambio fuera a producción antes de esta ventana, corresponde
expand/contract.

---

## 2. Antes del deploy

### 2.1 Medir el backfill (tarea 2.5) — obligatorio

Se corre **antes** del deploy, contra `dev`, en modo solo lectura:

```bash
cd apps/backend
uv run --env-file .env python scripts/measure_scope_selection_backfill.py
```

- El rol de `DATABASE_URL` **tiene que saltear RLS** (`BYPASSRLS` o superusuario). El
  master de RDS de `dev` es dueño de las tablas pero **no** saltea RLS: con él el script
  sale con código `2` y el mensaje `REFUSED: the connecting role is subject to RLS`. Eso es
  intencional: una medición filtrada por RLS daría cero y parecería buena.
- Alternativa sin ese rol: `--print-sql` imprime el SQL para correrlo a mano dentro de
  `BEGIN READ ONLY; SET LOCAL row_security = off; ... ROLLBACK;` con un rol que lo permita.

La salida tiene dos líneas:

```text
turns: visible=N no_citations=N hidden_uncertain=N total=N
areas: max_per_org=N orgs_with_areas=N cap=100 within_cap=True
```

- `hidden_uncertain` es la cantidad de turnos que quedarán **ocultos para todos** después
  del deploy (cita a un documento borrado, o un `source_url` presente en más de una
  carpeta). Si el número no es el esperado, se habla **antes** de deployar, no después.
- `within_cap=False` significa que alguna organización tiene más áreas que el tope de una
  selección (`MAX_SCOPE_ENTRIES = 100`).

Anotar los números: se comparan con el log del Job en el paso 4.

### 2.2 Elegir y anunciar la ventana

- Una ventana **sin uso**, avisada de antemano a quienes usan `dev`.
- Durante unos minutos `/query` y las conversaciones van a fallar (sección 3). Es esperado.
- No mezclar este deploy con otro cambio de schema en la misma ventana.

---

## 3. Durante el deploy

El job `deploy:dev` (`.gitlab/ci/deploy.yml`) corre, en este orden:

- **paso 9/10**: el Job de migración (`mobeats-kb-migrate-<IMAGE_TAG>`), que ejecuta
  `alembic upgrade head`, y espera su resultado;
- **paso 10/10**: `helm upgrade --atomic` de api, worker y frontend.

**Entre el final del paso 9 y el final del rollout del paso 10, los pods viejos siguen
sirviendo contra el schema nuevo.** En ese lapso `/query` y las lecturas y escrituras de
conversaciones (listado, detalle, compartir, borrar) responden **500** (`column
"area_id" does not exist` o similar en el log del pod). Dura lo que tarda el rollout:
minutos. Es esperado y termina solo cuando los pods nuevos quedan `Ready`.

**`/health` no lo detecta**: responde `{"status": "ok"}` sin tocar la base, así que un
pod viejo contra el schema nuevo se ve sano. No usar `/health` como señal de que el
deploy quedó bien; usar el paso 5.

### 3.1 La migración falla rápido si una consulta la bloquea

La migración pide locks `ACCESS EXCLUSIVE` sobre `conversations`, `conversation_messages`,
`sources`, `areas` y `collections`. Para que una transacción larga (un `/query` mantiene su
transacción durante todo el pipeline, llamada al LLM incluida) no la deje esperando —y con
ella a todo el tráfico encolado detrás— cada sentido de la migración fija
`SET LOCAL lock_timeout = '5s'`.

Si no consigue un lock en 5 s, falla con `canceling statement due to lock timeout`, la
transacción se revierte **entera** (el schema queda exactamente como estaba) y el deploy
aborta **antes** de tocar la app. Ver 5.1.

No hay `statement_timeout`: cortar el backfill a la mitad no dejaría un estado intermedio
(misma transacción), pero convertiría un backfill lento y correcto en un deploy que falla
igual en cada reintento. Por eso su tamaño se mide antes (2.1).

---

## 4. Verificar los conteos del backfill

`deploy:dev` imprime las últimas 100 líneas del log del Job, falle o no. Buscar:

```text
conversation_messages.source_collection_ids backfilled: visible=N no_citations=N hidden_uncertain=N
```

Si hace falta volver a verlo (el Job se conserva 1 h, `ttlSecondsAfterFinished: 3600`), con
el túnel SSM abierto:

```bash
kubectl -n mobeats-kb-dev logs job/mobeats-kb-migrate-<IMAGE_TAG> | grep "backfilled:"
```

`<IMAGE_TAG>` es `${CI_COMMIT_REF_SLUG}-${CI_COMMIT_SHORT_SHA}` del pipeline (lo imprime el
propio job como `job de migración: ...`).

Los tres números deben coincidir con `visible`, `no_citations` y `hidden_uncertain` de 2.1,
salvo los turnos creados entre la medición y el deploy. Una diferencia grande en
`hidden_uncertain` se investiga antes de dar el deploy por bueno.

---

## 5. Si algo falla

### 5.1 La migración falló (paso 9)

La app **no** se rotó y, por ser una sola transacción, el schema **no cambió**. Leer el
error en el log del Job:

- `canceling statement due to lock timeout`, u otro error transitorio (red, túnel, RDS):
  reintentar. El Job lleva el tag de imagen en el nombre y queda guardado en estado
  `failed` durante 1 h, así que **hay que borrarlo antes** de volver a correr `deploy:dev`;
  si no, el reintento vuelve a leer ese mismo `failed`:

  ```bash
  kubectl -n mobeats-kb-dev delete job mobeats-kb-migrate-<IMAGE_TAG>
  ```

  Si vuelve a fallar por lock, buscar qué transacción está abierta
  (`pg_stat_activity`, `state = 'idle in transaction'` o `xact_start` viejo) o esperar a un
  momento sin uso.
- Un error de la propia migración (un dato inesperado): **no** reintentar a ciegas. Es un
  bug: se corrige en un commit nuevo (paso 5.3).

### 5.2 La migración commiteó y falló el `helm upgrade` (paso 10)

Es el estado peligroso. `--atomic` revierte el **release** a la imagen anterior, o sea que
queda **código viejo contra schema nuevo**: el 500 de la sección 3 deja de ser transitorio.

- Reintentar `deploy:dev` **tal cual**. El Job de migración de ese tag ya terminó bien, el
  reintento lo ve `succeeded` y pasa directo al `helm upgrade`. No hace falta borrarlo.
- Si el `helm upgrade` falla por un problema del código nuevo, corregir hacia adelante
  (5.3).

### 5.3 Fix forward, siempre

- Un problema del código nuevo se arregla con **un commit nuevo** a `dev` y su pipeline.
- **Nunca** `helm rollback`, ni deployar un `IMAGE_TAG` anterior, ni volver el chart a una
  versión previa, después de que la migración commiteó. Ninguna imagen anterior a este
  cambio funciona contra el schema nuevo, y `/health` no lo va a avisar.
- **No** usar `alembic downgrade` como plan de recuperación (sección 6).

---

## 6. Límites del downgrade

`alembic downgrade f5a6b7c8d9e0` existe, pero **no es un rollback del deploy**:

- **Se niega**, antes de tocar nada y con el marcador `REFUSING TO DOWNGRADE`, apenas
  exista **una** conversación que el schema viejo no puede expresar: una selección con dos
  o más entradas, o una entrada con carpetas explícitas. El mensaje dice cuántas hay de cada
  tipo y apunta a este runbook. Después del deploy, cualquier consulta multi-área o por
  carpeta crea una así: en la práctica, la negativa es lo esperable.
- Toma los mismos locks con el mismo `lock_timeout = 5s` (3.1).
- Aun cuando procede, **pierde**: `conversations.collection_id` vuelve vacía (sus valores
  ya los borró el upgrade) y la procedencia por turno (`source_collection_ids`) se
  descarta, con lo que la revocación retroactiva deja de aplicar y vuelve a regir el
  snapshot de `sources`.
- Tiene que ir acompañado de deployar la imagen anterior, con la misma ventana de 500 que
  la sección 3, en el sentido inverso.

### 6.1 Re-escopar a mano para que el downgrade proceda

Es posible con SQL como dueño de las tablas, pero **cambia el significado de cada
conversación tocada**, y por eso no es una vía de recuperación sino un último recurso
decidido con producto. Esbozo, a revisar antes de usar:

```sql
BEGIN;
-- Requiere un rol que saltee RLS: la tabla está en FORCE ROW LEVEL SECURITY y el dueño
-- sin BYPASSRLS ve cero filas (el UPDATE/DELETE "funciona" sin tocar nada).
SET LOCAL row_security = off;  -- si RLS aplicara al rol, esto hace que falle en vez de filtrar

-- Cuántas conversaciones bloquean el downgrade, antes de tocar nada.
SELECT count(*) FILTER (WHERE n > 1) AS varias_entradas,
       count(*) FILTER (WHERE con_carpetas) AS carpetas_explicitas
  FROM (SELECT conversation_id, count(*) AS n, bool_or(sensitivities IS NOT NULL) AS con_carpetas
          FROM conversation_scope_entries GROUP BY conversation_id) t;

-- ACHICA el alcance: se queda con la primera entrada.
DELETE FROM conversation_scope_entries WHERE position > 0;
-- AGRANDA el alcance: la entrada pasa a "toda el área".
UPDATE conversation_scope_entries SET sensitivities = NULL WHERE sensitivities IS NOT NULL;

-- Repetir el SELECT de arriba: tiene que dar 0 y 0. Recién entonces COMMIT; si no, ROLLBACK.
ROLLBACK;
```

Qué se pierde: una conversación `[Tecnología, Marketing · Confidencial]` pasa a ser
"Tecnología completa", aunque sus respuestas anteriores citen Marketing, y las preguntas
siguientes buscan en otro conjunto del que la persona eligió. Borrar esas conversaciones es
la alternativa honesta cuando el significado no se puede conservar.

---

## 7. Fuera de este runbook (seguimiento)

- `/health` no verifica que el schema esté en la revisión que el código espera; un check
  de revisión de Alembic haría visible el estado de 5.2.
- `deploy:dev` no distingue "migró y falló el rollout" de "no migró": las dos terminan en el
  mismo job fallido, y solo el log dice cuál fue.
- Si el cambio llega a un entorno con datos que no se pueden perder, la migración en un
  paso deja de ser aceptable: expand/contract.
