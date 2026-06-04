# Diseño Técnico — Bloque 2: Auth & RBAC

| Campo | Valor |
|-------|-------|
| Change ID | `bloque-2-auth-rbac` |
| Documento | Technical Design |
| Estado | Draft (design) |
| Modo SDD | hybrid (openspec + engram) |
| Fecha | 2026-06-03 |
| Branch | `2_auth_rbac` |
| Basado en | `proposal.md` (B2), `bloque-1-infraestructura-k8s/design.md` (formato/profundidad), ADR-002, ADR-011, ADR-016 |
| Depende de | **B1** — Valkey vivo (`mobeats-kb-valkey:6379`) para blacklist; Postgres+pgvector (`mobeats-kb-postgres-rw:5432`, base `mobeats_kb`) para tablas usuarios/roles/proyectos con RLS |
| Habilita | **B3** (endpoints protegidos por middleware + RBAC), **B6** (login OIDC del frontend) |
| Principio rector | OIDC-agnóstico — el código habla **claims OIDC verificados**, no un SDK de IdP; el swap Keycloak↔Cognito (B8) es solo issuer/JWKS URL en values. Defensa en profundidad: RBAC en app **+** RLS en Postgres. |

> Este design materializa el **CÓMO** del proposal de B2. B1 dejó el sustrato de datos vivo pero **inerte para auth**: Valkey corre pero nadie escribe `jti`; Postgres corre pero no hay tablas de usuarios/roles. B0 dejó los **contratos vacíos** (`AuthPort` ABC, `RbacService.authorize` con `pass`, `Claims` dataclass, `Role` enum). **B2 convierte esos contratos en una capa de autenticación y autorización funcional.** Las 4 decisiones-gate del proposal (G1 IdP, G2 chart Keycloak, G3 RBAC+RLS, G4 realm bootstrap) **ya están confirmadas por el equipo** — este documento las materializa y propone **ADR-018**.

---

## 0. Resumen del enfoque

A diferencia de B1 (infraestructura declarativa Helm/K8s, "testear" = `helm lint`/`template` + smoke), **B2 es CÓDIGO de aplicación Python**: un adaptador OIDC, un adaptador de blacklist, un middleware, un servicio RBAC puro, y un schema de persistencia con RLS. Por lo tanto **Strict TDD está ACTIVO en sentido pleno** (§8): el test se escribe ANTES del código.

El diseño se apoya en una idea central, heredada de la regla de oro del roadmap:

> **El código de aplicación nunca conoce el IdP.** El dominio y la aplicación solo conocen `Claims` (dataclass ya existente en `ports/auth_port.py`). Todo lo específico de Keycloak/Cognito (JWKS, issuer, algoritmos, decodificación) vive **detrás del adaptador de `AuthPort`**. El swap Keycloak (local) → Cognito (AWS, B8) cambia **issuer + JWKS URL en values**, cero código. Esto lo verifica `import-linter` (contrato "Domain is pure" + "Only adapters touch infrastructure SDKs", ya en `pyproject.toml`).

Las piezas que B2 activa y su flujo en un request protegido:

```mermaid
graph TB
    subgraph k8s["ns: mobeats-kb-local"]
        KC["Keycloak (Helm, B2.1)<br/>quay.io/keycloak/keycloak<br/>realm import declarativo<br/>keycloak.enabled (off en minimal)"]
        KCDB["DB 'keycloak' dedicada<br/>(en el mismo Postgres CNPG)"]
        VK["Valkey (B1)<br/>blacklist jti — fail-closed"]
        PG["Postgres+pgvector (B1)<br/>tablas users/projects/project_roles<br/>+ RLS por org_id/project_id"]
    end
    subgraph app["FastAPI backend (código B2)"]
        MW["Middleware JWT (B2.4)<br/>extrae Bearer → AuthPort.verify_token<br/>→ inyecta Claims + SET tenant GUC"]
        OIDC["OIDCAuthAdapter (B2.3)<br/>JWKS cache/rotación<br/>valida alg/iss/aud/exp/nbf"]
        BL["ValkeyBlacklistAdapter (B2.6)<br/>check jti — fail-closed"]
        RBAC["RbacService.authorize (B2.5)<br/>matriz rol×acción + membresía<br/>403 si no autorizado"]
    end
    Client["Cliente (Bearer JWT)"] -->|Authorization: Bearer| MW
    MW --> OIDC
    OIDC -->|JWKS| KC
    OIDC -->|check jti| BL
    BL --> VK
    MW -->|Claims OK| RBAC
    MW -->|SET app.current_org_id / project_ids| PG
    KC -.persiste sesiones/realm.-> KCDB
    KCDB -.misma instancia.-> PG
    style KC fill:#1a3a5c,color:#fff
    style OIDC fill:#2d5016,color:#fff
    style RBAC fill:#5c4a1a,color:#fff
    style BL fill:#5c1a1a,color:#fff
```

**El flujo de un request protegido (contrato end-to-end):**
1. Cliente manda `Authorization: Bearer <jwt>`.
2. Middleware (B2.4) extrae el token → `AuthPort.verify_token(token)`.
3. `OIDCAuthAdapter` (B2.3): valida firma con JWKS cacheado, verifica `alg` (rechaza `none`/simétricos), `iss`, `aud`, `exp`, `nbf` → decodifica a `Claims`.
4. `verify_token` consulta `ValkeyBlacklistAdapter` (B2.6): si `jti` está en blacklist → 401. Si Valkey no responde → **fail-closed** → 401.
5. Middleware inyecta `Claims` en `request.state` **y** propaga el tenant a Postgres (`SET LOCAL app.current_org_id` / `app.current_project_ids`) para RLS (§6).
6. El handler (B3) llama `RbacService.authorize(claims, action, project_id)` (B2.5): membresía + rol → 403 si no autorizado.
7. RLS en Postgres (§6) es la **segunda línea de defensa**: aunque el RBAC fallara, el rol de conexión (sin BYPASSRLS) solo ve filas del `org_id`/`project_id` propagado.

---

## 1. Keycloak deployment (B2.1) — G2 → ADR-018

### 1.1 Decisión de chart/imagen (G2 → ADR-018)

**Confirmado: chart/imagen OFICIAL de Keycloak `quay.io/keycloak/keycloak`** (mantenido por el proyecto Keycloak upstream, CNCF-adjacent). **NO Bitnami, NO codecentric (legacy), NO Operator.** Coherente con la regla dura de ADR-011/ADR-016 (fuentes con security updates activos, sin `bitnamilegacy`). Rationale completo en **ADR-018** (§9).

| Aspecto | Decisión local |
|---------|----------------|
| Chart | `keycloak/keycloak` (repo oficial `https://charts.jboss.org/` o el OCI publicado por el proyecto; el repo/versión exactos se fijan en apply — ver R-new1). Imagen `quay.io/keycloak/keycloak:<version-pin>` |
| Dependencia | Nueva en `charts/mobeats-kb/Chart.yaml`, `condition: keycloak.enabled` (mismo patrón gateado que las 4 deps de B1) |
| Gating | `keycloak.enabled: false` en `values-local-minimal.yaml` (RAM Windows — R5); `true` en `values-local.yaml`; `false` en `values-aws.yaml` (Cognito como IdP externo — §7) |
| Modo | `start --import-realm` (dev mode aceptable en local; `start-dev` evita TLS/hostname strict). Single replica, sin HA |
| Service | `mobeats-kb-keycloak` (puerto 8080 HTTP), siguiendo la convención `mobeats-kb-<svc>` de `_helpers.tpl` y los ConfigMaps de B1 |
| Recursos | requests `300m`/`512Mi`, limits `1`/`1Gi` (Keycloak es JVM, pesado — por eso off en minimal) |

> El **Operator de Keycloak** se descarta para local por over-engineering (agrega CRDs + controller para un single-node de dev, igual que se descartó el Valkey-operator en ADR-016). Se reserva para AWS/EKS si hiciera falta HA — pero en AWS usamos **Cognito** (G1), no Keycloak-en-EKS, así que el Operator queda fuera de scope. **codecentric/Bitnami** se descartan por seguridad (nombrado explícito en ADR-018 §Alternativas).

### 1.2 Persistencia de Keycloak — DECISIÓN

Keycloak necesita una base de datos relacional para persistir realm, usuarios, sesiones y client secrets. Tres opciones evaluadas:

| Opción | Mecanismo | Veredicto |
|--------|-----------|-----------|
| **A — DB `keycloak` dedicada en el MISMO Postgres CNPG (ELEGIDA)** | Una base de datos lógica separada (`keycloak`) dentro del Cluster CR de B1, con su propio rol/owner. Keycloak apunta a `mobeats-kb-postgres-rw:5432/keycloak` | **Elegida.** Reutiliza la infra de B1 (sin pod nuevo de DB), aislamiento lógico de la app (`mobeats_kb` vs `keycloak` son bases distintas, sin cruce de RLS ni de tablas), respaldo CNPG. Aislamiento suficiente para dev. |
| B — Segundo `Cluster` CR de CNPG dedicado | Un Cluster CR aparte solo para Keycloak | Rechazada para local: duplica RAM (otro pod Postgres) en una máquina ya presionada (R5). Es la ruta de AWS si se quisiera RDS dedicado, pero ahí usamos Cognito. |
| C — DB embebida dev (H2/dev-file) de Keycloak | `start-dev` con H2 en memoria/fichero | Rechazada: los realm/sesiones no sobreviven reinicios del pod salvo PVC dedicado; reintroduce el problema de "no reproducible" y no ejercita el path Postgres que sí usaríamos en cualquier entorno real. |

**Decisión: opción A — base `keycloak` dedicada en el Postgres CNPG de B1.** La creación de la base se hace declarativamente:

- Vía `bootstrap.initdb.postInitSQL` del Cluster CR (corre en la DB `postgres`, donde `CREATE DATABASE` es válido — a diferencia del `postInitApplicationSQL` que usa B1 para la extensión `vector` dentro de `mobeats_kb`):

```sql
-- añadido al Cluster CR de B1 (postgres-cluster.yaml), gateado por keycloak.enabled
-- postInitSQL corre en la DB `postgres` (bootstrap) — aquí CREATE DATABASE/ROLE es válido.
CREATE ROLE keycloak LOGIN PASSWORD '<from-secret>';   -- rol dedicado, sin BYPASSRLS
CREATE DATABASE keycloak OWNER keycloak;
```

> **Gotcha (heredado de ADR-017):** `postInitApplicationSQL` corre DENTRO de `mobeats_kb` y NO puede hacer `CREATE DATABASE`. La creación de la base `keycloak` DEBE ir en `postInitSQL` (DB `postgres`). Estos hooks corren **una sola vez** al bootstrap del PGDATA — si el Cluster de B1 ya existe, la base `keycloak` se crea con un Job idempotente (`CREATE DATABASE ... ` envuelto en `DO $$ ... IF NOT EXISTS`) o se documenta el `helm upgrade` con re-bootstrap. Para entornos limpios (lo común en dev), el `postInitSQL` alcanza.
>
> Credenciales de Keycloak (admin + DB) → Secret `mobeats-kb-keycloak-secret` (claves `admin-user`, `admin-password`, `db-username`, `db-password`), generado por `templates/secrets.yaml` cuando `createDevSecrets: true` (mismo patrón de B1 §5). En AWS no aplica (Keycloak disabled).

### 1.3 Realm bootstrap declarativo (G4)

**Confirmado: import declarativo de realm JSON versionado** (`--import-realm`). El realm vive en el repo en **`infra/keycloak/realm-mobeats.json`** (mitiga R3 "realm no reproducible"). Se monta en el pod de Keycloak vía ConfigMap (es config no sensible; los client secrets dev van por Secret y se referencian, no se hardcodean en el JSON commiteado — ver nota abajo).

Contenido del realm `mobeats` (materializa los 5 roles del PRD + 2 clients + mappers):

```jsonc
// infra/keycloak/realm-mobeats.json (esquemático)
{
  "realm": "mobeats",
  "enabled": true,
  "accessTokenLifespan": 900,          // 15 min — tokens de vida corta (ADR-002)
  "roles": {
    "realm": [
      { "name": "org_admin" },
      { "name": "project_manager" },
      { "name": "analyst" },
      { "name": "qa" },
      { "name": "viewer" }
    ]
  },
  "clients": [
    {
      "clientId": "mobeats-backend",          // client CONFIDENCIAL para el backend (B3)
      "protocol": "openid-connect",
      "publicClient": false,
      "secret": "${KC_API_CLIENT_SECRET}",   // resuelto por env desde Secret, no hardcodeado
      "standardFlowEnabled": true,
      "serviceAccountsEnabled": true,
      "protocolMappers": [ /* org_id, project_ids, roles — ver abajo */ ]
    },
    {
      "clientId": "mobeats-kb-frontend",      // client PÚBLICO para el frontend (B6)
      "protocol": "openid-connect",
      "publicClient": true,
      "standardFlowEnabled": true,
      "redirectUris": ["http://kb.local/*", "http://localhost:5173/*"],
      "protocolMappers": [ /* mismos mappers */ ]
    }
  ]
}
```

**Protocol mappers (clave — mitiga R4 "claims mal mapeados"):** el realm define mappers que proyectan al JWT exactamente la forma del dataclass `Claims` (`ports/auth_port.py`):

| Claim en el JWT | Mapper Keycloak | Forma | Mapea a `Claims.` |
|-----------------|-----------------|-------|-------------------|
| `org_id` | User Attribute mapper (`org_id`) | string | `org_id: str` |
| `project_ids` | User Attribute mapper (`project_ids`, multivalued) | array de string | `project_ids: tuple[str, ...]` |
| `roles` | User Attribute mapper (`roles_json`) | string JSON `{project_id: role}` | `roles: dict[str, str]` (mapa project_id→role) |
| `jti` | nativo de Keycloak (token ID) | string | `jti: str` |
| `exp`, `iss`, `aud`, `sub`, `nbf` | nativos (standard claims) | — | `exp: int`, `sub: str` (+ validados por el adapter) |

> **Por qué `roles` como JSON string y no realm roles planos:** el dataclass `Claims.roles` es un **mapa `project_id → role`** (rol scoped a proyecto, confirmado por la entidad `ProjectRole`). Los realm roles de Keycloak son globales (lista plana), no expresan "rol X en proyecto Y". Por eso el rol-por-proyecto se modela como un **user attribute** (`roles_json`) que el mapper proyecta tal cual. Los 5 realm roles del JSON existen para semántica/compatibilidad OIDC, pero la autorización fina usa `Claims.roles[project_id]`. En AWS/Cognito el mismo dato viaja como custom claim — el adapter lo decodifica idéntico.

> **Client secret dev:** el JSON usa un placeholder `${KC_API_CLIENT_SECRET}` resuelto por variable de entorno desde Secret `mobeats-kb-keycloak-secret`, para no commitear secretos. Nota honesta de seguridad (igual que B1 §5.2): en local es un secreto descartable; en AWS no aplica porque Keycloak está disabled. El backend recibe su client secret vía `mobeats-kb-keycloak-secret` también.

---

## 2. AuthPort adapter OIDC (B2.3)

### 2.1 Ubicación y contrato

Nuevo archivo: **`apps/backend/src/mobeats_kb/infrastructure/adapters/auth/oidc_adapter.py`** (el package `infrastructure/adapters/auth/` ya existe con `__init__.py` vacío). Implementa el ABC `AuthPort` (`verify_token`, `revoke`) ya definido en `ports/auth_port.py`. Usa **`python-jose[cryptography]`** (ya en `pyproject.toml` deps) para validar firma JWKS y **`httpx`** (ya en deps) para descargar el JWKS.

```python
# infrastructure/adapters/auth/oidc_adapter.py (esquemático)
class OIDCAuthAdapter(AuthPort):
    def __init__(
        self,
        issuer: str,            # ej. http://mobeats-kb-keycloak:8080/realms/mobeats
        audience: str,          # "mobeats-backend"
        jwks_uri: str,          # <issuer>/protocol/openid-connect/certs
        blacklist: BlacklistPort,   # inyectado (B2.6) — fail-closed
        jwks_cache_ttl: int = 3600,
        http_client: httpx.AsyncClient | None = None,
    ) -> None: ...

    async def verify_token(self, token: str) -> Claims:
        # 1. parse header SIN verificar → leer `alg` y `kid`
        # 2. RECHAZAR alg en {none, HS256, HS384, HS512} → solo RS256/ES256 (asimétricos)
        # 3. resolver la clave pública por `kid` desde el JWKS cacheado;
        #    si `kid` desconocido → refrescar JWKS UNA vez (rotación) → si sigue sin estar → 401
        # 4. jose.jwt.decode(token, key, algorithms=["RS256"], audience=..., issuer=...,
        #    options={"require": ["exp","iss","aud","sub","jti"], "verify_nbf": True})
        #    → valida firma + exp + nbf + iss + aud de un saque
        # 5. construir Claims(sub, org_id, project_ids, roles, jti, exp, raw)
        # 6. consultar blacklist.is_revoked(jti) → fail-closed (B2.6); si revocado → 401
        # 7. devolver Claims
        ...

    async def revoke(self, jti: str, exp: int) -> None:
        await self._blacklist.add(jti, exp)   # delega en B2.6
```

### 2.2 Validación de firma JWKS SEGURA (mitiga R1 — la decisión más crítica)

Esto es el corazón de la seguridad de B2. Reglas no-negociables que `sdd-apply` DEBE implementar y `sdd-verify` DEBE chequear con tests negativos:

1. **Algoritmo explícito y allowlist asimétrica.** `jwt.decode(..., algorithms=["RS256"])` con lista cerrada. **RECHAZAR `alg: none`** (no firma) y **RECHAZAR algoritmos simétricos** (`HS256` etc. — si se aceptaran, un atacante podría firmar con la clave pública del JWKS tratada como secreto HMAC: el ataque clásico de confusión de algoritmo). Validar el `alg` del header ANTES de decodificar.
2. **`iss` verificado** contra el issuer configurado (Keycloak local o Cognito AWS — solo cambia el valor en values).
3. **`aud` verificado** contra `mobeats-backend`. Sin esto, un token emitido para otro client del realm sería aceptado (R1).
4. **`exp` y `nbf` verificados.** `exp` rechaza tokens vencidos (→ 401); `nbf` ("not before") rechaza tokens aún no válidos. `python-jose` los valida si están en `options.require` + `verify_nbf`.
5. **JWKS cacheado y rotado.** Descargar el JWKS una vez, cachear en memoria con TTL (`jwks_cache_ttl`, default 1h). Ante un `kid` desconocido (rotación de claves del IdP), **refrescar el JWKS UNA vez** y reintentar; si el `kid` sigue sin aparecer → 401. Esto evita martillar el endpoint JWKS en cada request **y** soporta rotación de claves sin downtime.
6. **Mapeo a dominio.** El adapter es el ÚNICO que conoce la forma del JWT. Convierte a `Claims` (dataclass de `ports/`). `roles` se parsea del claim `roles_json` (JSON string → `dict[str, str]`); `project_ids` del claim multivalor → `tuple`. Cualquier claim faltante/malformado → `ValidationError`/401.

> **Agnosticidad Keycloak↔Cognito (mitiga R6):** `OIDCAuthAdapter` no importa ningún SDK de Keycloak. Solo conoce `issuer`/`jwks_uri`/`audience` (config) + el estándar OIDC. Cognito emite JWT RS256 con JWKS estándar igual que Keycloak — el MISMO adapter funciona cambiando solo issuer/JWKS URL (§7). El contrato `import-linter` "Only adapters touch infrastructure SDKs" garantiza que nada fuera de `infrastructure/` toque `jose`/`httpx`.

---

## 3. Middleware JWT (B2.4)

### 3.1 Ubicación y diseño

Nuevo archivo: **`apps/backend/src/mobeats_kb/api/middleware/auth.py`** (el package `api/middleware/` ya existe). Se modela como **FastAPI dependency** (`Depends`) reutilizable + opcionalmente un `ASGI middleware` para el setup del tenant GUC. Razón: una dependency da control granular por-endpoint (qué endpoints son públicos, ej. `/health`) y se compone con el RBAC downstream; un middleware ASGI global obligaría a excluir rutas a mano.

```python
# api/middleware/auth.py (esquemático)
async def get_current_claims(
    request: Request,
    auth: AuthPort = Depends(get_auth_port),   # composition root (api/dependencies.py)
) -> Claims:
    # 1. extraer "Authorization: Bearer <token>"; si falta/mal formado → 401
    token = _extract_bearer(request)
    # 2. verificar vía AuthPort (firma + claims + blacklist fail-closed)
    claims = await auth.verify_token(token)   # lanza → 401
    # 3. inyectar en request.state para downstream (RBAC, handlers B3)
    request.state.claims = claims
    # 4. propagar tenant a Postgres para RLS (§6) — SET LOCAL en la sesión de la request
    await _set_tenant_guc(request, claims)
    return claims
```

### 3.2 Mapeo de errores → HTTP

| Situación | Excepción interna | HTTP |
|-----------|-------------------|------|
| Sin header `Authorization` / no-Bearer | (control de flujo en middleware) | **401** |
| Firma inválida / `alg` none o simétrico / `iss`/`aud` mal | jose error → wrap | **401** |
| Token expirado (`exp`) / `nbf` futuro | jose error → wrap | **401** |
| `jti` en blacklist (revocado) | (check explícito) | **401** |
| Valkey no responde (blacklist) | error de I/O → **fail-closed** | **401** |
| Claims malformados (falta `org_id`/`roles`) | `ValidationError` | **401** |
| Autenticado pero sin permiso de proyecto | `ForbiddenError` (de RBAC, §4) | **403** |

> Un **exception handler** de FastAPI mapea `ForbiddenError` (dominio, ya existe en `domain/exceptions/base.py`) → 403 y los errores de auth → 401. Los 401 NO deben filtrar el motivo exacto al cliente (evitar oracle de por qué falló); el detalle va al log. **No existe aún una `UnauthorizedError` de dominio** — auth/401 es preocupación de la capa HTTP (infra), no del dominio puro, así que se modela con una excepción de infraestructura (`AuthError`) o directamente `HTTPException(401)` en el middleware. `ForbiddenError` SÍ es de dominio (ya existe) porque autorización-por-rol es regla de negocio.

---

## 4. RBAC service (B2.5)

### 4.1 Implementación de `authorize` (hoy `pass`)

`application/services/rbac.py` ya tiene la matriz `_PERMISSIONS` (rol → acciones permitidas) y `authorize` con `pass`. B2 implementa el método. **Lógica PURA, sin I/O** (ningún import de infra — lo garantiza `import-linter`). Totalmente unit-testable.

```python
# application/services/rbac.py — authorize (reemplaza el `pass`)
def authorize(self, claims: Claims, action: str, project_id: ProjectId) -> None:
    pid = str(project_id)
    # 1. MEMBRESÍA: el usuario debe tener acceso al proyecto (project_ids[] del claim)
    if pid not in claims.project_ids:
        raise ForbiddenError(f"user {claims.sub} is not a member of project {pid}")
    # 2. ROL en ESE proyecto (mapa roles{}); ausencia → Role.NONE (frozenset vacío)
    role_str = claims.roles.get(pid)
    role = Role(role_str) if role_str in _ROLE_VALUES else Role.NONE
    # 3. la acción debe estar en los permisos del rol
    if action not in _PERMISSIONS.get(role, frozenset()):
        raise ForbiddenError(f"role {role} cannot {action} in project {pid}")
    # autorizado → no lanza
```

### 4.2 Matriz rol → permisos (ya definida en código, se documenta)

| Rol | read | write | delete | admin |
|-----|:----:|:-----:|:------:|:-----:|
| `org_admin` | ✅ | ✅ | ✅ | ✅ |
| `project_manager` | ✅ | ✅ | ✅ | — |
| `analyst` | ✅ | ✅ | — | — |
| `qa` | ✅ | ✅ | — | — |
| `viewer` | ✅ | — | — | — |
| `none` (sin rol / no miembro) | — | — | — | — |

> **Defensa en profundidad (G3):** `RbacService` es la **primera línea** (capa app, decisión de negocio explícita, 403). RLS en Postgres (§6) es la **segunda línea** (capa datos): aunque un bug en el RBAC dejara pasar, el rol de conexión sin BYPASSRLS solo ve filas del tenant propagado. **Ambas líneas deben coexistir** — ninguna reemplaza a la otra. La membresía se valida con los claims (rápido, sin I/O); el RLS valida con el `org_id`/`project_id` propagado vía GUC.

---

## 5. (sección integrada en §1.2 y §6 — sin contenido propio)

> La revocación está en §6 (blacklist Valkey) y la persistencia de Keycloak en §1.2. Esta numeración se mantiene alineada con las 8 áreas del proposal para trazabilidad; el contenido se consolidó donde corresponde técnicamente.

---

## 6. Revocación / blacklist Valkey (B2.6, ADR-002) + RLS multi-tenant (G3)

### 6.1 Blacklist sobre Valkey — fail-closed

Nuevo puerto + adaptador. El proposal y ADR-002 exigen blacklist por `jti` con TTL = tiempo restante hasta `exp`, **fail-closed**.

- **Nuevo puerto** `apps/backend/src/mobeats_kb/ports/blacklist_port.py` (ABC `BlacklistPort`: `add(jti, exp)`, `is_revoked(jti) -> bool`). Razón: mantener la regla hexagonal — el dominio/aplicación no conoce Redis. (Alternativa: meter la blacklist dentro de `AuthPort`; se elige un puerto separado porque la responsabilidad es distinta y permite testear el adapter OIDC con una blacklist fake sin tocar Valkey.)
- **Adaptador** `apps/backend/src/mobeats_kb/infrastructure/adapters/auth/valkey_blacklist_adapter.py` usando el cliente `redis` (ya en deps, async `redis.asyncio`). Conecta a `mobeats-kb-valkey:6379` vía `REDIS_URL` (del ConfigMap `mobeats-kb-valkey-config` + Secret `mobeats-kb-valkey-secret`, clave `redis-password` — patrón de B1).

```python
# valkey_blacklist_adapter.py (esquemático)
class ValkeyBlacklistAdapter(BlacklistPort):
    _PREFIX = "jwt:blacklist:"

    async def add(self, jti: str, exp: int) -> None:
        ttl = max(1, exp - int(time.time()))     # TTL = tiempo restante hasta exp
        await self._redis.set(f"{self._PREFIX}{jti}", "1", ex=ttl)   # auto-expira → blacklist acotada

    async def is_revoked(self, jti: str) -> bool:
        try:
            return await self._redis.exists(f"{self._PREFIX}{jti}") == 1
        except (RedisError, ConnectionError, TimeoutError) as exc:
            # FAIL-CLOSED (ADR-002): si Valkey no responde, NO podemos confirmar
            # que el token no está revocado → tratamos como revocado → 401.
            raise BlacklistUnavailableError("blacklist unreachable — failing closed") from exc
```

> **Fail-closed explícito (mitiga R2):** cualquier excepción al consultar Valkey se traduce en "denegar" (401), NUNCA en "permitir". El error se propaga y el middleware lo mapea a 401. Test dedicado obligatorio: "Valkey caído → 401" (§8). El anti-patrón a evitar: un `try/except` que se traga la excepción y devuelve `False` (no-revocado) → fail-OPEN → un token revocado seguiría válido si Valkey cae.

### 6.2 Flujo de logout / revocación

Endpoint `POST /auth/logout` (en `api/routers/`, wiring real cuando exista en B3; B2 deja el flujo): toma el `jti`+`exp` del token actual (de los `Claims` ya verificados) y llama `AuthPort.revoke(jti, exp)` → `BlacklistPort.add`. A partir del próximo request, ese `jti` está en blacklist → 401. Revocación efectiva en < 1 request (ADR-002). Refresh tokens: su `jti` también se puede blacklistear con el mismo mecanismo.

### 6.3 RLS multi-tenant (G3) — la segunda línea de defensa

**Sustrato de persistencia (alcance B2: solo usuarios/roles/proyectos; el schema de chunks es B3).** Migración Alembic (ya en deps) que crea las tablas y las políticas RLS.

**Tablas (mapeo de las entidades de dominio `User`, `ProjectRole`):**

```sql
-- migración Alembic en infrastructure/persistence/postgres/ (B2)
CREATE TABLE orgs (
    id          uuid PRIMARY KEY,
    name        text NOT NULL,
    created_at  timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE users (                      -- mapea domain/entities/user.py
    id           uuid PRIMARY KEY,
    org_id       uuid NOT NULL REFERENCES orgs(id),
    email        text NOT NULL,
    display_name text NOT NULL,
    created_at   timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE projects (
    id       uuid PRIMARY KEY,
    org_id   uuid NOT NULL REFERENCES orgs(id),
    name     text NOT NULL
);
CREATE TABLE project_roles (              -- mapea domain/entities/project_role.py
    user_id    uuid NOT NULL REFERENCES users(id),
    project_id uuid NOT NULL REFERENCES projects(id),
    org_id     uuid NOT NULL REFERENCES orgs(id),
    role       text NOT NULL,             -- value object Role (enums.py)
    granted_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (user_id, project_id)
);
```

**Políticas RLS (filtran por `org_id`/`project_id` desde session GUC):**

```sql
-- 1. Rol de conexión de la APP — SIN BYPASSRLS (crítico — R7).
--    El owner mobeats_kb de B1 NO debe usarse para RLS si tiene privilegios de owner
--    (el owner de una tabla bypassa RLS salvo FORCE). Por eso:
CREATE ROLE mobeats_app LOGIN PASSWORD '<from-secret>';   -- rol app, NO superuser, NO BYPASSRLS
GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO mobeats_app;

-- 2. Habilitar RLS y FORZARLO (FORCE → aplica incluso al owner de la tabla)
ALTER TABLE users         ENABLE ROW LEVEL SECURITY;
ALTER TABLE users         FORCE  ROW LEVEL SECURITY;
ALTER TABLE projects      ENABLE ROW LEVEL SECURITY;
ALTER TABLE projects      FORCE  ROW LEVEL SECURITY;
ALTER TABLE project_roles ENABLE ROW LEVEL SECURITY;
ALTER TABLE project_roles FORCE  ROW LEVEL SECURITY;

-- 3. Política por org_id — lee el GUC de sesión que setea el middleware (§6.4)
CREATE POLICY tenant_isolation_users ON users
    USING (org_id = current_setting('app.current_org_id', true)::uuid);
CREATE POLICY tenant_isolation_projects ON projects
    USING (org_id = current_setting('app.current_org_id', true)::uuid);
-- project_roles: aislamiento por org_id, y opcionalmente scope a project_ids del usuario
CREATE POLICY tenant_isolation_project_roles ON project_roles
    USING (org_id = current_setting('app.current_org_id', true)::uuid);
```

> **Por qué un rol `mobeats_app` distinto del owner `mobeats_kb` de B1:** en Postgres, el **owner de una tabla bypassa RLS por defecto** (a menos que se use `FORCE ROW LEVEL SECURITY`). Para defensa en profundidad robusta, la app NO debe conectarse como owner. Dos enfoques: (A) rol `mobeats_app` no-owner + GRANTs (elegido); (B) mantener el owner pero `FORCE RLS` en todas las tablas. Usamos **ambos** (cinturón y tirantes): rol no-owner sin BYPASSRLS **+** `FORCE RLS`. El owner `mobeats_kb` queda para migraciones (Alembic), el `mobeats_app` para el runtime de la app. Credencial de `mobeats_app` → Secret `mobeats-kb-postgres-secret` (clave nueva) o un Secret app-específico.

### 6.4 Propagación del tenant por request (session GUC + connection pool)

El punto delicado de RLS con un connection pool: las conexiones se **reusan** entre requests, así que un `SET` permanente filtraría tenants. Solución: **`SET LOCAL`** dentro de una transacción por request, que se resetea al `COMMIT`/`ROLLBACK`.

```python
# api/middleware/auth.py → _set_tenant_guc (esquemático, SQLAlchemy async)
async def _set_tenant_guc(session: AsyncSession, claims: Claims) -> None:
    # SET LOCAL → vive SOLO en la transacción actual; se limpia al commit/rollback.
    # Parametrizado para evitar inyección (org_id viene de un claim verificado, pero igual).
    await session.execute(
        text("SELECT set_config('app.current_org_id', :org, true)"),  # true = is_local
        {"org": claims.org_id},
    )
    await session.execute(
        text("SELECT set_config('app.current_project_ids', :pids, true)"),
        {"pids": ",".join(claims.project_ids)},
    )
```

> **Regla de oro del pool + RLS:** el GUC se setea con `SET LOCAL`/`set_config(..., is_local=true)` SIEMPRE dentro de la transacción de la request, NUNCA con `SET` de sesión global (porque el pool reusa la conexión → el siguiente request heredaría el tenant anterior → fuga entre orgs, R7). El `org_id` viene de un claim YA verificado (firma + iss + aud), no de input del usuario — pero se parametriza igual. **Test de aislamiento obligatorio (§8):** dos orgs, conexión con `mobeats_app`, request de org A no ve filas de org B.

---

## 7. Swap AWS (B8)

`values-aws.yaml` (ya existe, B1) se extiende con el IdP externo. **Cero cambios de código** — solo issuer/JWKS URL.

```yaml
# values-aws.yaml — adiciones de B2 (esquemático)
keycloak:
  enabled: false        # en AWS NO se despliega Keycloak — Cognito es el IdP (G1)

# IdP externo (Cognito) — slot consumido por el OIDCAuthAdapter vía env/ConfigMap
externalOidc:
  enabled: true
  issuer:   "https://cognito-idp.us-east-1.amazonaws.com/<user-pool-id>"
  jwksUri:  "https://cognito-idp.us-east-1.amazonaws.com/<user-pool-id>/.well-known/jwks.json"
  audience: "mobeats-backend"     # app client id de Cognito
```

> El `OIDCAuthAdapter` (§2) recibe `issuer`/`jwks_uri`/`audience` desde ConfigMap (`mobeats-kb-oidc-config` en AWS; en local apuntan a `mobeats-kb-keycloak`). Cognito emite JWT RS256 + JWKS estándar → el MISMO adapter, la MISMA blacklist Valkey/ElastiCache, el MISMO `RbacService`. El swap es de **values**, exactamente como el patrón data-services de B1. Esto valida la agnosticidad (R6) por diseño.

---

## 8. Strict TDD (B2.7) — estrategia concreta

**B2 es CÓDIGO de aplicación → Strict TDD PLENO (opuesto a B1, que era infra declarativa).** El test se escribe ANTES del código (RED → GREEN → REFACTOR). Test runner: **`pytest`** (config en `pyproject.toml`: `asyncio_mode=auto`, `pythonpath=["src"]`, cobertura activa). Deps de test ya disponibles: `pytest`, `pytest-asyncio`, `pytest-cov`, `testcontainers`, `httpx`.

### 8.1 Fixtures de tokens JWT firmados (la pieza clave)

El problema: testear el adapter OIDC sin un Keycloak real. Solución — **fixtures que firman JWTs con una clave RSA de test + un JWKS fake servido localmente**:

```python
# tests/conftest.py (esquemático)
@pytest.fixture(scope="session")
def rsa_keypair():
    # genera un par RSA de test (cryptography) — clave privada firma, pública va al JWKS
    ...

@pytest.fixture
def make_token(rsa_keypair):
    # factory: produce un JWT firmado RS256 con claims arbitrarios (org_id, project_ids,
    # roles, jti, exp, iss, aud, nbf). Permite forjar tokens válidos Y maliciosos:
    #   - expirado (exp en el pasado)
    #   - alg=none (sin firma)
    #   - aud incorrecto / iss incorrecto
    #   - firmado con OTRA clave (firma inválida)
    def _make(claims: dict, alg="RS256", key=None) -> str: ...
    return _make

@pytest.fixture
def fake_jwks(rsa_keypair, httpx_mock):
    # sirve el JWKS (clave PÚBLICA del par de test) en la jwks_uri que usa el adapter.
    # httpx_mock (o un AsyncClient stub) intercepta la descarga del JWKS — sin red real.
    ...
```

### 8.2 Unit tests (lógica pura — sin I/O, cobertura alta)

| Test | Qué verifica |
|------|--------------|
| **Matriz RBAC** (rol × acción × membresía) | parametrizado: cada `Role` × cada `Action` → autoriza/`ForbiddenError`. Incluye: miembro con rol suficiente → OK; miembro con rol insuficiente → 403; no-miembro (pid no en `project_ids`) → 403; `Role.NONE` → 403 en todo. |
| **Validación de claims** | `org_id`/`project_ids`/`roles` bien parseados desde el JWT decodificado; claims faltantes/malformados → error. `roles_json` (string) → `dict`. |
| **`alg=none` rechazado** | token con `alg: none` → rechazado (el test negativo más importante de R1). |
| **alg simétrico rechazado** | token `HS256` firmado con la clave pública como secreto → rechazado (confusión de algoritmo). |
| **aud/iss incorrectos** | token con `aud`/`iss` que no matchean config → 401. |
| **firma inválida** | token firmado con otra clave RSA → 401. |
| **Blacklist TTL** | `add(jti, exp)` setea TTL = `exp - now`; `is_revoked` true/false según presencia. |

### 8.3 Integration tests (flujo end-to-end con pytest)

Estrategia para Valkey: **`testcontainers` con Valkey/Redis real** (ya en dev deps; el protocolo es idéntico — ADR-016) para el path feliz y el TTL real; **fake in-memory** para forzar el escenario "Valkey caído" (un cliente que lanza `ConnectionError` en `exists`). Postgres RLS: **testcontainers Postgres** (o el `ghcr.io/cloudnative-pg/postgresql:16` para tener pgvector) para el test de aislamiento entre orgs.

| Test | Setup | Esperado |
|------|-------|----------|
| Happy path | token válido (fixture) + JWKS fake + Valkey container vacío | **200** — Claims inyectados, RBAC OK |
| Token expirado | `make_token(exp=past)` | **401** |
| Token revocado | `revoke(jti)` → mismo token | **401** |
| Sin permiso de rol | token rol `viewer` + acción `write` | **403** |
| Sin membresía de proyecto | token sin el `project_id` en `project_ids` | **403** |
| **Valkey caído → fail-closed** | blacklist fake que lanza `ConnectionError` | **401** (NUNCA 200) |
| **Aislamiento RLS** | 2 orgs en Postgres, conexión `mobeats_app`, GUC = org A | request de A **no ve** filas de B |

> **`sdd-apply` NO debe caer a Standard Mode.** Para cada pieza: escribir el test que falla (RED) → implementar el mínimo para pasar (GREEN) → refactor. Orden sugerido: (1) `RbacService` (lógica pura, sin infra, el más fácil de TDD), (2) blacklist (puerto + adapter, testcontainers), (3) `OIDCAuthAdapter` (fixtures de tokens), (4) middleware + RLS (integration). Esto debe quedar explícito en `tasks.md`.

---

## 9. ADR nuevo propuesto

Formato heredado (Estado / Contexto / Decisión / Consecuencias / Alternativas descartadas). Numeración secuencial siguiendo a B1 (último: ADR-017). **ADR-018 confirmado libre.** Contenido completo se materializa en `docs/adr/ADR-018-keycloak-official-chart.md` durante el apply.

### 9.1 ADR-018 — Keycloak vía chart/imagen oficial (no Bitnami, no Operator)

- **Status:** Decidido (2026-06-03)
- **Contexto:** B2 necesita un IdP OIDC local que (a) emita JWT firmados con JWKS estándar, (b) soporte los 5 roles del PRD y clients para API/frontend, (c) sea reproducible (realm como código). El criterio de selección de charts es no-negociable (ADR-011/ADR-016): **fuentes con security updates activos, NO Bitnami `bitnamilegacy`**. G1 fija Keycloak para local y Cognito para AWS (ambos OIDC, abstraídos por `AuthPort`).
- **Decisión:** **Chart/imagen OFICIAL de Keycloak `quay.io/keycloak/keycloak`** (proyecto upstream, CNCF-adjacent), modo `start --import-realm`, single replica, persistencia en una base `keycloak` dedicada dentro del Postgres CNPG de B1. Realm `mobeats` por **import declarativo de JSON versionado** (`infra/keycloak/realm-mobeats.json`). Gateado por `keycloak.enabled` (off en `values-local-minimal` por RAM).
- **Consecuencias:**
  - (+) Imagen mantenida por el proyecto Keycloak con updates de seguridad activos → cumple ADR-011/016.
  - (+) Import declarativo de realm out-of-the-box (`--import-realm`) → realm reproducible y revisable en code review (mitiga R3).
  - (+) Más liviano que el Operator para single-node local.
  - (+) Reutiliza el Postgres de B1 (base `keycloak` dedicada) → sin pod de DB extra.
  - (+) Agnóstico: en AWS se apaga (Cognito), el `AuthPort` no cambia.
  - (−) Keycloak es JVM (pesado) → off en perfil minimal por RAM (R5); requiere perfil full o máquina con RAM holgada.
  - (−) El `kid`/JWKS de Keycloak rota → el adapter debe manejar rotación (cubierto en §2.2).
- **Alternativas descartadas:**
  - *Chart de Bitnami para Keycloak:* el path histórico "default". **Descartado por seguridad** — Bitnami movió su catálogo a `bitnamilegacy` sin garantías de parches (mismo motivo que ADR-011/016). Construir el IdP (la pieza MÁS sensible de seguridad) sobre imágenes sin parches es inaceptable.
  - *codecentric/keycloak (chart legacy):* sin mantenimiento activo alineado a las releases recientes de Keycloak (Quarkus). Descartado.
  - *Keycloak Operator:* over-engineering para un single-node de dev (CRDs + controller sin beneficio real en local — mismo criterio que descartó el Valkey-operator en ADR-016). Se reservaría para HA en EKS, pero en AWS usamos Cognito (G1), no Keycloak-en-EKS → fuera de scope.

---

## 10. Riesgos técnicos residuales

| # | Riesgo residual | Severidad | Estado tras el design |
|---|-----------------|-----------|------------------------|
| R1 | Validación JWT con un hueco (no se valida `aud`, se acepta `alg` simétrico, JWKS no rotado) → bypass | **Alta** | Mitigado: allowlist asimétrica explícita + rechazo `none`/simétrico + `iss`/`aud`/`exp`/`nbf` + JWKS cache con refresh ante `kid` desconocido (§2.2); tests negativos obligatorios (§8.2). |
| R2 | Fail-OPEN accidental en blacklist (excepción tragada → permite) | **Alta** | Mitigado: la excepción de Valkey se PROPAGA (`BlacklistUnavailableError`) → 401; test "Valkey caído → 401" obligatorio (§8.3). Anti-patrón `except: return False` prohibido en code review. |
| R7 | Fuga entre tenants por RLS mal hecha (app como owner → bypassa RLS; o `SET` global en pool reusado) | **Alta** | Mitigado: rol `mobeats_app` sin BYPASSRLS + `FORCE RLS` + `SET LOCAL`/`set_config(is_local=true)` por transacción (§6.3/§6.4); test de aislamiento 2-orgs obligatorio (§8.3). |
| R4 | Claims `org_id`/`project_ids`/`roles` no llegan al JWT | Media | Mitigado: protocol mappers en el realm JSON (§1.3, `roles` como `roles_json` user-attribute); integration test que valida claims presentes en el token emitido. |
| R5 | Keycloak (JVM) pesado sumado a los 4 servicios de B1 en Docker Desktop Windows | Media | Mitigado: `keycloak.enabled: false` en `values-local-minimal`; perfil full solo en `values-local`; resources acotados; persistencia en el Postgres existente (sin pod DB extra). |
| R6 | Acoplamiento al IdP (código fuera del adapter importa algo de Keycloak) | Media | Mitigado: todo lo del IdP detrás de `OIDCAuthAdapter`; `import-linter` ("Only adapters touch infrastructure SDKs") lo bloquea; el adapter solo conoce issuer/jwks/aud → Cognito funciona igual (§7). |
| R-new1 | Repo/versión exactos del chart oficial de Keycloak y nombre real del Service difieren del asumido (`mobeats-kb-keycloak`) | Media | Confirmar repo Helm + pin de versión al inicio del apply; cablear `mobeats-kb-keycloak-config`/`issuer` desde el Service real (mismo patrón R-new1 de B1). |
| R-new2 | La base `keycloak` no se crea si el Cluster CR de B1 ya está bootstrapeado (postInitSQL corre una sola vez) | Media | Documentar: en entorno limpio el `postInitSQL` alcanza; si el Cluster ya existe, Job idempotente `CREATE DATABASE IF NOT EXISTS` (vía `DO`/check) o re-bootstrap del PGDATA local (datos dev descartables). |
| R-new3 | `python-jose` con gotchas conocidos en validación de `alg` (históricos CVE de confusión de algoritmo) | Media | Allowlist explícita `algorithms=["RS256"]` (nunca lista vacía ni `none`); validar `alg` del header ANTES de decodificar; cubrir con test `alg=none` y `HS256`. Si surge fricción, evaluar `pyjwt`/`authlib` como fallback (mismo contrato `AuthPort`, decisión de apply). |

---

RESULT CONTRACT
- status: complete
- executive_summary: Design técnico de B2 — materializa la capa de auth/RBAC sobre el sustrato de B1. Keycloak vía chart/imagen OFICIAL quay.io/keycloak/keycloak (ADR-018, NO Bitnami/Operator), gateado por keycloak.enabled (off en minimal por RAM), persistencia en base `keycloak` DEDICADA dentro del Postgres CNPG de B1, realm `mobeats` por import declarativo de JSON versionado (infra/keycloak/realm-mobeats.json) con los 5 roles + client confidencial API + client público frontend + protocol mappers (org_id/project_ids/roles_json mapeados al dataclass Claims). OIDCAuthAdapter (infrastructure/adapters/auth/) con python-jose: validación JWKS SEGURA — allowlist asimétrica RS256, RECHAZA alg=none y simétricos, valida iss/aud/exp/nbf, JWKS cacheado con refresh ante kid desconocido. Middleware JWT como FastAPI dependency (api/middleware/auth.py): extrae Bearer → verify_token → inyecta Claims en request.state + propaga tenant a Postgres (SET LOCAL GUC). RbacService.authorize (reemplaza el pass): membresía via project_ids[] + matriz rol×acción, 403 ForbiddenError. Blacklist en nuevo BlacklistPort + ValkeyBlacklistAdapter: jti con TTL=exp-now, FAIL-CLOSED (excepción de Valkey → propaga → 401). RLS multi-tenant: tablas orgs/users/projects/project_roles, rol mobeats_app SIN BYPASSRLS + FORCE RLS, propagación de org_id/project_ids vía set_config(is_local=true) por transacción (SET LOCAL, nunca SET global por el pool). Swap AWS = values-aws con keycloak disabled + Cognito (externalOidc issuer/jwksUri), mismo adapter. Strict TDD PLENO: fixtures de tokens RSA firmados + JWKS fake (httpx_mock), testcontainers Valkey/Postgres reales + fake para fail-closed; unit (matriz RBAC, alg=none rechazado, validación claims) + integration (200/401 expirado/401 revocado/403 sin rol/403 sin membresía/fail-closed/aislamiento RLS).
- key_decisions: (1) Persistencia Keycloak = base `keycloak` DEDICADA en el mismo Postgres CNPG de B1 (no segundo Cluster, no H2) — reutiliza infra, aislamiento lógico, sin pod extra; (2) JWKS seguro = allowlist asimétrica RS256 explícita + rechazo alg none/simétrico + iss/aud/exp/nbf + cache con refresh ante kid desconocido; (3) Propagación de tenant para RLS = set_config('app.current_org_id', ..., is_local=true) / SET LOCAL por transacción (NUNCA SET global — el pool reusa conexiones → fuga entre orgs) + rol mobeats_app sin BYPASSRLS + FORCE RLS; (4) roles{} scoped a proyecto se proyecta como user-attribute roles_json (no realm roles planos, que son globales); (5) fixtures TDD = par RSA de test que firma JWTs arbitrarios (válidos y maliciosos: alg=none, aud/iss mal, expirado) + JWKS fake interceptado, sin Keycloak real; testcontainers para Valkey/Postgres reales + fake para fail-closed.
- new_adrs: ADR-018 (Keycloak chart/imagen oficial quay.io/keycloak/keycloak — descarta Bitnami por seguridad y Operator por over-engineering local)
- artifacts: openspec/changes/bloque-2-auth-rbac/design.md + engram topic_key sdd/bloque-2-auth-rbac/design
- next_recommended: sdd-tasks for bloque-2-auth-rbac (checklist B2.1–B2.7 con orden TDD: RbacService → blacklist → OIDCAuthAdapter → middleware+RLS)
- risks: R1 (validación JWT — mitigado allowlist asimétrica + tests negativos), R2 (fail-open blacklist — mitigado propagación de excepción + test Valkey caído), R7 (fuga entre tenants RLS — mitigado mobeats_app sin BYPASSRLS + FORCE RLS + SET LOCAL + test 2-orgs), R5 (Keycloak JVM pesado — off en minimal), R6 (acoplamiento IdP — import-linter), R-new1 (repo/versión chart Keycloak + Service name a confirmar en apply), R-new2 (base keycloak si Cluster ya bootstrapeado — Job idempotente), R-new3 (gotchas alg de python-jose — allowlist explícita, fallback pyjwt/authlib)
- skill_resolution: none (orchestrator no inyectó compact rules en este launch; design doc, sin escritura de código de aplicación)
