# Autenticación, Autorización y Acceso — Mobeats KB (AWS, dev)

| Campo | Valor |
|-------|-------|
| Versión | 2.0.0 |
| Fecha | 2026-09-02 |
| Entorno | dev (cuenta `828876761290`, `us-east-1`) |
| IdP | **Google Workspace** (`accounts.google.com`) — dominios `tekiio.com.ar` / `tekiio.com` / `tekiio.com.uy`. Reemplaza a Cognito (ver [ADR-038](../adr/ADR-038-google-idp-and-revocation-by-user-status.md), que supersede ADR-002). Keycloak sigue siendo el IdP de **local**, sin cambios — ver `docs/setup/local-run-backend.md` / `local-k8s-demo-frontend.md`. |

Modelo de identidad y permisos del RAG en AWS: cómo se autentica un usuario, cómo se
autoriza cada acción, y cómo dar de alta / cambiar el rol de la gente de Tekiio.

---

## 1. Modelo de auth (de punta a punta)

```
Usuario → Google (OIDC + PKCE, Google Sign-In)
        → backend intercambia el code y valida el ID token de Google (iss/aud/hd)
        → backend resuelve identidad contra Postgres (users + role_grants, 2 pasos)
        → backend emite SU PROPIO session token (RS256) — POST /auth/session
        → el frontend usa ESE token en cada request; el api ya NO revalida contra Google
        → 2 capas de control, resueltas EN CADA REQUEST contra la base:
             • RLS  (Postgres FORCE ROW LEVEL SECURITY, por org_id) → aislamiento de datos
             • RBAC (RbacService, por rol en el project)            → permiso de la acción
```

- **Login**: el frontend hace OIDC Authorization Code + PKCE contra **Google** (Google
  Sign-In). Google no expone hosted UI propio ni `end_session_endpoint` (RP-Initiated
  Logout). El logout (`lib/auth/oidc.ts::logout`) no redirige al IdP: inicia
  `DELETE /auth/session`, que sube `users.tokens_valid_from` del propio usuario (cierra
  también sus sesiones en otros dispositivos), limpia la sesión local y avisa a las otras
  pestañas (ADR-038, addendum D3).
- **Intercambio y validación**: `POST /auth/session` ([`api/routers/auth.py`](../../apps/backend/src/mobeats_kb/api/routers/auth.py))
  intercambia el `code` por un ID token de Google, lo valida (firma/`iss`/`aud`/`exp` +
  el claim `hd` contra `GOOGLE_WORKSPACE_HD`), y resuelve la identidad. `jti` NO se exige
  ni se usa: Google no lo emite (ver §3).
- **Session token propio**: el backend firma su propio token RS256 (`SessionTokenIssuerPort`)
  con identidad/audiencia distintas de las de Google **a propósito** — un ID token de
  Google no puede autenticar contra la API (design D6). El frontend usa este token, no el
  de Google, en cada llamada. TTL configurable (`session_token_ttl_seconds`, default 8h,
  tope 24h en `Settings`).
- **Aislamiento (RLS)**: cada query corre con el GUC de tenant = `org_id` del usuario
  resuelto. Una org NUNCA ve datos de otra (deny-by-default, `FORCE` incluso para el owner).
- **Autorización (RBAC)**: [`application/services/rbac.py`](../../apps/backend/src/mobeats_kb/application/services/rbac.py)
  chequea (a) que el `project_id` esté entre los grants efectivos del usuario y (b) que el
  rol en ese project permita la acción. Sin cambios respecto del modelo Cognito — la matriz
  de roles es la misma (§2).
- **Revocación en tiempo real**: NO hay blacklist. El middleware ([`api/middleware/auth.py`](../../apps/backend/src/mobeats_kb/api/middleware/auth.py))
  resuelve `users.status`/`users.tokens_valid_from` contra Postgres **en cada request** — un
  admin desactiva a alguien o le vence los tokens y el efecto es inmediato, sin esperar que
  el session token expire. Ver [ADR-038](../adr/ADR-038-google-idp-and-revocation-by-user-status.md)
  (el detalle completo de qué reemplazó a qué) y `openspec/specs/jwt-middleware/spec.md`. La
  capability `jwt-revocation` se borró al archivar `areas-niveles-proyectos-mvp1` (2026-09-07),
  porque no le quedaba ningún requirement.

---

## 2. Roles y permisos

Matriz de `rbac.py` (fuente de verdad) — **sin cambios** respecto del modelo anterior; el
IdP cambió, la matriz de permisos no. Las acciones son `READ` / `WRITE` / `DELETE` / `ADMIN`.

| Rol | READ | WRITE | DELETE | ADMIN | Uso típico |
|-----|:----:|:-----:|:------:|:-----:|------------|
| `viewer` | ✅ | | | | **Consultar el chat** (read-only) |
| `analyst` | ✅ | ✅ | | | Consultar + **cargar fuentes** |
| `qa` | ✅ | ✅ | | | Consultar + validar test-cases |
| `project_manager` | ✅ | ✅ | ✅ | | Gestión del project |
| `org_admin` | ✅ | ✅ | ✅ | ✅ | Administración de la org |

- **El chat (`POST /query`) requiere solo `READ`** → con `viewer` alcanza.
- Cargar documentos (`POST /sources`) y validar requieren `WRITE` → `analyst`/`qa`+.
- Un rol desconocido o ausente = sin permisos (deny-by-default, `Role.NONE`).
- Un grant puede ser de alcance **`org`** (todas las colecciones de la org, hoy: el que
  otorga el self-service, §4) o de alcance **project/colección** puntual — son cosas
  distintas y `ResolvedIdentity.org_role` las distingue explícitamente.

> **Decisión actual (acceso Tekiio):** usuarios **individuales** con rol **`viewer`** por
> default vía self-service. El relevamiento de roles finos queda pendiente (§7).

---

## 3. Identidad en Postgres — `users` + `role_grants`

El modelo de Cognito (custom attributes + Pre-Token Lambda inyectando claims) **está
retirado**. La identidad hoy vive en Postgres, no en el token:

| Tabla | Qué guarda |
|-------|------------|
| `users` | `id`, `org_id`, `email`, `display_name`, `status` (`pending`/`active`/…), `idp_subject` (el `sub` de Google, `NULL` hasta el primer login), `tokens_valid_from` |
| `role_grants` | `user_id`, `org_id`, `scope_type` (`org` o project/colección), `role`, `granted_by` |
| `areas` | Áreas/colecciones de la org (identity-authz-and-areas) |

- La resolución es de **2 pasos** ([`PostgresIdentityAdapter`](../../apps/backend/src/mobeats_kb/infrastructure/persistence/postgres/identity_adapter.py)):
  (A) lee `users` por email/`sub` como el rol `mobeats_identity`, **sin** GUC de org (política
  `identity_lookup_users`, de alcance angosto); (B) con el `org_id` ya conocido, cambia a
  `mobeats_app` **con** el GUC seteado y lee `role_grants`/`areas` bajo el RLS normal.
- **Activación**: un usuario nace `status='pending'`, `idp_subject=NULL`. En su **primer
  login** exitoso contra Google, el resolver graba el `sub` real y pasa el status a
  `active` — no antes.
- **Revocación**: cambiar `status` a algo distinto de `active`, o adelantar
  `tokens_valid_from`, corta el acceso en el próximo request (sin esperar el logout ni la
  expiración del token) — ver §1.
- Los UUIDs de `org_id`/`project_id` DEBEN existir en Postgres; a diferencia del modelo
  Cognito (donde un `org_id` mal seteado en un custom attribute dejaba al usuario "adentro
  pero sin ver nada"), hoy la fila de `users` SIEMPRE apunta a un `org_id` real por FK — el
  modo de falla equivalente sería un grant sin colección/área existente, no un `org_id` suelto.

---

## 4. Alta de usuarios

### Opción A — self-service (default, sin acción del admin)

Con `SELF_SERVICE_ORG_ID` configurado (`selfServiceOrgId` en `values-dev.yaml`, activo hoy),
**cualquier cuenta verificada de `tekiio.com.ar`, `tekiio.com` o `tekiio.com.uy`** que haga login por primera
vez recibe automáticamente:
- su fila en `users` (`status='active'`, `idp_subject` = su `sub` de Google),
- un grant **`viewer` de alcance `org`** (ve todas las colecciones de la org, incluidas las
  que se creen después — ver la advertencia de sensibilidad en `values-dev.yaml` y
  `infra/secrets/README.md` §7).

La compuerta de seguridad es el claim `hd`: `GOOGLE_WORKSPACE_HD` es una lista separada por
comas de dominios de Workspace aceptados (hoy `"tekiio.com.ar,tekiio.com,tekiio.com.uy"`), y
`Settings.google_workspace_hds` exige membership exacto (nunca por sufijo) contra cada
entrada. El api loguea el set efectivo al arrancar (`"effective Google Workspace domain set
for the hd check: %r"`). Vaciar `SELF_SERVICE_ORG_ID` es el rollback de esta pieza — sin
migración: una cuenta sin fila vuelve a `access_check_failed`, el comportamiento previo.

### Opción B — alta explícita con rol (`POST /users`, org_admin)

Para dar de alta a alguien con un rol distinto de `viewer`, o fuera del auto-aprovisionamiento:
[`POST /users`](../../apps/backend/src/mobeats_kb/api/routers/users.py) (requiere
`Action.ADMIN`, org_admin) crea la fila `status='pending'`, `idp_subject=NULL`, y su
`role_grants` en el mismo `INSERT`. La activación (idp_subject + `status='active'`) ocurre
sola en el primer login — el endpoint nunca marca `active` directamente (constraint de DB
`users_active_requires_idp_subject` lo impediría).

El primer `org_admin` de una org nueva se siembra con
[`scripts/bootstrap_admin.py`](../../apps/backend/scripts/bootstrap_admin.py) (no hay
UI/API para el caso "org sin ningún admin todavía").

> **`scripts/provision_cognito_users.sh` sigue en el repo pero es SOLO el camino de
> rollback a Cognito** (junto con el bloque comentado de `values-dev.yaml`) — no es parte
> del flujo de alta actual. No usarlo salvo que se esté revirtiendo el IdP.

---

## 5. Cambiar el rol de un usuario / revocar acceso

> **Dar o quitar el rol de administrador ya tiene endpoint** (cambio `asignar-rol-administrador`):
> `PUT /users/{user_id}/admin` con `{"is_admin": true|false}`, solo para el sujeto Admin, con guarda
> del último Admin activo (409) y cierre de la sesión del objetivo. En la UI es la sección "Rol" del
> modal de Usuarios. Lo que sigue sobre `role_grants` es anterior a que esa tabla se retirara (PR2b,
> 2b.4) y queda como contexto histórico.

> **Renombrar a un usuario** (cambio `edit-user-display-name`): `PUT /users/{user_id}/display-name`
> con `{"display_name": "…"}`, con la clave `crear_editar_desactivar_usuarios`. Escribe solo
> `display_name`: no cambia acceso, rol, estado ni sesión, y el login posterior no lo pisa con el
> nombre del perfil de Google. En la UI es la sección "Nombre" del modal de Usuarios.

### Auditoría del cambio de rol de administrador

Cada cambio **confirmado** del tipo de sujeto deja exactamente una línea en el logger
`mobeats_kb.audit`, nivel `INFO`, emitida **después del commit**: por `PUT /users/{user_id}/admin`
(`via=put_admin_role`), por el alta de un administrador con `POST /users` (`via=post_users`) y por
el bootstrap por CLI cuando `is_admin` cambia de verdad (`via=bootstrap_cli`). Un 409, un 422, un
no-op, el alta de un Miembro y una re-corrida del bootstrap sobre un administrador —aunque limpie
una Sub-área residual— **no** la emiten.

Forma (una línea, `key=value` separados por espacio, sobre el formato raíz
`%(asctime)s %(levelname)s %(name)s %(message)s`):

```text
2026-09-24 12:00:00,000 INFO mobeats_kb.audit admin_role_changed: org_id=<uuid> actor_id=<uuid> target_id=<uuid> before_is_admin=false after_is_admin=true before_level_id=<uuid> before_subarea_id=none via=put_admin_role
```

| Campo | Valores |
|---|---|
| `org_id` | Organización del actor (la misma del objetivo: RLS) |
| `actor_id` | `users.id` de quien hizo el cambio; `none` solo con `via=bootstrap_cli`, que no tiene sujeto autenticado |
| `target_id` | `users.id` del usuario cambiado (o creado) |
| `before_is_admin` | `true` / `false`; `absent` en el alta, donde no había "antes" |
| `after_is_admin` | `true` / `false` |
| `before_level_id`, `before_subarea_id` | Lo que el objetivo tenía y perdió al promoverse; `none` si no tenía |
| `via` | `put_admin_role`, `post_users` o `bootstrap_cli` |

Solo identificadores: nunca email ni nombre. Para filtrarla, `grep 'mobeats_kb.audit admin_role_changed:'`.

> **Depende de `LOG_LEVEL=INFO`** (el default). Con `WARNING` o más, la línea se descarta sin aviso y
> no queda ningún otro rastro de quién dio o quitó el rol: no hay tabla de auditoría (no-goal
> declarado del cambio). El bootstrap por CLI (`scripts/bootstrap_admin.py`) la escribe en su propia
> salida estándar: configura el logging raíz en `INFO` sin leer `LOG_LEVEL`, y en esa misma corrida
> sube el piso de revocación (`tokens_valid_from`) del usuario promovido.

### Revocar acceso y otros cambios

**No hay endpoint todavía** para modificar el rol de un usuario existente ni para
suspenderlo — es un hueco conocido, análogo al "relevamiento de roles" que ya figuraba
pendiente en la versión Cognito de este doc (§7). Hoy se hace por SQL directo contra
`role_grants` (rol) o `users.status`/`tokens_valid_from` (revocación), con el mismo cuidado
de RLS que cualquier operación admin (setear el GUC de tenant antes de escribir).

> El rol/estado se lee de Postgres **en cada request** (§1/§3) — a diferencia del modelo
> Cognito, un cambio toma efecto **inmediato**, no en el próximo re-login.

---

## 6. Postura de red / acceso

- **Sin filtro de IP** (`albInboundCidrs=0.0.0.0/0`): Tekiio accede desde ubicaciones
  variables; un allowlist de IPs estáticas para un equipo distribuido es inmantenible.
  **El gate real es el IdP** (Google + el check de dominio `hd`) + RBAC + RLS. El ALB solo
  expone el SPA (JS público) y el api (401 sin token válido); el login pasa por Google, no
  por el ALB.
- **Para restringir por red** (oficina/VPN): poné el CIDR en el anchor `albInboundCidrs` de
  [`charts/mobeats-kb/values-dev.yaml`](../../charts/mobeats-kb/values-dev.yaml).
- **Para PROD**: sumar **WAF** (rate limiting + reglas managed) como control de red flexible,
  en vez de IPs estáticas.

---

## 7. Decisiones y pendientes

- ✅ Usuarios **individuales** (no un password compartido): auditoría por persona (`sub` de
  Google), RBAC/RLS intactos, rotación por usuario, y refinar roles después sin migrar
  cuentas.
- ✅ **Google Workspace** como IdP de dev/prod (ADR-038), self-service para
  `tekiio.com.ar`/`tekiio.com`/`tekiio.com.uy` con rol `viewer` de alcance org.
- ✅ Revocación por `users.status`/`tokens_valid_from`, verificada en cada request — la
  blacklist Valkey/`jti` de Cognito quedó retirada (Google no emite `jti` estable).
- ⏳ **Endpoint para cambiar rol / revocar un usuario existente** (§5) — hoy es SQL manual.
- ⏳ **Relevamiento de roles y permisos**: definir qué personas necesitan `analyst`/`qa`/
  `project_manager`, y si hacen falta más colecciones/orgs.
- ⏳ **Modelo de sensibilidad de colecciones**: el grant `org`-scoped del self-service se
  expande a TODA colección de la org, incluidas las futuras — debe aterrizar antes de
  ingestar contenido restringido (`infra/secrets/README.md` §7).
- ⏳ **MFA**: ya no es config de esta app — depende de la política del **Google Workspace**
  admin de Tekiio (Cognito's `mfa_configuration` no tiene equivalente acá).

---

## Referencias

- ADR-038 (Google IdP + revocación por estado, supersede ADR-002): [`docs/adr/ADR-038-google-idp-and-revocation-by-user-status.md`](../adr/ADR-038-google-idp-and-revocation-by-user-status.md)
- Settings (issuer/hd/session token): [`apps/backend/src/mobeats_kb/api/settings.py`](../../apps/backend/src/mobeats_kb/api/settings.py)
- Exchange + resolución + emisión de sesión: [`apps/backend/src/mobeats_kb/api/routers/auth.py`](../../apps/backend/src/mobeats_kb/api/routers/auth.py)
- Resolución de identidad (2 pasos): [`infrastructure/persistence/postgres/identity_adapter.py`](../../apps/backend/src/mobeats_kb/infrastructure/persistence/postgres/identity_adapter.py)
- Alta de usuarios: [`apps/backend/src/mobeats_kb/api/routers/users.py`](../../apps/backend/src/mobeats_kb/api/routers/users.py)
- RBAC: [`application/services/rbac.py`](../../apps/backend/src/mobeats_kb/application/services/rbac.py)
- Capabilities normativas: `openspec/specs/identity-provisioning/spec.md`, `openspec/specs/jwt-middleware/spec.md`, `openspec/specs/rbac-authorization/spec.md` (`jwt-revocation` ya no existe: se borró el 2026-09-07 al quedarse sin requirements; el porqué está en ADR-038)
- Rollback a Cognito (NO usar salvo revert): [`scripts/provision_cognito_users.sh`](../../scripts/provision_cognito_users.sh), bloque comentado en [`charts/mobeats-kb/values-dev.yaml`](../../charts/mobeats-kb/values-dev.yaml)
