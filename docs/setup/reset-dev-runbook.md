# Runbook — vaciar y resembrar `dev`

| Campo | Valor |
|-------|-------|
| Aplica a | El entorno `dev` (EKS `mobeats-kb-dev`, ns `mobeats-kb-dev`) |
| Cómo se corre | Dos jobs **manuales** del pipeline: `reset:dev-wipe` y `reset:dev-seed` |
| Quién lo corre | Operador con acceso al pipeline de la rama `dev`. **No** es un paso de código |
| Reversible | El **vaciado NO lo es**. La siembra sí (es idempotente y se puede relanzar) |

> **Por qué este runbook vive en `docs/setup/` y no dentro de `openspec/changes/`.**
> Un runbook guardado adentro de una carpeta de cambio se archiva junto con el cambio,
> y el próximo que lo necesita no lo encuentra. Ya pasó: el precedente es
> `openspec/changes/archive/identity-authz-and-areas/runbook-reset-dev.md`, que además
> **describe un procedimiento que no funciona** (ver §6).

---

## 1. Los dos jobs, y por qué son dos

| Job | Qué hace | Reversible |
|---|---|---|
| `reset:dev-wipe` | Vacía Postgres, **dropea** el índice de OpenSearch y borra todos los objetos de S3 | **NO** |
| `reset:dev-seed` | Recrea la organización y siembra Áreas, Niveles y la matriz de accesos | Sí — idempotente |

**Están separados a propósito.** El vaciado es irreversible y la siembra no. Si fueran un
solo job, un error en la siembra obligaría a repetir el vaciado. Separados, la siembra se
relanza sola tantas veces como haga falta.

---

## 1.b Precondición de infraestructura — se paga UNA vez

**`reset:dev-wipe` no puede correr hasta que se haya aplicado el Terraform de este cambio.**

El bucket raw tiene **versioning**, así que vaciarlo de verdad necesita
`s3:DeleteObjectVersion` y `s3:ListBucketVersions`. El rol IRSA del backend **no los tiene**,
y **no debe tenerlos**: `source-duplicate-detection`
§`raw-s3-anterior-se-conserva-siempre` apoya un MUST en que el objeto anterior sobreviva a
una sobrescritura, y hoy IAM lo garantiza incluso frente a un bug de la aplicación.

Por eso el vaciado corre con **su propio ServiceAccount y su propio rol**
(`aws_iam_role.reset` en `infra/terraform/modules/iam/main.tf`), acotado a S3 + borrar el
índice de OpenSearch, sin Bedrock. Mismo criterio con el que este stack ya separa
`mobeats_app`, `mobeats_identity` y `mobeats_reconciler`.

```
1. apply:dev (terraform)     ← crea mobeats-kb-dev-reset-irsa
2. terraform output iam_reset_role_arn
   -> tiene que coincidir con la annotation de `resetJob.serviceAccount` en values-dev.yaml
```

Si se saltea, el síntoma es un **AccessDenied en el paso 2/3 del vaciado** (S3), con el
índice de OpenSearch ya dropeado y Postgres todavía intacto. Es recuperable —el orden interno
es deliberado, ver §6.e— pero es una corrida perdida.

**El ServiceAccount ya NO es precondición: lo trae el propio `reset:dev-wipe`** (su paso 4,
desde `charts/mobeats-kb/templates/reset-serviceaccount.yaml`). Hasta el 2026-09-05 este
runbook listaba `deploy:dev` como paso 3 porque era el único que lo creaba — y eso contradecía
el `needs: []` del job, que promete independencia del deploy. Corrido contra `dev` con el SA
ausente, el Job pasó **38 minutos en `FailedCreate` sin crear un solo pod** (no borró nada:
iba en modo inventario):

```
Error creating: pods "mobeats-kb-reset-wipe-...-" is forbidden: error looking up service
account mobeats-kb-dev/mobeats-kb-reset: serviceaccount "mobeats-kb-reset" not found
```

El SA se aplica con la metadata de propiedad de Helm (`meta.helm.sh/release-name` y
`meta.helm.sh/release-namespace`) escrita en el template, así que el `deploy:dev` siguiente lo
**adopta** en vez de rechazarlo. Sin esas dos anotaciones un vaciado dejaba el deploy siguiente
muerto con `invalid ownership metadata` — medido con helm 3.16.4 contra un cluster real, en los
cuatro órdenes posibles (vaciado→deploy, deploy→vaciado, y repitiendo cada uno).

---

## 2. Orden de ejecución

```
1. reset:dev-wipe            ← irreversible
2. deploy:dev                ← las migraciones corren sobre base limpia
3. reset:dev-seed            ← seed_tenant  (recrea la org)
4.   (mismo job)             ← seed_access_matrix (Áreas, Niveles, accesos)
5. las personas entran por Google y se auto-aprovisionan SIN sujeto ni grants
6. bootstrap_admin           ← el primer Admin
7. re-ingesta de contenido
```

**Los pasos 5 y 6 son intercambiables**, y conviene saberlo porque es lo primero que da
miedo. Verificado en `apps/backend/scripts/bootstrap_admin.py`: el script hace un `SELECT`
explícito por email y, **si el usuario ya existe, igual aplica un `UPDATE` incondicional de
`is_admin`**. O sea que da lo mismo si la persona ya entró por Google antes de que corras
el bootstrap — la marca de Admin se aplica igual.

**Lo que SÍ es rígido: los pasos 3 y 4 van antes que el 6.** No se puede asignar un Área o
un Nivel que todavía no existe.

**Y el paso 2 va después del 1**, no al revés: el vaciado no toca el esquema, pero el
deploy es lo que aplica cualquier migración nueva, y hacerlo sobre tablas vacías evita que
un backfill tenga que adivinar sobre datos que se iban a tirar igual.

---

## 3. Correr el vaciado

### 3.a Primero sin confirmación — eso ES el dry-run

Disparar `reset:dev-wipe` **sin variables**. El Job imprime el inventario y **sale sin
tocar nada** (exit 3); el pipeline lo reporta **verde** y explica que fue modo inventario.

Salida real del script (medida contra contenedores descartables, **no** contra dev):

```
DESTINO  postgres  localhost/mobeats_kb
         opensearch http://localhost:59200  indice mobeats-kb-chunks
         s3         mobeats-kb-dev-raw

ESTO ES LO QUE SE VA A BORRAR:

  tabla                        estimado   count(*)
  area_levels                         0          0
  areas                               0          0
  chunks                              0          0
  collections                         1          0
  conversation_messages               0          0
  conversations                       0          0
  level_area_access                   0          0
  orgs                                1          0
  personal_projects                   0          0
  platform_permission_grants          0          0
  sources                             1          0
  subareas                            0          0
  users                               1          0

NOTA DE RLS: en estas tablas `count(*)` devolvio 0 pero la estimacion dice que tienen
filas, o sea que la conexion esta FILTRADA por `FORCE ROW LEVEL SECURITY` (el master de
RDS es rds_superuser, no superusuario). La columna que vale es la estimada: collections,
orgs, sources, users

  opensearch  indice mobeats-kb-chunks: 1 documentos -> SE DROPEA
  s3          3 versiones + 1 delete markers, 38 bytes -> SE BORRAN TODAS

  NO se tocan: el esquema, alembic_version, los roles del cluster, las extensiones ni los GRANT.

SIN CONFIRMACION - no se toco nada. Para ejecutar el vaciado hay que pasar exactamente:

    WIPE mobeats_kb@localhost

(en el job manual de GitLab: variable RESET_CONFIRM con ese valor).
```

**Leé las DOS columnas.** `count(*)` está filtrado por RLS y puede decir `0` sobre una
tabla llena; la columna que vale es `estimado`. El §6.b explica por qué.

### 3.b Después, con confirmación

`Run job` → agregar la variable:

| Variable | Valor para `dev` |
|---|---|
| `RESET_CONFIRM` | `WIPE mobeats_kb@mobeats-kb-dev-postgres.c034iwemktkv.us-east-1.rds.amazonaws.com` |

El token lleva el destino adentro **a propósito**: uno tipeado para un entorno no puede
autorizar otro, ni copiado y pegado. El valor exacto también sale impreso en el paso 3.a,
así que no hay que transcribirlo de memoria.

Variable opcional:

| Variable | Para qué |
|---|---|
| `RESET_IMAGE_TAG` | Correr el Job con un tag de ECR distinto del de este pipeline |

> El vaciado vive en `mobeats_kb.infrastructure.ops.reset_dev`, o sea dentro de `src/`,
> así que viaja en **cualquier** imagen construida desde ese commit en adelante. El job
> verifica contra ECR antes de abrir el túnel y aborta con un mensaje legible si el tag
> no existe.

---

## 4. Correr la siembra

Disparar `reset:dev-seed`. No pide confirmación (no borra nada) y es idempotente.

Siembra la org con el id de `auth.selfServiceOrgId` de `values-dev.yaml`:
`455de1e7-eca1-41a6-8467-9086e1dae138`.

> **Esta es la trampa principal de todo el procedimiento, y por eso el chart se niega a
> renderizar el Job si ese valor está vacío.** `users.org_id` tiene FK a `orgs(id)`. Si el
> vaciado borra `orgs` y la siembra no la recrea **con ese id exacto**, el
> auto-aprovisionamiento **falla al insertar** y nadie puede entrar. El Job toma el id del
> MISMO valor que consume la api, así que no puede divergir; lo que hay que cuidar es no
> sembrar a mano con otro id.

Salida real de los dos scripts, ejecutada contra un Postgres descartable ya vaciado:

```
== 1/2 == seed_tenant
✓ Tenant sembrado en Postgres (idempotente — re-ejecutá sin miedo):
    org      id=455de1e7-eca1-41a6-8467-9086e1dae138   name='Tekiio'
    project  id=9b1c7a4e-2f3d-4a5b-8c6d-0e1f2a3b4c5d   org=455de1e7-...   name='Knowledge Base'

== 2/2 == seed_access_matrix
✓ Configuración inicial sembrada para org=455de1e7-eca1-41a6-8467-9086e1dae138 (316 sentencias).
  PERMISOS DE PLATAFORMA concedidos a Niveles: 135 filas.
  Los 6 permisos de ADMIN no se conceden a ningún Nivel: ese eje sí queda en cero.
```

Estado resultante, contado con un superusuario (o sea **sin** el filtro de RLS):

| tabla | filas |
|---|---|
| `orgs` | 1 |
| `collections` | 28 (1 de `seed_tenant` + 27 carpetas de la matriz) |
| `areas` | 9 |
| `area_levels` | 27 |
| `level_area_access` | 112 |
| `platform_permission_grants` | 141 |

Una **segunda** corrida completa deja esos mismos números: la idempotencia está medida, no
supuesta.

---

## 5. El primer Admin (paso 6)

`reset:dev-seed` **no** crea ningún Admin, y eso es deliberado: el auto-aprovisionamiento
no concede nada, así que `bootstrap_admin` es el único arranque en frío.

Se corre con `infra/secrets/60-bootstrap-admin.yaml` (ver su cabecera: el `org_id` **no**
tiene default útil y equivocarlo es un fallo silencioso). El `org_id` es el mismo de §4.

### 5.b Si lo corrés a mano, la password del master **se percent-encodea**

El Job de arriba ya lo hace. Este bloque es para el otro camino —port-forward y
`export DATABASE_URL=...` tipeado en una terminal—, que es el único que ningún manifiesto
cubre.

```sh
kubectl -n mobeats-kb-dev port-forward svc/<rds-proxy-o-tunel> 5432:5432 &

# La password del master de RDS NO se pega cruda en el DSN.
export PG_USER="$(kubectl -n mobeats-kb-dev get secret mobeats-kb-postgres-secret \
  -o jsonpath='{.data.username}' | base64 -d)"
export PG_PASSWORD="$(kubectl -n mobeats-kb-dev get secret mobeats-kb-postgres-secret \
  -o jsonpath='{.data.password}' | base64 -d)"

ENC_USER=$(python -c 'import os,urllib.parse;print(urllib.parse.quote(os.environ["PG_USER"], safe=""))')
ENC_PASS=$(python -c 'import os,urllib.parse;print(urllib.parse.quote(os.environ["PG_PASSWORD"], safe=""))')
export DATABASE_URL="postgresql+asyncpg://${ENC_USER}:${ENC_PASS}@127.0.0.1:5432/mobeats_kb"

cd apps/backend
uv run python scripts/bootstrap_admin.py --email <el-del-IdP> --org-id <uuid de §4>
```

**Por qué, y no es hipotético.** El 2026-09-05 `reset:dev-seed` murió contra `dev` con:

```
ValueError: bad query field: 'Ij2S@mobeats-kb-dev-postgres...:5432/mobeats_kb'
```

La password del master trae un `?` sin encodear, y `asyncpg` parsea el DSN con
`urllib.parse`: **todo lo que sigue al `?` se lee como query string**. Los tres scripts
(`seed_tenant.py`, `seed_access_matrix.py`, `bootstrap_admin.py`) le pasan `DATABASE_URL`
directo a `asyncpg.connect` — no hay ningún parser propio que pueda absorberlo.

Y no es un caracter puntual que se arregle una vez: el RDS de dev usa
`manage_master_user_password = true`, o sea que **AWS rota esa password sola**. Medido
contra `pgvector/pgvector:pg16` (2026-09-06), cada carácter rompe distinto:

| carácter crudo | `asyncpg.connect` (los 3 scripts) | `make_url` (SQLAlchemy: migración, vaciado) |
|---|---|---|
| `?` | `ValueError: bad query field` | parsea bien |
| `#` | `ValueError: invalid literal for int()` | parsea bien |
| `/` | `ValueError: invalid literal for int()` | parsea bien |
| `@` | `gaierror: getaddrinfo failed` | **`host='ss@…'` — disca otro host, sin error** |
| `%` | ninguno: `%41` se decodifica a `A` y falla la **auth** | igual |

Las dos últimas filas son las peligrosas porque no dicen "DSN": el `@` parece un problema
de red y el `%` parece una password equivocada.

**Si te olvidás, los scripts te lo dicen.** Desde 2026-09-06 los tres validan el DSN
**antes** de conectar y salen con un mensaje que nombra los caracteres ofensores y el
comando para arreglarlo (nunca la password). No lo encodean solos a propósito: un DSN ya
encodeado y uno sin encodear son indistinguibles, así que "arreglarlo" convertiría un
`%3F` legítimo en `%253F`. El detalle completo está en el docstring de
`apps/backend/src/mobeats_kb/infrastructure/persistence/postgres/dsn.py`.

---

## 6. Las decisiones, y por qué

### 6.a Se vacía con `TRUNCATE`, no con `DELETE`, ni con `downgrade base`, ni con `DROP SCHEMA`

| Candidato | Por qué NO |
|---|---|
| `DELETE FROM ...` (el runbook archivado) | **No funciona, y falla en silencio.** Ver 6.b |
| `alembic downgrade base` + `upgrade head` | Hoy está **bloqueado**: el downgrade de `a4b5c6d7e8f9` se niega si hay conversaciones sin colección, que son *todas*. Además haría depender un borrado irreversible del camino de downgrade completo —la superficie menos ejercitada del repo— y bajar de `20260824_0002` toca el rol `mobeats_identity`, cuya password existe **sólo** en el Secret de la app |
| `DROP SCHEMA public CASCADE` + recrear | Destruye lo caro de reponer: la extensión `vector`, la ACL del schema `public` (PG15 cambió su dueño y su GRANT por default) y todo GRANT que no venga de una migración. Lo que se pierda ahí no falla en el vaciado sino después, en runtime. Y reaplica la historia entera de migraciones |

`TRUNCATE` gana porque **las policies de RLS no se aplican a `TRUNCATE`** (aplican a
SELECT/INSERT/UPDATE/DELETE y a nada más), es **transaccional** —un fallo a mitad deja la
base como estaba, verificado con un `ROLLBACK`— y no toca roles, extensiones, GRANT ni
`alembic_version`.

**La lista de tablas se deriva de `pg_class`, no se escribe a mano.** El runbook archivado
rechazaba `CASCADE` con un argumento correcto —"borraría filas de tablas que este runbook
no enumeró"— y la respuesta no es enumerar menos sino enumerar **todo** desde el catálogo:
si están todas, `CASCADE` no tiene nada que alcanzar por sorpresa, y una migración futura
no puede dejar una tabla afuera por olvido.

### 6.b El `0` de la RLS: por qué `count(*)` miente y `DELETE` no borra

El rol que corre esto es el **master de RDS**, que es `rds_superuser` y **NO** superusuario
real, así que `FORCE ROW LEVEL SECURITY` lo filtra igual que a cualquiera (ya está dicho en
`infra/secrets/50-seed-org-project.yaml`).

Medido contra `pgvector/pgvector:pg16` con un rol NOSUPERUSER/NOBYPASSRLS **dueño** de las
tablas —el único shape en el que `FORCE` muerde—, con una fila presente:

```
=== count(*) SIN GUC como owner NOSUPERUSER ===
 visible_sources   ->  0
=== DELETE SIN GUC ===
 DELETE 0
=== ANALYZE + reltuples (inmune a RLS) ===
 sources  ->  1
=== superusuario: la fila sigue ahi ===
 real_sources  ->  1
```

O sea que **el procedimiento del runbook archivado —`DELETE FROM` tabla por tabla— borra
cero filas y sale con éxito.** No lanza ningún error. Está fijado en
`apps/backend/tests/integration/test_reset_dev_wipe.py`.

**Cómo se esquiva:** el inventario usa `pg_class.reltuples` **después de un `ANALYZE`
dirigido**, que es inmune a RLS, y reporta las **dos** lecturas una al lado de la otra.
Cuando discrepan, esa discrepancia ES la señal, y el script la nombra. Dos detalles que
costaron una medición cada uno:

- `reltuples` vale **-1** en una tabla nunca analizada, así que el `ANALYZE` no es opcional;
- el `ANALYZE` va **con lista explícita de tablas**: uno pelado, como dueño-no-superusuario,
  emite ~68 `WARNING: permission denied to analyze "pg_..."` y ahoga el log del Job.

### 6.c OpenSearch: se **dropea** el índice, no se vacía

`ensure_index` usa `indices.create(..., ignore=400)`, que sobre un índice existente es un
**no-op silencioso**: un mapping nuevo nunca se aplica. Vaciar los documentos conserva el
mapping viejo y arrastra el CRITICAL que documenta
[`opensearch-index-mapping-drift-runbook.md`](opensearch-index-mapping-drift-runbook.md).
Dropearlo lo elimina de raíz y la próxima ingesta lo recrea con el mapping vigente.

### 6.d S3: el bucket raw tiene **versioning**, y eso cambia qué es "borrar"

`infra/terraform/modules/data/s3.tf` crea el bucket con `versioning = { enabled = true }`.
En un bucket versionado, `delete_object` **no borra**: escribe un *delete marker*.
Medido contra MinIO con versioning:

| Después de `put_object` + `delete_object` | |
|---|---|
| `list_objects_v2` | **0 objetos** — parece limpio |
| `list_object_versions` | **1 versión + 1 delete marker** — los bytes siguen ahí |

Un purgado escrito con `list_objects_v2` reportaría éxito sobre un bucket que conserva todo
el contenido. Por eso el vaciado enumera con `list_object_versions`, borra **por
`VersionId`** (delete markers incluidos) y **re-inventaria al final**: si queda algo, falla
ruidosamente en vez de declarar éxito.

Ese mismo hecho es el que obliga al rol IRSA aparte de §1.b: borrar por `VersionId` es una
acción de IAM **distinta** de `s3:DeleteObject`, y dársela al backend anularía una garantía
de la que depende un requirement vivo.

> **La tensión que esto deja, dicha en voz alta.** El requirement
> `raw-s3-anterior-se-conserva-siempre` invoca la "regla de oro" del PRD §4.3 —los originales
> se conservan y la reingesta es siempre posible sin pérdida de datos—. Un vaciado total de
> S3 destruye originales. **No lo falsifica**: ese requirement acota explícitamente su
> alcance a *una sobrescritura* ("este cambio MUST NOT agregar ningún código de limpieza para
> ese objeto"), y sus dos escenarios pytest siguen valiendo tal cual. Pero la regla de oro
> gobierna lo que el **producto** puede hacer solo, y este vaciado es una decisión operativa
> explícita, confirmada a mano, sobre un entorno cuya premisa es que su contenido es material
> de prueba. Si algún día `dev` deja de serlo, esta línea es la que hay que releer.

### 6.e El orden interno del vaciado: derivados primero, fuente de verdad al final

OpenSearch → S3 → Postgres. No hay transacción que cruce los tres, así que importa en qué
estado queda una corrida cortada a la mitad. Con este orden, un corte deja filas en Postgres
apuntando a objetos que ya no están: un estado **detectable** y que se repara re-corriendo.
El orden inverso deja Postgres vacío y el índice lleno, que es exactamente la degradación
muda del runbook de OpenSearch. **Las tres operaciones son idempotentes: re-correr el job es
la reparación.**

---

## 7. Las tres guardas

1. **`when: manual` + `if: $CI_COMMIT_BRANCH == "dev"`.** El job **no existe** en ninguna
   otra rama, igual que `deploy:dev`.
2. **Entorno, en dos capas que no comparten fuente.**
   - El template del chart hace `fail` si `global.env != "dev"`: el manifiesto **no puede ni
     renderizarse** fuera de dev.
   - El script verifica el host, la base, el dominio de OpenSearch y el bucket contra el
     bloque `resetJob.expect` de `values-dev.yaml`. **Ese bloque está duplicado a mano a
     propósito**: si las dos puntas de la comparación salieran del mismo valor, siempre
     coincidirían y no verificaría nada. Así, re-apuntar dev a otro RDS obliga a tocar
     también el único bloque cuyo propósito es autorizar un borrado.
   - Encima, `current_database()` **lo contesta el servidor**: es el único hecho de los
     cuatro que no sale de ningún archivo de este repo.

   *Lo que esto NO prueba:* que el host no sea un alias DNS hacia otro servidor. Para eso no
   hay chequeo barato, y decirlo es más útil que dar la impresión de que está cubierto.
3. **Confirmación tipeada.** Sin `RESET_CONFIRM` con el token exacto no se toca nada.

Las cuatro negativas, ejecutadas:

```
### entorno != dev
ENTORNO NO PERMITIDO: 'prod'. Este vaciado solo corre contra 'dev', ...            EXIT=2
### host esperado distinto
HOST INESPERADO: el DSN apunta a 'localhost' y el entorno esperado es 'otro-rds...' EXIT=2
### base esperada distinta
BASE INESPERADA EN EL DSN: 'mobeats_kb', esperada 'otra_base'.                     EXIT=2
### bucket esperado distinto
BUCKET INESPERADO: 'mobeats-kb-dev-raw', esperado 'mobeats-kb-prod-raw'.           EXIT=2
### confirmacion equivocada
SIN CONFIRMACION - no se toco nada. ...                                            EXIT=3
```

Después de las cinco, el índice de OpenSearch seguía con su documento y `orgs` con su fila:
**ninguna negativa toca nada**.

Y el template, fuera de dev o sin `selfServiceOrgId`:

```
Error: reset-wipe-job: global.env es "prod" y este Job SOLO se renderiza para 'dev'.
Error: reset-seed-job: auth.selfServiceOrgId esta vacio. La org SE TIENE QUE recrear
       con ESE id exacto: `users.org_id` tiene FK a `orgs(id)` ...
```

---

## 8. Verificación después del vaciado

Ejecutada contra el contenedor descartable, con un **superusuario** (o sea sin el filtro de
RLS, que es la única forma de que el `0` signifique algo):

```
 orgs | users | sources |   revision
------+-------+---------+--------------
    0 |     0 |       0 | e8f9a0b1c2d3      <- alembic_version INTACTO

      rolname
--------------------
 mobeats_app                                <- los roles NO se tocan:
 mobeats_reconciler                            la password de mobeats_identity
 mobeats_identity                              sólo existe en el Secret

 tablas: 14                                 <- el esquema queda en head
 extensiones: plpgsql, vector                <- la extensión sigue instalada

 GET /mobeats-kb-chunks -> 404               <- el índice fue dropeado, no vaciado
 s3: versions=0 delete_markers=0             <- contado POR VERSIÓN, no por objeto visible
```

**Contra `dev`, la verificación equivalente es el log del propio Job**, que imprime el
inventario post-vaciado y falla si alguna tabla queda con filas estimadas.

---

## 9. Lo que este runbook NO cubre

- **No hace backup.** Si querés preservar el estado "por las dudas", es un `pg_dump`
  operativo aparte, ANTES de disparar el vaciado.
- **No re-ingesta contenido.** El paso 7 es manual y depende de qué material querés en dev.
- **No toca Valkey/Redis.** La cola de arq puede quedar con jobs encolados apuntando a
  fuentes que ya no existen; el worker los va a fallar. Si molesta, es `rotate:valkey-dev`
  o un flush aparte.
- **No reindexa.** Después del vaciado el índice **no existe**; se recrea solo con la
  primera ingesta, con el mapping vigente. Eso es lo buscado.

## Referencias

- `apps/backend/src/mobeats_kb/infrastructure/ops/reset_dev.py` — el vaciado y su razonamiento completo
- `apps/backend/tests/integration/test_reset_dev_wipe.py` — las premisas medidas (RLS, versioning)
- `charts/mobeats-kb/templates/reset-wipe-job.yaml` / `reset-seed-job.yaml` — los dos Jobs
- `apps/backend/src/mobeats_kb/infrastructure/persistence/postgres/dsn.py` — por qué se
  percent-encodea el DSN, qué hace cada carácter y qué NO puede detectar (§5.b)
- `apps/backend/tests/unit/test_dsn_credentials_encoding.py` — fija que los seis
  manifiestos que arman un DSN lo encodeen; sin ese test el fix es una línea borrable
- `apps/backend/tests/integration/test_dsn_special_characters.py` — los tres scripts
  contra un Postgres real con una password que trae `?`, `#`, `@` y `/`
- `charts/mobeats-kb/templates/reset-serviceaccount.yaml` — el SA del vaciado, y por qué lleva
  la metadata de propiedad de Helm escrita en el template
- `scripts/k8s-job-evidence.sh` — lo que imprime el último paso de los dos jobs cuando el pod
  **no llegó a arrancar** y por lo tanto no hay logs
- `.gitlab/ci/deploy.yml` — `reset:dev-wipe` y `reset:dev-seed`
- [opensearch-index-mapping-drift-runbook.md](opensearch-index-mapping-drift-runbook.md) — por qué se dropea el índice
- `infra/terraform/modules/iam/main.tf` — `aws_iam_role.reset` y por que esta separado del backend
- `infra/secrets/60-bootstrap-admin.yaml` — el primer Admin
