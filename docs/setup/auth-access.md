# Autenticación, Autorización y Acceso — Mobeats KB (AWS)

| Campo | Valor |
|-------|-------|
| Versión | 1.0.0 |
| Fecha | 2026-07-01 |
| Entorno | dev (cuenta `828876761290`, `us-east-1`) |
| IdP | Amazon Cognito (user pool `us-east-1_D5LYBnwE9`) |

Modelo de identidad y permisos del RAG en AWS: cómo se autentica un usuario, cómo se
autoriza cada acción, y cómo dar de alta / cambiar el rol de la gente de Tekiio.

---

## 1. Modelo de auth (de punta a punta)

```
Usuario → Cognito (OIDC + PKCE, hosted UI)
        → Pre-Token Lambda (inyecta custom claims en el ID token)
        → backend valida el ID token (OIDCAuthAdapter)
        → 2 capas de control:
             • RLS  (Postgres FORCE ROW LEVEL SECURITY, por org_id) → aislamiento de datos
             • RBAC (RbacService, por rol en el project)            → permiso de la acción
```

- **Login**: el frontend hace OIDC Authorization Code + PKCE contra el **hosted UI de Cognito**
  (dominio de AWS, no nuestro ALB). Cognito maneja el primer login (cambio de password forzado),
  MFA (si se habilita) y el recovery por email.
- **Claims**: la **Pre-Token Lambda** ([`infra/terraform/modules/cognito/lambda/pretoken.py`](../../infra/terraform/modules/cognito/lambda/pretoken.py))
  transforma 3 custom attributes del usuario en claims del ID token. NO toca la base de datos.
- **Validación**: el backend valida firma/`iss`/`aud`/`exp` y exige `org_id`, `project_ids`,
  `roles_json`. Sin ellos → 401.
- **Aislamiento (RLS)**: cada query corre con el GUC de tenant = `org_id` del token. Una org
  NUNCA ve datos de otra (deny-by-default, `FORCE` incluso para el owner).
- **Autorización (RBAC)**: [`application/services/rbac.py`](../../apps/backend/src/mobeats_kb/application/services/rbac.py)
  chequea (a) que el `project_id` esté en `claims.project_ids` (membresía) y (b) que el rol del
  usuario en ese project permita la acción.

---

## 2. Roles y permisos

Matriz de `rbac.py` (fuente de verdad). Las acciones son `READ` / `WRITE` / `DELETE` / `ADMIN`.

| Rol | READ | WRITE | DELETE | ADMIN | Uso típico |
|-----|:----:|:-----:|:------:|:-----:|------------|
| `viewer` | ✅ | | | | **Consultar el chat** (read-only) |
| `analyst` | ✅ | ✅ | | | Consultar + **cargar fuentes** |
| `qa` | ✅ | ✅ | | | Consultar + validar test-cases |
| `project_manager` | ✅ | ✅ | ✅ | | Gestión del project |
| `org_admin` | ✅ | ✅ | ✅ | ✅ | Administración de la org |

- **El chat (`POST /query`) requiere solo `READ`** → con `viewer` alcanza.
- Cargar documentos (`POST /sources`) y validar requieren `WRITE` → `analyst`/`qa`+.
- Un rol desconocido o ausente = sin permisos (deny-by-default).

> **Decisión actual (acceso Tekiio):** usuarios **individuales** con rol **`viewer`** — solo
> consultar el chat. El relevamiento de roles finos queda pendiente (§6).

---

## 3. Custom attributes → claims

Cada usuario Cognito lleva 3 custom attributes que el operador setea; la Lambda los mapea a claims:

| Custom attribute (Cognito) | Formato | Claim (ID token) | Ejemplo |
|----------------------------|---------|------------------|---------|
| `custom:org_id` | UUID (string) | `org_id` | `00000000-0000-0000-0000-0000000000a1` |
| `custom:project_ids` | CSV de UUIDs | `project_ids` (array) | `...b1` (o `...b1,...b2`) |
| `custom:roles_json` | JSON string `{project: rol}` | `roles_json` | `{"...b1":"viewer"}` |

**Tenant seedeado (dev)** — estos UUIDs YA existen en Postgres (seed job) y DEBEN matchear los
del token, si no la RLS deja al usuario afuera de sus propios datos:

- org_id: `00000000-0000-0000-0000-0000000000a1`
- project_id: `00000000-0000-0000-0000-0000000000b1`

> Fuente de verdad: leé los atributos de un usuario que ya funciona con
> `aws cognito-idp admin-get-user ... --query "UserAttributes[?starts_with(Name,'custom:')]"`.

---

## 4. Alta de usuarios

### Opción A — script (recomendado)

[`scripts/provision_cognito_users.sh`](../../scripts/provision_cognito_users.sh) da de alta N
usuarios individuales con el rol elegido y les manda el email de invitación:

```bash
# viewer (default) para consultar el chat:
scripts/provision_cognito_users.sh persona1@tekiio.com persona2@tekiio.com

# desde un archivo (un email por línea) y con otro rol:
scripts/provision_cognito_users.sh --role analyst --file emails.txt

# ver qué haría, sin crear nada:
scripts/provision_cognito_users.sh --dry-run persona@tekiio.com
```

Defaults (overrideables por flag o env): pool `us-east-1_D5LYBnwE9`, org `...a1`, project `...b1`,
rol `viewer`. Correr en **CloudShell** (necesita `cognito-idp:AdminCreateUser`).

### Opción B — manual (un usuario)

```bash
POOL_ID=us-east-1_D5LYBnwE9
EMAIL=persona@tekiio.com
ORG_ID=00000000-0000-0000-0000-0000000000a1
PROJECT_ID=00000000-0000-0000-0000-0000000000b1

aws cognito-idp admin-create-user --user-pool-id "$POOL_ID" --username "$EMAIL" \
  --user-attributes \
    Name=email,Value="$EMAIL" Name=email_verified,Value=true \
    Name="custom:org_id",Value="$ORG_ID" \
    Name="custom:project_ids",Value="$PROJECT_ID" \
    Name="custom:roles_json",Value="{\"$PROJECT_ID\":\"viewer\"}" \
  --desired-delivery-mediums EMAIL
```

**Flujo de invitación:** Cognito envía un email con password temporal → en el primer login (hosted
UI) el usuario setea su propia contraseña (mín. 12 chars, mayús/minús/número/símbolo) → obtiene un
ID token con los claims → ya puede consultar el chat.

---

## 5. Cambiar el rol de un usuario

```bash
aws cognito-idp admin-update-user-attributes --user-pool-id "$POOL_ID" --username "$EMAIL" \
  --user-attributes Name="custom:roles_json",Value="{\"$PROJECT_ID\":\"analyst\"}"
```

> El rol viaja en el token, que se acuña al loguear. El cambio toma efecto cuando el usuario
> **re-loguea** (o su token se refresca). No es instantáneo sobre un token ya emitido.

---

## 6. Postura de red / acceso

- **Sin filtro de IP** (`albInboundCidrs=0.0.0.0/0`): Tekiio accede desde ubicaciones variables;
  un allowlist de IPs estáticas para un equipo distribuido es inmantenible. **El gate real es
  Cognito** (identidad) + RBAC + RLS. El ALB solo expone el SPA (JS público) y el api (401 sin
  token válido); el login pasa por el dominio de Cognito, no por el ALB.
- **Para restringir por red** (oficina/VPN): poné el CIDR en el anchor `albInboundCidrs` de
  [`charts/mobeats-kb/values-dev.yaml`](../../charts/mobeats-kb/values-dev.yaml).
- **Para PROD**: sumar **WAF** (rate limiting + reglas managed) como control de red flexible, en
  vez de IPs estáticas.

---

## 7. Decisiones y pendientes

- ✅ Usuarios **individuales** (no un password compartido): auditoría por persona (`sub`),
  RBAC/RLS intactos, rotación por usuario, y refinar roles después sin migrar cuentas.
- ✅ Rol genérico **`viewer`** para el acceso inicial de Tekiio (solo consultar el chat).
- ⏳ **Relevamiento de roles y permisos**: definir qué personas necesitan `analyst`/`qa`/
  `project_manager`, y si hacen falta más projects/orgs. Al refinar, actualizar el `roles_json`
  de cada usuario (§5) — sin cambios de código (el RBAC ya soporta los 5 roles).
- ⏳ **MFA**: el pool lo soporta (`mfa_configuration`); evaluar activarlo para prod.

---

## Referencias

- Pre-Token Lambda: [`infra/terraform/modules/cognito/lambda/pretoken.py`](../../infra/terraform/modules/cognito/lambda/pretoken.py)
- RBAC: [`apps/backend/src/mobeats_kb/application/services/rbac.py`](../../apps/backend/src/mobeats_kb/application/services/rbac.py)
- User pool (Terraform): [`infra/terraform/modules/cognito/main.tf`](../../infra/terraform/modules/cognito/main.tf)
- Script de alta: [`scripts/provision_cognito_users.sh`](../../scripts/provision_cognito_users.sh)
- Arquitectura AWS: [`docs/architecture/aws-architecture-dev.md`](../architecture/aws-architecture-dev.md)
- ADR-018 (Cognito/Keycloak), ADR-032 (OIDC PKCE token en memoria), ADR-002 (blacklist JWT)
