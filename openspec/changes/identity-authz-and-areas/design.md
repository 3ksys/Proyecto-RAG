# Diseño: identity-authz-and-areas

> **Nota de tamaño.** El presupuesto por defecto de un `design.md` (800 palabras) no cabe acá: este
> es carril Grande y el enunciado pide DDL, políticas RLS, la regla de resolución, el punto de
> inserción en el backend, el rediseño de la revocación y una sección de riesgos con modo de falla.
> La desviación es deliberada.

## 0. Enfoque técnico en una línea

El token pasa a probar **solo quién llama**; **quién puede qué** se lee de la BD en cada request, en
el mismo punto donde hoy se verifica el token (`api/middleware/auth.py:66-84`), de modo que
`set_tenant_guc`, `RbacService` y los ocho routers existentes **no cambian**.

---

## 1. DDL propuesto

Todo el DDL es a mano: `env.py` tiene `target_metadata = None`, así que autogenerate es inservible.
La cadena es lineal con 7 migraciones y HEAD `a8b9c0d1e2f3`; un test exige single head. Este cambio
agrega **tres** revisiones —S1 (identidad y grants), S3 (`conversations.shared_by_user_id`) y S4
(áreas)— no una por slice. S2 no lleva migración.

### 1.1 S1 — `users`, `role_grants`, `conversations.owner_sub`, rol `mobeats_identity`

```sql
-- users: estado del ciclo de vida + subject del IdP como columna mutable (D9)
ALTER TABLE users
  ADD COLUMN status text NOT NULL DEFAULT 'pending'
      CHECK (status IN ('pending','active','inactive')),
  ADD COLUMN idp_subject text NULL UNIQUE,
  ADD COLUMN activated_at timestamptz NULL,
  ADD COLUMN tokens_valid_from timestamptz NOT NULL DEFAULT now();
```

`idp_subject` es nullable porque un usuario `pending` todavía no tiene subject; el UNIQUE de
Postgres admite múltiples NULL, que es exactamente lo que hace falta, e impide que dos filas
reclamen el mismo subject de Google. `users.email` **ya** es `text NOT NULL UNIQUE` global
(`…a1b2c3d4e5f6:75`) — eso es lo que hace que la búsqueda por email de D6 devuelva una fila o
ninguna, sin ambigüedad de org. `tokens_valid_from` se explica en §5.

```sql
-- role_grants: (usuario, alcance, rol) — D7
CREATE TABLE role_grants (
    id            uuid PRIMARY KEY,
    org_id        uuid NOT NULL REFERENCES orgs(id),
    user_id       uuid NOT NULL,
    scope_type    text NOT NULL CHECK (scope_type IN ('org','collection')),
    collection_id uuid NULL,                 -- = projects.id
    role          text NOT NULL CHECK (role IN
                    ('org_admin','project_manager','analyst','qa','viewer')),
    granted_at    timestamptz NOT NULL DEFAULT now(),
    granted_by    uuid NULL,
    FOREIGN KEY (user_id, org_id)       REFERENCES users(id, org_id),
    FOREIGN KEY (collection_id, org_id) REFERENCES projects(id, org_id),
    FOREIGN KEY (granted_by, org_id)    REFERENCES users(id, org_id),
    CONSTRAINT role_grants_scope_shape CHECK (
        (scope_type = 'org'        AND collection_id IS NULL)
     OR (scope_type = 'collection' AND collection_id IS NOT NULL)
    )
);

-- Unicidad SIN depender de NULLS NOT DISTINCT (PG15+): dos índices parciales.
CREATE UNIQUE INDEX role_grants_org_uq
    ON role_grants (user_id) WHERE scope_type = 'org';
CREATE UNIQUE INDEX role_grants_collection_uq
    ON role_grants (user_id, collection_id) WHERE collection_id IS NOT NULL;

ALTER TABLE role_grants ENABLE ROW LEVEL SECURITY;
ALTER TABLE role_grants FORCE  ROW LEVEL SECURITY;
CREATE POLICY tenant_isolation_role_grants ON role_grants
    FOR ALL
    USING      (org_id = NULLIF(current_setting('app.current_org_id', true), '')::uuid)
    WITH CHECK (org_id = NULLIF(current_setting('app.current_org_id', true), '')::uuid);
GRANT SELECT, INSERT, UPDATE, DELETE ON role_grants TO mobeats_app;
```

Tres decisiones de forma que merecen su razón:

| Punto | Elección | Alternativa rechazada |
|---|---|---|
| Alcance polimórfico | **Una columna nullable por tipo de alcance**, cada una con su FK compuesta `(scope_id, org_id)` | Un `scope_id` genérico sin FK. Rechazado: `…a1b2c3d4e5f6:92-98` construyó las FKs compuestas **a propósito** para que un grant no pueda cruzar orgs; un `scope_id` polimórfico no admite FK y tira esa garantía. |
| Unicidad con NULL | **Dos índices únicos parciales** | `UNIQUE (user_id, scope_type, collection_id)`. Rechazado: en Postgres los NULL son distintos por defecto, así que dos grants de org para el mismo usuario pasarían. `NULLS NOT DISTINCT` existe recién en PG15 y no quiero atar el esquema a una versión que no verifiqué. |
| `NULLIF` en la política | **Se copia textual del patrón existente** | `current_setting(...)::uuid` pelado. Rechazado: sin `NULLIF`, un GUC reseteado a `''` en una conexión pooleada revienta el cast → 500 en vez de 0 filas. El comentario de `…a1b2c3d4e5f6:169-177` documenta el hallazgo real. |

```sql
-- conversations: owner_sub cambia de SIGNIFICADO, no de tipo (D9)
--   Sigue siendo `text NOT NULL CHECK (owner_sub <> '')` y las dos políticas
--   siguen comparando contra app.current_user_sub SIN cast.
```

La columna de procedencia de compartir (D10) va en la migración de **S3**, no acá, porque su
consumidor —el listado y el detalle mostrando "Compartido por {nombre}"— llega con S3:

```sql
ALTER TABLE conversations
  ADD COLUMN shared_by_user_id uuid NULL,
  ADD FOREIGN KEY (shared_by_user_id, org_id) REFERENCES users(id, org_id);
```

`NULL` = "mía, no compartida". No se agrega `copied_from`; la razón está en §7 S3b. Ninguna política
de `conversations` cambia — es el punto entero de D10.

**Se mantiene `text` y no se pasa a `uuid` con FK a `users(id)`.** Razón: la política actual
(`…f7a8b9c0d1e2:107`) compara `owner_sub = NULLIF(current_setting('app.current_user_sub', true), '')`
**sin cast**, y el propio comentario de esa migración (`:37-42`) explica que la ausencia de cast es
lo que hace que no haya nada que reventar. Si `owner_sub` pasara a `uuid`, la política necesitaría
`::uuid` — y el worker de ingesta setea ese mismo GUC en `'worker'`
(`tenant_guc.py:54-60`, `infrastructure/workers/ingest.py:175-182`), que no es un UUID. Hoy es
inerte porque ninguna política de `sources`/`chunks` lee ese GUC, pero es una mina: la primera
política que castee ese GUC y toque una tabla que el worker escribe, revienta. Costo asumido: no hay
integridad referencial sobre el dueño de una conversación. Se registra como deuda.

**Renombre.** `owner_sub` ya no guarda un subject, así que el nombre miente. El spec delta es
inevitable de todos modos (el requirement dice literalmente "the OIDC subject"), y la regla del repo
—"borrar o reemplazar código exige revisar si algún requirement lo nombra normativamente"— aplica.
Se recomienda renombrar a `owner_user_id` y el GUC a `app.current_user_id` en la misma revisión;
si el batch queda ajustado, es lo primero que se difiere, con la mentira anotada en el docstring.

### 1.2 S4 — `areas`

```sql
CREATE TABLE areas (
    id         uuid PRIMARY KEY,
    org_id     uuid NOT NULL REFERENCES orgs(id),
    name       text NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now(),
    UNIQUE (id, org_id),          -- requisito para la FK compuesta de abajo
    UNIQUE (org_id, name)
);
ALTER TABLE areas ENABLE ROW LEVEL SECURITY;
ALTER TABLE areas FORCE  ROW LEVEL SECURITY;
CREATE POLICY tenant_isolation_areas ON areas
    FOR ALL
    USING      (org_id = NULLIF(current_setting('app.current_org_id', true), '')::uuid)
    WITH CHECK (org_id = NULLIF(current_setting('app.current_org_id', true), '')::uuid);
GRANT SELECT, INSERT, UPDATE, DELETE ON areas TO mobeats_app;

ALTER TABLE projects ADD COLUMN area_id uuid NULL,
  ADD FOREIGN KEY (area_id, org_id) REFERENCES areas(id, org_id);
CREATE INDEX projects_area_idx ON projects (org_id, area_id);

ALTER TABLE role_grants ADD COLUMN area_id uuid NULL,
  ADD FOREIGN KEY (area_id, org_id) REFERENCES areas(id, org_id);
ALTER TABLE role_grants DROP CONSTRAINT role_grants_scope_shape;
ALTER TABLE role_grants ADD CONSTRAINT role_grants_scope_shape CHECK (
    (scope_type = 'org'        AND area_id IS NULL     AND collection_id IS NULL)
 OR (scope_type = 'area'       AND area_id IS NOT NULL AND collection_id IS NULL)
 OR (scope_type = 'collection' AND area_id IS NULL     AND collection_id IS NOT NULL));
ALTER TABLE role_grants DROP CONSTRAINT role_grants_scope_type_check;
ALTER TABLE role_grants ADD  CONSTRAINT role_grants_scope_type_check
    CHECK (scope_type IN ('org','area','collection'));
CREATE UNIQUE INDEX role_grants_area_uq
    ON role_grants (user_id, area_id) WHERE area_id IS NOT NULL;
```

**`areas` NO se adelanta a S1**, aunque eso dejaría `role_grants` con forma final y S4 puramente
aplicativo. Razón: el repo tiene el precedente contrario documentado —`app.current_project_ids` se
setea en **cada** request y **ninguna** política lo lee, "es decorativo"
(`tenant_guc.py:47-52`)— y la norma que salió de ahí es no shippear estructura inerte. Dos
migraciones, cada una con algo que la consume.

---

## 2. Regla de resolución de permisos (tres niveles de alcance)

Dado un usuario resuelto y su conjunto de grants:

```
Entrada:  grants = [(scope_type, scope_id, role), ...]   -- de role_grants
          areas  = {area_id: [collection_id, ...]}       -- de projects.area_id (S4)
          all    = [collection_id, ...]                  -- todas las collections del org

Paso 1 — expandir cada grant a (collection_id, role):
    ('org',        NULL,    R) -> {(c, R) for c in all}
    ('area',       area_id, R) -> {(c, R) for c in areas[area_id]}
    ('collection', c,       R) -> {(c, R)}

Paso 2 — resolver colisiones: gana el alcance MÁS ESPECÍFICO.
    collection  >  area  >  org
    Empate dentro del mismo nivel: imposible (los índices únicos parciales de §1.1
    permiten a lo sumo UN grant por (usuario, nivel, alcance)).

Paso 3 — proyectar a Claims:
    claims.project_ids = tuple(collections resueltas)      -- consumido por RbacService:69
    claims.roles        = {collection_id: role}             -- consumido por RbacService:72-73
```

**Específico gana sobre general, no "el más permisivo gana".** Es la elección menos sorprendente
para un admin: si a alguien con `org_admin` global le pongo `viewer` en una collection, esperaba
degradarlo ahí, no que el grant no haga nada. Un `max(permisos)` haría que el grant específico sea
un no-op silencioso — la clase de falla que este repo persigue.

`RbacService` (`application/services/rbac.py:45-80`) **no se toca**: sigue siendo puro, sigue
chequeando membresía contra `claims.project_ids` y rol contra `claims.roles[pid]`. Lo único que
cambia es de dónde salieron esos dos campos.

Los grants de alcance org también habilitan `Action.ADMIN`, que hoy está concedido a `org_admin`
(`application/services/rbac.py:26`) y **lo exige cero endpoints** (verificado: las únicas dos
menciones de `Action.ADMIN` en `src/` son la matriz y un docstring). Es el slot libre que le calza a
los endpoints de gestión de usuarios de S3.

---

## 3. Dónde se resuelve, exactamente

**Punto de inserción: `api/middleware/auth.py:66-84`, `get_current_claims`, entre
`auth.verify_token(token)` y `request.state.claims = claims`.**

Por qué ahí y no en otro lado:

- Ya corre en **cada** request protegido y ya es el único lugar que escribe `request.state.claims`.
- Todo lo de abajo lee de ahí: `_get_claims_from_state` → `get_db_session` → `set_tenant_guc`
  (`api/dependencies/__init__.py:174-230`) y `require(action)` → `RbacService`
  (`api/dependencies/rbac.py:125-188`). Ninguno cambia.
- No inventa una abstracción nueva: hay precedente de construir `Claims` en proceso — el worker de
  ingesta hace `Claims(sub="worker", ..., jti="", exp=0)`
  (`infrastructure/workers/ingest.py:175-182`) y llama `set_tenant_guc` directo.

Hexagonal: el port nuevo `IdentityResolverPort` va en `ports/identity_port.py`, el adaptador en
`infrastructure/persistence/postgres/identity_adapter.py`, y el cableado en el composition root
`api/dependencies/__init__.py`. `auth.py` depende del **port**, nunca del adaptador — respeta la
restricción de import-linter anotada en `api/dependencies/rbac.py:20-22`.

### Diagrama de secuencia — request protegido

```
Cliente        get_current_claims       IdentityResolver          Postgres
  │                    │                        │                     │
  │─ Bearer ID token ─>│                        │                     │
  │                    │─ verify_token ────────────────> JWKS (cache in-memory)
  │                    │   RS256, iss/aud/exp/iat, email_verified      │
  │                    │                        │                     │
  │                    │─ resolve(email, sub, iat) ─────>│             │
  │                    │                        │─ (A) rol mobeats_identity, SIN GUC
  │                    │                        │   SELECT id, org_id, status,
  │                    │                        │     idp_subject, tokens_valid_from
  │                    │                        │     FROM users WHERE email = :email
  │                    │                        │<────────────────────│
  │                    │                        │  no existe → 401
  │                    │                        │  inactive   → 401
  │                    │                        │  iat < tokens_valid_from → 401
  │                    │                        │  idp_subject set y != sub → 401
  │                    │                        │                     │
  │                    │                        │─ (B) rol mobeats_app, GUC de org PUESTO
  │                    │                        │   pending → UPDATE status='active',
  │                    │                        │     idp_subject=:sub, activated_at=now()
  │                    │                        │   SELECT * FROM role_grants WHERE user_id=…
  │                    │                        │   SELECT id, area_id FROM projects
  │                    │                        │<────────────────────│
  │                    │<── Claims(sub=user_id, org_id, project_ids, roles) ─┤
  │                    │                        │                     │
  │                    │ request.state.claims = claims                │
  │                    │                        │                     │
  │             get_db_session → set_tenant_guc(conn, claims)  ── SET LOCAL x3
  │             require(action) → RbacService.authorize(...)   ── 403 o pasa
  │<─ handler ─────────┤                        │                     │
```

**Sobre el orden de dependencias de FastAPI.** `get_db_session` lee `request.state.claims` vía
`_get_claims_from_state`; ese orden ya es del que depende el `set_tenant_guc` de hoy
(`api/dependencies/__init__.py:54-61` lo documenta y lo llama "estructuralmente garantizado"). Este
diseño **no agrega** una dependencia de orden nueva, reusa la existente. Y si un endpoint futuro
declarara la sesión antes de los claims, la consecuencia es la de hoy: GUC sin setear → 0 filas
(fail-safe), **no** una autorización salteada — `require(action)` corre igual.

---

## 4. El rol de lectura pre-GUC — la respuesta

El huevo-y-la-gallina está documentado en el código:
`infra/terraform/modules/cognito/lambda/pretoken.py:18-21` — la RLS es `FORCE`, así que para leer la
fila que te da el `org_id` ya necesitás el `org_id`. Mover la búsqueda al backend resuelve el
"dónde" pero no el "con qué privilegio".

**Respuesta: un cuarto rol de BD, `mobeats_identity`, con SELECT de columnas y una política que solo
matchea cuando el GUC de org está SIN setear.** Es el molde exacto de `mobeats_reconciler`
(`…/versions/20260816_0001_e6f7a8b9c0d1_add_sources_updated_at.py:119-196`).

> **La password NO es un literal (corrección RISK-001, 2026-08-25).** El SQL de abajo se escribió
> con `PASSWORD 'mobeats_identity_dev'` embebido. Eso convirtió un string commiteado en la
> credencial de **producción**, porque `.gitlab/ci/deploy.yml` corre `alembic upgrade head` contra
> el RDS. La migración vigente (`20260824_0002`) lee la password de `IDENTITY_DATABASE_URL` —el
> MISMO DSN con el que se autentica la API, así que no pueden discrepar— y la pasa como bind
> parameter a un GUC transaction-local que el bloque `DO` relee con `format(%L)`; nunca entra al
> texto SQL. Sin fallback: un DSN ausente o sin password aborta la migración.

```sql
DO $$
DECLARE
    -- Seteada justo antes con `set_config(..., :pw, true)`; ver el módulo de la migración.
    pw text := current_setting('mobeats.identity_role_password');
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'mobeats_identity') THEN
        EXECUTE format(
            'CREATE ROLE mobeats_identity LOGIN NOINHERIT '
            || 'NOCREATEROLE NOCREATEDB PASSWORD %L', pw);
    END IF;
    ALTER ROLE mobeats_identity LOGIN NOINHERIT NOCREATEROLE NOCREATEDB;
    IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = current_user AND rolsuper) THEN
        ALTER ROLE mobeats_identity NOSUPERUSER NOBYPASSRLS NOREPLICATION;
    END IF;
END
$$;
GRANT USAGE ON SCHEMA public TO mobeats_identity;
REVOKE CREATE ON SCHEMA public FROM mobeats_identity;

-- SELECT de COLUMNAS, no de tabla. Postgres rechaza cualquier otra columna;
-- no es una convención que el código tenga que recordar.
GRANT SELECT (id, org_id, email, status, idp_subject, tokens_valid_from)
    ON users TO mobeats_identity;

-- La ventana: SOLO cuando el GUC de org está vacío/ausente. Con el GUC puesto
-- esta política no matchea nada y solo queda tenant_isolation_users (que sí
-- aplica a este rol: no tiene clausula TO).
CREATE POLICY identity_lookup_users ON users FOR SELECT
    TO mobeats_identity
    USING (NULLIF(current_setting('app.current_org_id', true), '') IS NULL);
```

Cuatro propiedades que acotan el rol, todas verificables:

1. **Solo SELECT, solo seis columnas.** No ve `display_name`. No puede INSERT, UPDATE ni DELETE en
   ninguna tabla.
2. **Solo `users`.** `role_grants` y `projects` se leen en el paso (B) con `mobeats_app` y el GUC de
   org ya puesto, bajo la RLS existente sin excepción. Esto es lo que reduce el privilegio nuevo al
   mínimo del huevo-y-la-gallina: **una** tabla, **seis** columnas.
3. **Solo con el GUC vacío.** Si alguien reusara este rol dentro de una transacción con tenant
   puesto, la política no aporta nada.
4. **`NOBYPASSRLS`, `NOSUPERUSER`**, re-aserados como los otros dos roles, y solo cuando el
   `current_user` es SUPERUSER real (en RDS el master es `rds_superuser` y no puede; los defaults de
   `CREATE ROLE` ya son seguros). Copiado de `…a1b2c3d4e5f6:114-147`.

**Diferencia con `mobeats_reconciler`: este va `LOGIN` con password.** El reconciler se creó `NOLOGIN`
porque nada lo consumía (`…e6f7a8b9c0d1:124-137`); este está en el camino caliente de cada request.
Sigue el molde de `mobeats_app`: literal de dev en la migración, override desde el Secret
`mobeats-kb-postgres-secret` en K8s. `Settings` gana un `identity_database_url`, tercera URL junto a
`database_url` (owner/Alembic), `app_database_url` (`mobeats_app`) y `reconciler_database_url`
(`api/settings.py:59-75`), y un segundo `AsyncEngine` con el mismo patrón `lru_cache(maxsize=1)` de
`infrastructure/persistence/postgres/session.py:35-49`.

**Alternativas rechazadas:**

| Alternativa | Por qué no |
|---|---|
| Función `SECURITY DEFINER` que devuelve `(user_id, org_id, status)` | **No funciona.** La RLS es `FORCE`, así que las políticas aplican también al **owner** de la tabla (`…a1b2c3d4e5f6:14-15`). Una función definida por el owner seguiría filtrada por `tenant_isolation_users`. Solo andaría con un definer `BYPASSRLS` — exactamente el guard R7 que el repo protege. |
| Política nueva `TO mobeats_app` con la misma condición de GUC vacío | Cero infraestructura nueva, pero abre el `users` completo a `mobeats_app` en la ventana previa al GUC. Hoy la ventana es minúscula, y "hoy es minúscula" es el razonamiento que se rompe con el próximo endpoint. Además D4 dice que multitenancy **no se toca**, y aflojar la política de `users` para el rol de la app **es** tocarla. |
| Cachear el mapa email→(user_id, org_id) en Valkey y saltear la lectura | Reintroduce el problema que este cambio elimina: un estado de usuario cacheado vuelve a hacer que desactivar a alguien tarde. Se descarta por diseño, no por costo. |

---

## 5. Rediseño de la revocación

**Hecho verificado:** los ID tokens de Google **no traen `jti`**. Sus claims son
`iss, azp, aud, sub, at_hash, hd, email, email_verified, iat, exp, nonce`. El backend hoy **exige**
`jti` (`infrastructure/adapters/auth/oidc_adapter.py:66`, y `_build_claims` en `:301-303` es su
único guard) y la revocación en Valkey está keyeada por `jti`
(`…/valkey_blacklist_adapter.py:49-61`, consultada en `oidc_adapter.py:175-176`). Sin rediseño, todo
usuario de Google recibe 401.

| Qué | Antes | Después |
|---|---|---|
| Claim exigido | `jti` en `_REQUIRED_STANDARD_CLAIMS` | se retira de la tupla; `Claims.jti` se llena con `payload.get("jti", "")` y queda como dato de log |
| `require_iat` | `False` (`oidc_adapter.py:149`) | **`True`** — `iat` pasa a ser obligatorio porque §5 lo compara |
| Revocar una persona | imposible | `UPDATE users SET status='inactive'` → **el próximo request es 401**, sin ventana de vida del token |
| Revocar un token concreto | `jti` en Valkey con TTL = `exp - now` | `UPDATE users SET tokens_valid_from = now()` → todo token con `iat < tokens_valid_from` es 401 |
| `BlacklistPort` + `ValkeyBlacklistAdapter` | consultado en cada verificación | **se eliminan**; el `AuthPort.revoke(jti, exp)` (`ports/auth_port.py:36-38`) también |
| Logout | POST que agrega el `jti` a la blacklist | cliente descarta el token; `status`/`tokens_valid_from` es la revocación real |

**`tokens_valid_from` no está en el enunciado y lo agrego a propósito.** Sin él, borrar la blacklist
elimina una capacidad que existía: invalidar **un** token sin desactivar a la persona (token robado
de alguien que sigue trabajando). Con la fila de `users` ya leída en cada request, restaurarla cuesta
una columna y una comparación. Es más barato que la blacklist y no depende de Valkey.

**La propiedad fail-closed se conserva y cambia de sujeto.** Hoy: si Valkey no responde, el
adaptador propaga y da 401 (`valkey_blacklist_adapter.py:83-90`). Después: si Postgres no responde,
la resolución de identidad propaga y da 401. La misma garantía sobre otra dependencia. Un
`try/except` que devuelva "no revocado" sigue prohibido.

**Google, además:** `email_verified === true` es obligatorio (si es `false`, 401 — es lo que hace que
"buscar por email verificado" de D6 signifique algo), y `hd` debe igualar el dominio de Workspace
configurado, como defensa en profundidad para que una cuenta Google ajena no pueda ni intentar el
match. `at_hash` **ya** está desactivado (`oidc_adapter.py:163`) por el mismo motivo que lo estaba
para Cognito, así que Google no rompe ahí. Y `iss`: Google emitió históricamente
`accounts.google.com` y `https://accounts.google.com`; python-jose acepta un `str` **o un iterable**
para `issuer` (verificado en `.venv/…/jose/jwt.py:385-388`), así que aceptar las dos formas es pasar
una tupla.

**Google + PKCE con cliente público → no hace falta client secret.** El secreto solo era necesario
en el modelo de federación, donde Cognito hablaba con Google. `oidc-client-ts` ya tiene PKCE+S256 por
default para `response_type: "code"` y los dos stores en `sessionStorage`
(`apps/frontend/lib/auth/oidc.ts:64-81`) — nada de eso cambia.

**`Claims` NO gana un campo `email`.** El resolver lee el email del payload **ya verificado** antes
de construir `Claims`, así que la resolución no lo necesita; y `/me` devuelve la fila de la BD, así
que la presentación tampoco. Agregar un campo sin consumidor es el error de
`app.current_project_ids`, que se setea en cada request y ninguna política lee ("es decorativo",
`tenant_guc.py:47-52`). Si más adelante hace falta, está en `Claims.raw` (`ports/auth_port.py:24`).

**Deuda de nombre declarada:** `Claims.sub` pasa a contener el id de usuario de la KB, no el subject
del IdP. No se renombra en S1 — lo referencian el guard de sub vacío
(`api/dependencies/rbac.py:178`), `set_tenant_guc` y el worker — y queda anotado.

---

## 6. Área → conjunto de `project_id`

Se resuelve en el **paso 1 de §2**, dentro de la resolución de identidad, con un `SELECT id FROM
projects WHERE org_id = :org AND area_id = :area` bajo el GUC de org ya puesto (RLS normal, rol
`mobeats_app`). El resultado alimenta `claims.project_ids`, que es lo que ya consumen
`RbacService.authorize` (`application/services/rbac.py:69`) y el GUC `app.current_project_ids`.

**Eso cubre autorización y listados a costo cero.** `GET /projects` ya devuelve la lista derivada de
`claims.project_ids` (`api/routers/projects.py:34-49`), así que el selector de collections del
frontend hereda el filtro por área sin tocar nada.

**Lo que NO cubre, y por qué está fuera de alcance:** una sola consulta que barra un área entera.
El retrieval es singular en las dos patas —`lexical_search` construye `{"term": {field: value}}`, un
valor por campo (`…/opensearch_adapter.py:386-387`), y `semantic_search(query_vector, project_id:
str, top_k)` (`ports/retrieval_port.py:64-69`) se invoca con **un** `project_id`
(`rag/nodes/retriever.py:80-92`)— y `_resolve_project_id` (`api/dependencies/rbac.py:49-90`) asume
uno solo. El índice no cuesta nada (`project_id` ya es `keyword`, `…/opensearch_adapter.py:67`: sin
mapping nuevo, sin reindex), pero el código de consulta sí. Cambio aparte.

---

## 7. Orden de los slices

Se conserva la propiedad buscada del orden original —**S1 deja la app andando sin autorización por
claims, que es la precondición de S2**— con dos refinamientos.

### S1 — Autorización desde la BD, identidad sin tocar

Migración de §1.1, rol `mobeats_identity`, resolución de identidad en `get_current_claims`,
`GET /me`, reset de datos. Cognito sigue siendo la identidad, así que **la app funciona en cada
paso**. Es el núcleo riesgoso y valioso.

**Refinamiento 1 — toda la relajación de claims custom entra en S1.** Se retira
`_REQUIRED_CUSTOM_CLAIMS = ("org_id",)` (`oidc_adapter.py:67`, que hoy da 401 si falta) y se dejan de
leer `project_ids`/`roles_json`. Cognito los sigue emitiendo y ahora se ignoran: cero impacto
funcional, y S2 queda reducido a config + revocación. `jti` **se queda** en S1: su retiro está
acoplado al rediseño de la revocación (§5), que es S2.

**Refinamiento 2 — `GET /me` se adelanta de S3 a S1. Esto corrige un hueco real del orden
original.** El frontend depende de los claims custom en tres lugares: el `authStore` rechaza un token
sin `org_id`/`project_ids` (`apps/frontend/stores/authStore.ts:158-171`), el selector se llena desde
`claims.project_ids` (`…/ProjectSelector.tsx:4-10`) y `useCan` lee `claims.roles[projectId]`
(`…/useCan.ts:58-61`). Google no emite ninguno. Con el orden original, **entre S2 y S3 el frontend se
queda sin lista de collections y con todos los permisos en `false`.** Adelantar `/me` a S1 permite
migrar el frontend mientras las dos fuentes (token y BD) coinciden, y convierte S2 en un cambio de
configuración en vez de un cambio de configuración *más* un rescate del frontend.

`GET /me` **no necesita** `require(Action)`: devuelve solo datos del propio llamante, no hay recurso
que autorizar. Usa `Depends(get_current_claims)` a secas, exactamente el molde de `GET /projects`
(`api/routers/projects.py:29-32`), que por lo mismo tampoco está anidado bajo
`/projects/{project_id}` y no toca el test guardián.

### S2 — Google como identidad

Config OIDC (issuer, audience, jwks_uri — los tres ya son settings sin código,
`api/settings.py:37-45`), `jti` retirado, `require_iat: True`, revocación por estado de persona +
`tokens_valid_from`, `BlacklistPort`/`ValkeyBlacklistAdapter` eliminados, `email_verified` y `hd`
exigidos, rebuild del frontend con el issuer/client de Google, reemplazo de `devAutoLogin`, Cognito
retirado (user pool destruido **al final**, es el rollback).

**`NEXT_PUBLIC_*` se inlinean en BUILD TIME.** Cambiar de IdP exige editar
`.gitlab/ci/build.yml:79-81` y rebuildear la imagen — **no** es un bump de values de Helm. Y
`charts/mobeats-kb/templates/frontend-deployment.yaml:44-49` setea las mismas variables como env de
runtime, donde son **inertes**: dos fuentes de verdad, una muerta. S2 borra la mitad muerta o le pone
un comentario que diga que no hace nada; dejarla es garantizar que alguien la edite creyendo que
sirve.

**`devAutoLogin`** usa un password grant con credenciales en el bundle
(`apps/frontend/lib/auth/oidc.ts:171-183`) contra `${issuer}/protocol/openid-connect/token`
(`:152`), una ruta **de Keycloak**. Google no soporta ese grant. Reemplazo: `devAutoLogin` queda
gateado a Keycloak local (ya está en el chart) y en AWS dev se usa el login interactivo de Google.
No hay pérdida: en AWS dev `NEXT_PUBLIC_DEV_AUTOLOGIN` está OFF por default.

**La pantalla de login.** Con Google directo no hay formulario de credenciales: el consentimiento lo
pone Google. Lo que hace falta es una pantalla propia mínima —marca Tekiio y un botón "Continuar con
Google"— y **ya está construida**: `apps/frontend/app/(auth)/login/page.tsx` tiene el `h1` de marca
(`:93`), el botón que dispara `login()` → `signinRedirect()` con PKCE (`:102-107`) y el banner de
error tipado (`:28-32`, `:94-101`). No es una pantalla nueva ni la migración de los 5 frames de la
sección `login` del ledger (excluidos: fueron diseñados para el formulario que ya no existe).

Lo que S2 cambia ahí es **copy y semántica de errores**, no estructura:

| Clave | Dice hoy | Por qué cambia |
|---|---|---|
| `loginWith` (`messages/es.json:15`, `en.json:15`) | "Iniciar sesión con Keycloak" | El IdP es Google. |
| `errorNoAccess` (`es.json:19`, `en.json:19`) | "…que te asigne una organización y un proyecto" | Después de S1 es **falso**: el admin crea una fila de usuario y le da un rol; la organización no se asigna (D4, hay una sola). El nuevo texto debe cubrir los tres denegados de D6: no existe, `inactive`, o `email_verified: false`. |

Cuidado con el mecanismo: `ERROR_MESSAGE_KEY` es `Record<LoginErrorCode, string>`, así que un código
nuevo sin entrada **rompe el build** (`login/page.tsx:28-32`), pero —lo dice el propio docstring en
`:20-27`— nada ata esos valores a claves reales de `messages/*.json`: agregar una entrada y olvidar
la traducción degrada en runtime, next-intl renderiza la clave cruda. **Revisar los dos locales a
mano.**

### S3 — Endpoints de usuarios + pantalla de Usuarios

CRUD de usuarios y grants con `Action.ADMIN`, más el cableado de la pantalla, que ya tiene los
modales de crear/editar/desactivar construidos y la pastilla Activo/Inactivo/Pendiente dibujada
(`apps/frontend/types/users.ts:46-56` — los tres estados coinciden exactamente con el CHECK de
`users.status` de §1.1, que no es casualidad: se eligió para que coincidan).

**Colisión con el test guardián, y su resolución.** `tests/unit/test_require_dependency.py:512-584`
falla si un endpoint protegido por `require(Action)` no exige `project_id` (path o campo requerido
del body). `/users` es de alcance org. Las tres salidas:

| Salida | Veredicto |
|---|---|
| Anidar `/projects/{project_id}/users` | Absurdo: los usuarios son del org. |
| No usar `require()` en `/users` | **Bypass silencioso.** El guardián solo detecta `require.<locals>._dep` (`:543-548`), así que un endpoint admin sin `require` pasa sin que nadie lo note. Inaceptable. |
| **Generalizar el guardián** | Elegida. |

El invariante real del guardián es "ningún endpoint protegido llega a su handler sin una decisión de
autorización"; hoy está expresado por el proxy "`project_id` presente" porque `require` **falla
abierto** cuando `project_id` resuelve a `None` (`api/dependencies/rbac.py:185-188` devuelve los
claims sin autorizar — y el comentario del propio test, `:497-508`, dice que la dependency *debería*
ser fail-closed incondicional). Entonces S3:

1. Cierra la rama: `project_id is None` en `require()` → `ForbiddenError`. El guardián ya garantiza
   que hoy es inalcanzable, así que no cambia el comportamiento de ningún endpoint existente.
2. Agrega `require_org(action)`, que autoriza contra el grant de alcance org y nunca mira
   `project_id`.
3. Reescribe el guardián al invariante real: todo endpoint protegido tiene `require` **o**
   `require_org`; los que tienen `require` siguen debiendo exigir `project_id`. El piso de sanidad
   `>= 4` (`:572-576`) se sube.

Modificar un guard obliga a revisar el requirement que lo nombra normativamente (regla del repo).

#### S3b — los 9 puntos de "compartir"

Se agrupan en S3 porque comparten la necesidad de endpoint con el CRUD de usuarios. Lo que S3 debe
construir del lado del backend son **dos** superficies distintas, y confundirlas es un agujero:

| Endpoint | Autorización | Devuelve |
|---|---|---|
| `GET /users` (gestión) | `require_org(Action.ADMIN)` | fila completa + grants + estado |
| `GET /users/directory` (destinatarios, F.31) | **solo autenticado** (`Depends(get_current_claims)`) | `{id, display_name, email}` de los usuarios `status='active'`, y **nada más** |

**El directorio no puede pedir `ADMIN`.** Un `viewer` tiene que poder elegir a quién le comparte un
chat; si el selector exige admin, solo los admins comparten y el flujo no existe. Y el directorio no
puede ser `GET /users`: eso le mostraría a cualquier `viewer` los roles y el estado de todos.
Endpoints separados, no un parámetro en el mismo — un `?purpose=recipients` que cambia el nivel de
autorización es la clase de rama que alguien elimina en un refactor. Usa el molde de `GET /projects`
(`api/routers/projects.py:29-32`): autenticado, sin `require()`, no anidado bajo `project_id`, así
que tampoco toca el test guardián.

**Lo que expone:** el directorio de empleados (nombre + mail) a todo miembro activo del org. En un
Google Workspace corporativo eso ya es público vía autocompletado de Gmail, así que no es exposición
nueva. Se declara igual, porque "no es nuevo" es un argumento y no una ausencia de decisión.

**El toast (F.28) es construcción, no reuso.** No existe ningún primitivo: `Toast`, `Snackbar` y
`Notification` no aparecen en `apps/frontend/components/**` (verificado por glob). Lo único parecido
es el bloque inline de `ChatPanel.tsx:513-521`, que su propio docstring llama "toast" (`:14`) sin
serlo — no se auto-descarta, no apila, no usa portal. El primitivo nuevo va como átomo/molécula con
`role="status"` para el caso de éxito (no `role="alert"`: compartir bien no es un error), y hay que
respetar la regla de precedencia de "a lo sumo un `role="status"` a la vez" que ya rige en
`ChatPanel` (`:10-12`).

**F.30 es solo el ítem "Compartir".** El menú chevron de conversación ya fue construido
sustancialmente por F.25 con "Renombrar" + "Eliminar". El ledger registra la corrección mayor
(`figma-migration-ledger.json:151`): el frame estaba mal etiquetado como "Opciones proyecto" —el
mismo nombre de componente carga al menos tres menús distintos en ese archivo— y el diseño real
muestra "Renombrar" + "Compartir". "Eliminar" se queda (el usuario pidió hard delete, el endpoint
existe con autorización y tests); lo que falta es agregar "Compartir".

#### El mecanismo de compartir (D10) — copia, no acceso compartido

`conversations` es la única capability aislada **por persona**: su política compara `owner_sub`
contra `app.current_user_sub` (`…f7a8b9c0d1e2:107`) y `conversation_messages` hereda el aislamiento
por una FK de tres columnas (`:165-166`). Un destinatario que no es el dueño obtiene **0 filas**,
fail-closed por diseño. De ahí la decisión:

> **Nomenclatura en esta sección** (aclaración 2026-08-25, READ-011): el párrafo de arriba y la
> tabla de abajo citan `owner_sub`/`app.current_user_sub` porque son los nombres de la revisión
> `f7a8b9c0d1e2` que se estaba analizando al decidir. **Este mismo cambio los renombró** a
> `owner_user_id`/`app.current_user_id` (`b9c0d1e2f3a4`, §1.1). Nada del razonamiento depende del
> nombre; el resto de la sección usa el vigente.

| Semántica | Costo | Veredicto |
|---|---|---|
| Acceso compartido: tabla `conversation_shares` + política `owner_sub = GUC OR EXISTS (SELECT 1 FROM conversation_shares …)` en **las dos** tablas | migración con cambio de política sobre el aislamiento por persona; un `EXISTS` en subconsulta en **cada** query de conversación, incluido el listado del sidebar | **Rechazada** |
| **Copia/snapshot**: `INSERT` con `owner_sub` = el destinatario | cero cambios de política, **pero dos fases de GUC dentro de una transacción** — ver la corrección de abajo | **Elegida (D10)** |

> **CORRECCIÓN (durante apply de S3-B, 2026-08-24).** La columna de costo de arriba decía
> simplemente "cero cambios de política". Es cierto —ninguna política se tocó— pero estaba
> incompleta de una forma que hacía imposible el mecanismo que este documento prescribía más
> abajo. La política real (`b9c0d1e2f3a4`) usa el **mismo** predicado de dos ejes en `USING` y en
> `WITH CHECK`:
>
> ```
> (org_id = NULLIF(current_setting('app.current_org_id', true), '')::uuid
>  AND owner_user_id = NULLIF(current_setting('app.current_user_id', true), ''))
> ```
>
> `WITH CHECK` rige el INSERT, así que insertar una fila cuya dueña es el destinatario mientras el
> GUC tiene a quien comparte falla con 42501. Y un `INSERT … SELECT` único tendría que **leer** las
> filas de quien comparte y **escribir** filas del destinatario: una sola sentencia no puede
> satisfacer las dos mitades del predicado. Verificado en el apply — tras cambiar el GUC al
> destinatario, un `SELECT` contra las filas de origen devuelve **cero filas**.
>
> **Cómo se resolvió:** una transacción, dos fases. Primero se leen la conversación y sus turnos a
> memoria bajo el GUC de quien comparte (lectura ordinaria de datos propios); después, dentro de la
> misma transacción, se re-emite `set_config('app.current_user_id', <destinatario>, true)` —es
> transaction-local, gana el último valor y se revierte en el COMMIT— y recién ahí se insertan las
> filas nuevas. `turn_index` viaja verbatim en los VALUES.
>
> **Lo que se rechazó y por qué:** una política permisiva de INSERT del tipo
> `WITH CHECK (org_id = GUC_org AND shared_by_user_id = GUC_user)` habría hecho funcionar el
> `INSERT … SELECT` literal. Se descartó porque las políticas permisivas se combinan con **OR**:
> ensancharía la superficie de RLS de forma permanente a "cualquier autenticado puede insertar filas
> en la lista de conversaciones de otra persona", a nivel base de datos y para todo camino de código
> futuro, no solo para este endpoint.

**El aislamiento se mantiene por construcción.** La copia es del destinatario, así que su propia
política se la muestra sin excepciones. No hay rama nueva en ninguna política, y por lo tanto no hay
forma de que un bug en el flujo de compartir exponga una conversación ajena: si el `owner_user_id`
de la copia no es el del destinatario, el destinatario **no la ve** — la falla es no-ver, no
ver-de-más.

**Qué se copia, exactamente.** `conversations` tiene `(id, org_id, project_id, owner_user_id,
title, created_at, updated_at)` y `conversation_messages` tiene `(id, org_id, owner_user_id,
conversation_id, turn_index, question, answer, confidence, retrieval_agreement, sources, usage,
created_at)` (`…f7a8b9c0d1e2:123-133`, `:151-168` — esa revisión las creó como `owner_sub`; este
mismo cambio las renombró a `owner_user_id` en `b9c0d1e2f3a4`, y de acá en adelante este documento
usa el nombre vigente).

| Campo | En la copia |
|---|---|
| `id` (conversación y cada turno) | uuid **nuevo** |
| `org_id`, `project_id` | iguales |
| `owner_user_id` | **el destinatario** (padre e hijos; la FK de tres columnas lo exige coherente) |
| `title` | **verbatim** (ver abajo) |
| `turn_index` | **preservado tal cual**, en los `VALUES` del `INSERT` (NO `INSERT … SELECT` — imposible bajo la RLS vigente, ver §3 más abajo) |
| `question`, `answer`, `confidence`, `retrieval_agreement`, `sources`, `usage` | verbatim, incluido `answer IS NULL` de un turno que falló |
| `created_at`, `updated_at` | **no se nombran**: los pone la BD (DEFAULT + trigger) |

**Se copian los turnos existentes al momento de compartir**, y nada más: es lo que hace que sea una
foto. Un turno que el dueño agregue un segundo después no está en la copia y nunca va a estar.

Tres detalles que parecen menores y no lo son:

1. **`turn_index` se preserva; NO se reusa el `INSERT` normal.** El insert de un turno calcula
   `COALESCE(MAX(m.turn_index) + 1, 0)` (`…/conversation_repository.py:183`). Reusarlo para la copia
   renumeraría los turnos de a uno; la copia preserva el índice verbatim, que ya es contiguo base 0
   y satisface `UNIQUE (conversation_id, turn_index)`.

   **Corrección (apply de S3-B):** esta línea decía "la copia va por `INSERT … SELECT` preservando
   el índice". Esa sentencia es imposible bajo la RLS vigente — ver la corrección de la tabla de
   decisión de arriba. El requisito de R12 es que **`turn_index` se preserve** para que la
   paginación por cursor (`turn_index < :before`) siga devolviendo las ventanas correctas;
   `INSERT … SELECT` era el medio propuesto, nunca el requisito. La copia lo lleva verbatim en los
   VALUES y R12 queda cumplido igual. El test siembra los turnos en índices **no contiguos**
   (0, 3, 7) a propósito: con un sembrado contiguo, la implementación correcta y la que renumera
   coincidirían por casualidad y la aserción no discriminaría.
2. **`created_at`/`updated_at` no se nombran, y el detalle no se rompe por eso.** El writer existente
   los deja a la BD deliberadamente (`…/conversation_repository.py:141`), así que todos los turnos
   de la copia comparten timestamp. Verificado que es inocuo: la paginación del detalle es un
   **cursor entero sobre `turn_index`** (`before … turn_index < :before`, `ORDER BY turn_index DESC`,
   `…/conversation_repository.py:260-269`), no sobre `created_at`. Con `created_at` como cursor esto
   habría sido un bug de paginación silencioso.
3. **El título va verbatim, sin prefijo tipo "Compartido: ".** No es preferencia estética:
   `RenameConversationRequest.title` tiene `max_length=CONVERSATION_TITLE_MAX_LEN`
   (`api/schemas/conversations.py:153`), constante de **un solo dueño**
   (`application/services/conversation_title.py`), y el docstring de ese campo prohíbe por escrito
   ensanchar el límite para absorber un título más largo (`:143-150`) — es exactamente el defecto C2
   que ya se pagó, cuando `derive_title` devolvía `MAX + 1` y el endpoint contestaba 422 sobre un
   valor que el propio servidor había persistido. Un prefijo haría fallar el compartir de cualquier
   conversación con título cerca del límite. El "compartido por" es asunto de la UI, no del título.

**Procedencia: `shared_by_user_id` sí, `copied_from` no.** Es una división deliberada:

- **`shared_by_user_id uuid NULL`, con `FOREIGN KEY (shared_by_user_id, org_id) REFERENCES
  users(id, org_id)`** — se agrega. `NULL` significa "mía, no compartida". **NO tiene lector: se
  escribe y nadie la lee** (corregido 2026-08-25, READ-004). No figura en ningún response model
  —`api/schemas/conversations.py` la excluye por nombre, junto a `owner_user_id`/`org_id`— y el
  frontend no la referencia en ningún lado. Lo que aporta hoy es **procedencia para auditoría**,
  legible sólo por SQL directo.

  Este párrafo decía, en presente, que "el listado y el detalle lo devuelven y la UI muestra
  'Compartido por {nombre}'". Nunca fue cierto. La necesidad que describe sí es real —sin eso una
  copia aparece en la lista del destinatario indistinguible de una propia: una conversación que
  nunca tuvo, con un título que no escribió, cuyo primer turno es una pregunta que no hizo— pero es
  **deuda declarada**, no comportamiento embarcado. Está anotada en `tasks.md` (§"Deuda abierta de
  S3b"), con lo que costaría cablearla: dos response models, el join a `users` y la UI. Cablearla
  acá habría sido una rodaja nueva, no una corrección.
- **`copied_from` (el id de la conversación original) — se rechaza.** Apuntaría a la fila privada del
  dueño, que la RLS le prohíbe leer **al único que tiene la columna**. Un id permanentemente
  ilegible para su portador es precisamente la columna decorativa que este repo persigue
  (`app.current_project_ids`, `tenant_guc.py:47-52`). Si algún día hace falta auditoría de
  compartidos, va como tabla de eventos propia, no como puntero inútil.

**El destinatario tiene que tener acceso a la collection — y esto es una comprobación de
autorización, no una validación de forma.** La FK `(project_id, org_id)` se satisface con cualquier
proyecto del org, así que sin este chequeo compartir sería un **vector de escalada**: le paso a
alguien una conversación sobre una collection que su grant no incluye y le filtro contenido de la KB
que no puede consultar. El endpoint MUST verificar que el `project_id` esté en el conjunto efectivo
de collections del destinatario (§2), y rechazar si no. Test negativo obligatorio.

**Consecuencias funcionales, escritas para que nadie las descubra después.** La copia es del
destinatario desde que existe, así que puede renombrarla, borrarla y **continuarla**: un `POST /query`
con ese `conversation_id` agrega el turno siguiente **a su copia** y no toca el original. No "arranca
una conversación nueva" — sigue la suya, que ya era independiente.

**Las variantes de navbar (F.32/F.34/F.35)** están marcadas `defer_to_consumer: true`. Si la pantalla
de Usuarios o el modal de compartir consume una, se construye ahí y se anota en el ledger. Si
ninguna la consume, quedan pendientes. **No se construyen especulativamente** — el propio ledger
cita el precedente que este repo ya pagó (`SourceCitation`, `:171`).

### S4 — Áreas

Migración de §1.2, alcance `area` en la resolución de §2, gestión de áreas en la pantalla.
**Área no es un rol.** El Figma pedía siete nombres de rol inexistentes y dos de ellos ("Líder de
área Loc", "Líder de área Producto") nombran área como si fuera un rol; el implementador se negó y lo
dejó escrito (`apps/frontend/types/users.ts:18-26`). Un "líder de área" es
`(usuario, alcance=área, rol=org_admin)`, no un rol nuevo.

**Va último a propósito**, aunque sea lo más visible del pedido: es el único slice que no habilita
nada de los otros tres, y el que menos duele si el presupuesto se corta.

### El bootstrap del primer admin — pregunta abierta

D6 dice que un admin crea usuarios. **Nadie crea al primer admin**, y no hay script de seed en el
repo (verificado: ningún `INSERT INTO users` fuera de fixtures de test). S1 necesita una decisión:
migración de datos con un email de admin parametrizado por variable de entorno, o un comando de CLI
puntual y auditable. Recomendación: **comando de CLI**, por el mismo argumento con que
`…e6f7a8b9c0d1:124-137` dejó `mobeats_reconciler` en `NOLOGIN` — un paso deliberado y auditable en
vez de implícito en una migración. Se registra como pregunta abierta, no se decide acá.

---

## 8. RIESGOS

| # | Riesgo | Modo de falla | Mitigación |
|---|---|---|---|
| **R1** | El ID token de Cognito no trae `email` para algún usuario de dev | S1 rompería el login **de todos**: la búsqueda de D6 es por email. Falla en el paso (A), 401 uniforme, sin pista en la respuesta (el 401 es genérico a propósito, `oidc_adapter.py:34-36`). | **Bajado de gate bloqueante a verificación de rutina.** El app client pide `allowed_oauth_scopes = ["openid", "email", "profile"]` (`infra/terraform/modules/cognito/main.tf:133`) y el pool tiene `username_attributes = ["email"]` + `auto_verified_attributes = ["email"]` (`:25-26`): el email **es** el username y está auto-verificado, así que `email` y `email_verified` están garantizados por configuración, no por suerte. Decodificar un token real sigue siendo confirmación barata; ya no bloquea el arranque de S1. |
| **R2** | Dos requests concurrentes del mismo usuario `pending` activan la fila a la vez | Doble `UPDATE`; si el segundo lee `idp_subject` ya seteado y compara contra el mismo `sub`, pasa. Riesgo real: dos `sub` **distintos** (dos cuentas Google con el mismo email — imposible en un Workspace) o un `UNIQUE` violation en `idp_subject` → 500 en vez de 401. | `UPDATE users SET idp_subject=:sub, status='active' WHERE id=:id AND status='pending' RETURNING id`, y si devuelve 0 filas re-leer y evaluar el estado. El `UPDATE … WHERE` condicional hace la activación idempotente sin lock explícito. Test de integración concurrente. |
| **R3** | El rol `mobeats_identity` queda sin `LOGIN` o sin password en AWS dev | Cada request protegido revienta al abrir la conexión del paso (A) → **401 total**, la app entera caída con el mismo síntoma que un token inválido. Es exactamente el estado en que `mobeats_reconciler` vive hoy (creado `NOLOGIN`, `reconciler_database_url` vacío), pero ahí es inerte y acá es fatal. | El health check de startup abre una conexión de identidad y falla ruidosamente si no puede; `identity_database_url` vacío es un error de arranque, **no** un default silencioso (a diferencia de `reconciler_database_url`, `api/settings.py:75`). Documentar el `ALTER ROLE … LOGIN PASSWORD` en el runbook de deploy de S1. |
| **R4** | Se olvida `GRANT SELECT` de alguna columna, o la política `identity_lookup_users` no se crea | Postgres rechaza la columna → error de SQL → 401 en cada request. Falla **cerrado y ruidoso**, que es el modo bueno. El modo malo es el inverso: crear la política **sin** cláusula `TO`, con lo cual aplicaría a `mobeats_app` y abriría `users` entero en la ventana pre-GUC. | Test de integración negativo: conectado como `mobeats_identity` **con** el GUC de org puesto, el `SELECT` sobre `users` devuelve 0 filas; y conectado como `mobeats_app` sin GUC, también 0. Ambos en la misma migración que crea la política, como hizo `…f7a8b9c0d1e2` con su policy. |
| **R5** | La forma de `iss` de Google no matchea el `oidc_issuer` configurado | 401 en cada login con `token validation failed` en el log y nada en la respuesta. Google usó históricamente `accounts.google.com` y `https://accounts.google.com`. | Aceptar las dos formas: python-jose admite un iterable en `issuer` (verificado, `.venv/…/jose/jwt.py:385-388`). Test unitario con un token de cada forma. |
| **R6** | Latencia: dos transacciones cortas extra por request antes del handler | No hay caída, hay p95 más alto en **todos** los endpoints protegidos. Invisible sin medición, y "invisible" es cómo se instala. | Medir p95 de `/query` y `/projects` antes y después de S1, mismo instrumento (la nota de memoria sobre comparar solo mediciones del mismo instrumento aplica). Cache **fuera de alcance** hasta tener el número: un cache de estado de usuario reintroduce la latencia de revocación que este cambio elimina, así que si hace falta, va con TTL de segundos y se declara. **⚠ SIN EVIDENCIA al cerrar S1** — ver abajo. |

### R6 — estado de la mitigación al cerrar S1: **no medida** (RESI-002)

La mitigación de R6 **no se ejecutó**. S1 se embarca con las dos transacciones extra por request
que el riesgo describe y **sin ninguna medición de p95, ni antes ni después**. No hay número que
citar y no se inventa uno: el riesgo no está mitigado, está **sin observar**, que es exactamente el
modo de falla que la columna del medio nombra ("invisible sin medición, y 'invisible' es cómo se
instala").

Consecuencia práctica: la decisión de "cache fuera de alcance hasta tener el número" sigue en pie
por defecto, pero sin el número no es una decisión informada — es la ausencia de una. La deuda
queda registrada con su instrumento y su baseline en `tasks.md` § "Deuda abierta de S1 — medición
de latencia de R6 (RESI-002)". El baseline "antes" solo es reproducible volviendo al commit previo
a `3e2c830`, así que el costo de medir sube con cada slice que se apile encima.
| **R7** | El vocabulario de roles queda desincronizado entre sus cuatro copias | El CHECK de la BD acepta un rol que el frontend no sabe renderizar (o al revés): `useCan` devuelve `false` para un rol válido y el usuario ve una UI sin permisos que la BD sí le dio. Silencioso. | Este cambio **no agrega ni saca roles** (D5), así que las cuatro copias no se tocan. Si S3 o S4 necesitara tocarlas: `domain/value_objects/enums.py:28-33`, el CHECK de `…a1b2c3d4e5f6:50`, `apps/frontend/types/users.ts:27` y `apps/frontend/lib/auth/useCan.ts:30-35` — y una es una migración. |
| **R8** | Terraform hace `-/+ replace` del user pool en S2 en vez de `~ update in-place` | Destruye y recrea el pool: todos los usuarios de dev se pierden. La advertencia está repetida **dos veces** en el código por algo. | **PARAR** ante cualquier `-/+ replace` sobre el pool. El pool no se toca durante S2 salvo para destruirlo al final, y su destrucción es un `apply` separado y explícito, después de una semana verde. |
| **R9** | Un requirement nombra normativamente algo que este cambio borra | El typecheck atrapa el import colgado; **nada** atrapa el MUST colgado. Van cuatro casos en este repo. | Candidatos conocidos: `owner_sub` como "the OIDC subject", `jti` como claim requerido (nombrado en `tests/integration/test_auth_e2e.py:776`), la blacklist de Valkey (ADR-002), el test guardián de `project_id`, el PRD §3.2 `:116-118` (Cognito y claims). Cada uno necesita spec delta; se enumeran en la fase de spec, no acá. |
| **R10** | `GET /users/directory` se implementa como un parámetro de `GET /users` en vez de un endpoint aparte | Un `viewer` que llama `GET /users` sin el parámetro (o con el parámetro que un refactor eliminó) recibe **roles y estado de todos los usuarios**. Falla abierto y silencioso: un 200 con más datos de los debidos no se nota. | Endpoints separados con dependencias de autorización distintas (§7 S3b). Test de integración: un token de `viewer` contra `GET /users` da 403; contra `GET /users/directory` da 200 y el payload **no** contiene `role`, `status` ni `idp_subject` (aserción sobre las claves ausentes, no solo sobre las presentes). |
| **R11** | Compartir a alguien que no tiene acceso a la collection | **Escalada de privilegio.** La FK `(project_id, org_id)` se satisface con cualquier proyecto del org, así que la copia se crea sin chistar y el destinatario lee contenido de una collection que su grant no incluye. Falla **abierto y silencioso**: un 201 correcto que filtra conocimiento. | El endpoint MUST verificar que `project_id` esté en el conjunto efectivo del destinatario (§2) antes del `INSERT`. Test negativo obligatorio + mutación (es una frontera de seguridad). Es la comprobación que la RLS **no** puede hacer por nosotros: la política del destinatario valida quién es dueño de la fila, no si merecía la fila. |
| **R12** | El `INSERT … SELECT` de la copia reusa el cálculo `COALESCE(MAX(turn_index) + 1, 0)` del writer normal | Los turnos se renumeran de a uno: la copia queda con un solo turno, o con índices corridos, y la paginación por cursor (`turn_index < :before`) devuelve ventanas equivocadas. Silencioso: no hay error, hay una conversación mal armada. | `turn_index` se preserva verbatim (§7 S3b). Test: copiar una conversación de N turnos y aserción sobre la **secuencia** de `turn_index`, no solo sobre el conteo. |
| **R13** | `owner_sub` queda `text` sin FK a `users(id)` | Una conversación puede quedar apuntando a un id de usuario que ya no existe. No revienta nada (la RLS filtra por igualdad de texto), pero el listado de un usuario borrado devuelve 0 filas en vez de un error, y las filas quedan huérfanas para siempre. | Deuda aceptada y documentada (§1.1). Alternativa (uuid + FK + cast `::uuid` en la política) requiere darle al worker de ingesta una identidad UUID real en vez del sentinela `'worker'` — blast radius mayor que el que este cambio necesita. |

---

## 9. Threat Matrix

**N/A** — este cambio no toca routing dinámico, comandos de shell, subprocesos, automatización de
VCS/PR, ni clasificación de archivos ejecutables. La superficie de riesgo es auth/RLS/permisos, que
está cubierta por las políticas de §1, el rol acotado de §4 y los riesgos R3/R4/R7 de §8.

## 10. Estrategia de testing

| Capa | Qué se prueba | Cómo |
|---|---|---|
| Unit | Regla de resolución de §2 con los tres alcances, colisión específico-gana, expansión de área | Función pura sobre grants sintéticos, sin BD |
| Unit | `_build_claims` sin `jti`, con `email_verified: false`, con `hd` ajeno, con las dos formas de `iss` | Payloads armados a mano contra `OIDCAuthAdapter` |
| Unit | `require()` fail-closed con `project_id is None`; guardián generalizado | Extensión de `tests/unit/test_require_dependency.py` |
| Integración | `mobeats_identity` no ve nada con el GUC puesto; `mobeats_app` no ve nada sin GUC; la política existe | testcontainers, migración aplicada, **Docker arriba antes de la fase** |
| Integración | Los cuatro caminos de D6 (no existe / pending / active / inactive) y la activación concurrente (R2) | testcontainers, dos sesiones |
| Integración | `tokens_valid_from` invalida un token con `iat` anterior | testcontainers |
| Integración | `GET /users` con token de `viewer` → 403; `GET /users/directory` → 200 **sin** `role`/`status`/`idp_subject` en el payload (aserción sobre claves **ausentes**) | testcontainers (R10) |
| Integración | Compartir: la copia pertenece al destinatario y el **dueño original no la ve**; la secuencia de `turn_index` se preserva en una conversación de N turnos; un turno con `answer IS NULL` se copia como tal; el original no se modifica | testcontainers, dos identidades (R12) |
| Integración | Compartir a un destinatario **sin** la collection en su conjunto efectivo → rechazo, y **cero** filas insertadas | testcontainers (R11 — frontera de seguridad) |
| Unit (frontend) | El toast nuevo respeta "a lo sumo un `role="status"`" y no se monta como `role="alert"` | Vitest + Testing Library |
| Mutación | **Obligatoria** en la resolución de permisos de §2, en el gate de estado de D6, en la política `identity_lookup_users`, en la autorización de `GET /users/directory` y en el chequeo de acceso del destinatario al compartir (R11) — son guards y fronteras de seguridad | Mutar, correr el set dirigido, revertir con `cp` desde backup (**nunca** `git checkout --`) |

El set dirigido de cada batch de apply **debe** incluir los guards transversales (`token-ledger`,
`text-field`, contraste, `no-light-mode`) más `tests/unit/test_require_dependency.py`. Suite completa
una vez por cambio, en la fase de gates, con `KB_REQUIRE_INTEGRATION=1`.

## 11. Preguntas abiertas

- [ ] **Bootstrap del primer admin** (§7). Recomendación: comando de CLI. Requiere decisión antes de
      cerrar S1.
- [ ] **`owner_sub` → `owner_user_id` y `app.current_user_sub` → `app.current_user_id`**: ¿entra en
      S1 o se difiere? Recomendación: entra, el spec delta es inevitable igual (§1.1).
- [ ] **Dominio de Workspace para el check de `hd`**: valor exacto a configurar (§5).
- [ ] **`role_grants.granted_by`**: ¿nullable para el admin bootstrapeado, o se apunta a sí mismo?
- [x] **¿Qué significa "compartir un chat"?** ~~Bloqueante~~ **Resuelto: copia/snapshot (D10).**
      Mecanismo en §7 S3b; F.26/F.27/F.28/F.30/F.31 quedan ejecutables.
- [ ] **¿Quién manda el mail de invitación de D6 después de S2?** Hoy la plantilla vive en el user
      pool de Cognito (`infra/terraform/modules/cognito/main.tf:52-53`, asunto "RAG Tekiio - Nuevo
      usuario"), y **con Cognito retirado desaparece**. Google Workspace no invita a una app de
      terceros. Opciones: SES desde el backend al crear el usuario, o —lo más barato— **ninguna**:
      el admin avisa por fuera y el usuario simplemente entra con Google. D6 funciona igual sin el
      mail; el estado `pending` no lo necesita. Requiere decisión en S2 o S3, y si la respuesta es
      SES entra alcance nuevo (plantilla, dominio verificado, IAM).
- [ ] **¿Entra `projects.status` en la migración de S1?** Desbloquearía F.29 (tooltip de "proyecto
      bloqueado", 1 pt), que hoy está trabado porque `Project` no tiene estado y `GET /projects`
      devuelve solo `id` + `name` (`api/routers/projects.py:18-20`). Sería una columna más en una
      migración que ya se está escribiendo. **Fuera de alcance salvo pedido explícito** — no se
      asume.
