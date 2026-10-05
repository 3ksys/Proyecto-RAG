# ADR-018 — Keycloak vía imagen oficial (no Bitnami, no codecentric, no Operator)

| Campo | Valor |
|-------|-------|
| ID | ADR-018 |
| Fecha | 2026-06-04 |
| Autores | Equipo Mobeats |
| Relacionado con | ADR-011, ADR-016, ADR-002 |
| Enmendado por | `identity-authz-and-areas` / ADR-038 (2026-08-24) — SÓLO las cláusulas que nombran a **Cognito** como IdP de nube y la que justifica `accessTokenLifespan: 900` con la **blacklist Valkey**. La decisión central —Keycloak vía imagen oficial para desarrollo LOCAL— **sigue plenamente vigente**. Ver las notas en §Decisión y §Consecuencias. |

## Estado: Decidido

## Contexto

El Bloque 2 (Auth & RBAC) necesita un Identity Provider (IdP) OIDC en local que:

1. Emita JWT firmados con un endpoint JWKS estándar (RS256), para que el `OIDCAuthAdapter` (B2.3) valide firma/`iss`/`aud`/`exp`/`nbf` sin conocer el IdP concreto.
2. Soporte los 5 roles del PRD (`org_admin`, `project_manager`, `analyst`, `qa`, `viewer`) y dos clients — uno confidencial para el backend (`mobeats-backend`) y uno público para el frontend (`mobeats-frontend`, B6).
3. Sea **reproducible**: el realm debe vivir como código en el repositorio (realm-as-code), no como un setup manual de consola (R3).

El criterio de selección de charts/imágenes es **no negociable** y heredado de ADR-011/ADR-016: **las fuentes deben tener actualizaciones de seguridad activas; NO se construye sobre `bitnamilegacy`**. Esto pesa el doble acá: el IdP es la pieza **más sensible** de seguridad de toda la plataforma — comprometerlo es comprometer todo el control de acceso.

La decisión-gate G1 fija **Keycloak en local** y **Amazon Cognito en AWS** (ambos OIDC, abstraídos detrás de `AuthPort` — el código de aplicación no conoce el IdP). G2 resolvía qué chart/imagen de Keycloak usar.

**Hallazgo durante el apply (R-new1 resuelto):** el proyecto Keycloak **no publica un chart Helm oficial**. El design había asumido un chart en `charts.jboss.org`, pero al verificar se confirmó que los maintainers de Keycloak **declinaron explícitamente** hostear un sucesor del chart de Bitnami dentro del proyecto core (keycloak/keycloak issue #42143 y discussion #42170: *"we are highly unlikely to do that as part of the core project"*). El **único artefacto oficial** que el proyecto Keycloak mantiene es la **imagen de contenedor** `quay.io/keycloak/keycloak` (estable más reciente verificada: `26.5.0`, enero 2026).

## Decisión

**Desplegar Keycloak en local mediante un template first-party del chart umbrella, usando la imagen OFICIAL `quay.io/keycloak/keycloak` directamente.** NO se declara una dependencia de chart externo.

Concretamente:

- **Imagen:** `quay.io/keycloak/keycloak:26.5.0` (pin explícito en `values-local.yaml` bajo `keycloak.image`; `:latest` prohibido por convención).
- **Mecanismo de deploy:** templates propios en `charts/mobeats-kb/templates/` (`keycloak-deployment.yaml`, `keycloak-service.yaml`, `keycloak-realm-configmap.yaml`) — **el mismo modelo first-party-template-sobre-artefacto-upstream-oficial que B1 usa para el `Cluster` CR de CloudNativePG** (ADR-011). El chart umbrella envuelve el artefacto oficial; no delega en un chart de terceros de procedencia incierta.
- **Modo:** `start --import-realm`, single replica, sin HA. Posture dev: `KC_HTTP_ENABLED=true`, `KC_HOSTNAME_STRICT=false`, admin bootstrap dev. **Este modo dev es SOLO LOCAL** (ver Consecuencias) — sin TLS ni hostname-strict, con admin descartable. NO debe arrastrarse a ningún entorno no-local.
- **Persistencia:** base de datos `keycloak` **dedicada** dentro del Postgres CloudNativePG de B1 (`mobeats-kb-postgres-rw:5432/keycloak`), creada declarativamente vía `bootstrap.initdb.postInitSQL` del `Cluster` CR (corre en la DB `postgres`, donde `CREATE DATABASE`/`CREATE ROLE` son válidos — a diferencia del `postInitApplicationSQL` que B1 usa para la extensión `vector` dentro de `mobeats_kb`, gotcha de ADR-017). Sin pod de DB extra.
- **Realm:** `mobeats` por **import declarativo de JSON versionado** en `charts/mobeats-kb/realm/mobeats-realm.json`, montado en el pod vía ConfigMap en `/opt/keycloak/data/import/`. El secret del client confidencial NUNCA se commitea: el JSON usa el placeholder `${KC_API_CLIENT_SECRET}`, que Keycloak resuelve en runtime desde una variable de entorno alimentada por el Secret `mobeats-kb-keycloak-secret`.
- **Audience canónico:** el `clientId` del client confidencial en el realm JSON, `auth.audience` en los `values`, y el `expected_audience` del `OIDCAuthAdapter` son **todos** `mobeats-backend`, end-to-end. Regla dura: si divergen, los tokens reales se rechazan (R1).
- **Gating:** `keycloak.enabled: true` en `values-local.yaml`; `false` en `values-local-minimal.yaml` (RAM Windows — R5); `false` en `values-aws.yaml` (en AWS el IdP es Cognito, no Keycloak).

  > **2026-08-24 (`identity-authz-and-areas` / ADR-038):** **Keycloak sigue siendo el IdP de
  > desarrollo LOCAL y esta decisión NO está superseded.** Verificado hoy:
  > `charts/mobeats-kb/values-local.yaml:75-76` mantiene `keycloak.enabled: true`, el default de
  > `oidc_issuer` en `apps/backend/src/mobeats_kb/api/settings.py:74` sigue siendo
  > `http://mobeats-kb-keycloak:8080/realms/mobeats`, y el chart sigue embarcando
  > `keycloak-deployment.yaml`, `keycloak-service.yaml`, `keycloak-realm-configmap.yaml` y
  > `realm/mobeats-realm.json`.
  >
  > Lo que cambió es **el IdP de nube, no el local**: donde este ADR dice **Cognito** hay que
  > leer **Google Workspace**. Cognito fue un IdP intermedio y quedó retirado **como IdP**:
  > en el chart sobrevive sólo comentado, a propósito, porque es el rollback
  > (`charts/mobeats-kb/values-dev.yaml:151-157`). **Ojo, el user pool NO está desmantelado:**
  > `infra/terraform/main.tf:80-87` sigue declarando un `module "cognito"` **activo y sin
  > comentar**, con sus outputs exportados (`infra/terraform/outputs.tf:59,64,69,99`) y un
  > script de provisioning vivo (`scripts/provision_cognito_users.sh`). O sea: el plano de
  > infraestructura todavía crea Cognito aunque ningún código de backend ni de frontend lo
  > use. Es deuda de infra, no de este ADR, y queda anotada acá sólo para que nadie lea
  > "Cognito retirado" como "Cognito borrado". El perfil de nube vigente es
  > `charts/mobeats-kb/values-dev.yaml:85` (`issuer: https://accounts.google.com`), un perfil
  > que **no existía** cuando se escribió este ADR y que también lleva
  > `keycloak.enabled: false` (`values-dev.yaml:199-200`). Todas las menciones de Cognito de
  > este documento —en §Contexto, acá, en `sslRequired`, en §Consecuencias y en la alternativa
  > del Operator— son **históricas** y se conservan sin editar: son el registro de la
  > decisión-gate G1 tal como se tomó. La propiedad que las sostenía —"agnóstico al IdP,
  > el `OIDCAuthAdapter` no cambia, sólo `issuer`/`jwksUri`/`audience` en values"— es
  > justamente la que hizo posible el swap a Google. Decisión vigente: ADR-038.
- **Hardening de seguridad del realm (audit Fase 8):**
  - `directAccessGrantsEnabled: false` en AMBOS clients. El Resource Owner Password Credentials grant (ROPC) es un anti-patrón OAuth2 (deprecado en OAuth 2.1: maneja usuario+password directo, sin consentimiento ni MFA) y **no tiene consumidor en el repo** — los tests de B2.7 firman tokens con una clave RSA propia e interceptan el JWKS (`pytest-httpx`), NO usan password grant; el backend-a-sí-mismo usa `client_credentials` (`serviceAccountsEnabled: true`); el login de usuarios va por authorization code flow (`standardFlowEnabled`). Habilitar ROPC sería superficie de fuerza bruta sobre el token endpoint sin caso de uso.
  - `fullScopeAllowed: false` en AMBOS clients (least privilege). Los protocol mappers custom (`org_id`/`project_ids`/`roles_json`/`audience`) están declarados a nivel client y se siguen emitiendo igual — `fullScopeAllowed` solo controla el **role scope mapping** (qué roles realm viajan en el token), no los mappers custom. Reduce el blast radius si un token del client público se filtra (XSS en la SPA).
  - `bruteForceProtected: true` a nivel realm — cierra la superficie de fuerza bruta del login por email/password.
- **`sslRequired: "none"` es LOCAL-ONLY (igual que `KC_HOSTNAME_STRICT=false` y `KC_HTTP_ENABLED=true`).** El formato de import JSON de Keycloak NO admite comentarios inline, por eso esta nota vive acá: `sslRequired: "none"` desactiva la exigencia de TLS y es coherente con la posture dev sin TLS de local. **NO debe arrastrarse a ningún entorno expuesto.** En AWS NO aplica — el IdP es Cognito (este realm no se usa en AWS), y `auth.issuer` en `values-aws.yaml` es `https://`.

## Consecuencias

- (+) La imagen está mantenida por el propio proyecto Keycloak con updates de seguridad activos → cumple el criterio no-negociable de ADR-011/016 para la pieza más sensible de la plataforma.
- (+) Import declarativo de realm out-of-the-box (`--import-realm`) → realm reproducible y revisable en code review (mitiga R3). Un cluster limpio resulta en el mismo estado del realm sin intervención manual.
- (+) Cero dependencia de un chart de terceros de procedencia/mantenimiento inciertos. El template first-party es propiedad del equipo, igual que el resto del chart umbrella.
- (+) Reutiliza el Postgres de B1 (base `keycloak` dedicada) → sin pod de base de datos extra, menor presión de RAM.
- (+) Agnóstico al IdP: en AWS se apaga Keycloak y se apunta a Cognito; el `OIDCAuthAdapter` no cambia (solo `issuer`/`jwksUri`/`audience` en values — R6).
- (−) El equipo mantiene el template de deploy de Keycloak (Deployment/Service/ConfigMap) en lugar de heredar uno de upstream. Es código YAML simple y acotado; el costo es bajo y el control total.
- (−) Keycloak es JVM (pesado) → `keycloak.enabled: false` en el perfil minimal por RAM (R5); el perfil full requiere una máquina con RAM holgada.
- (−) El `postInitSQL` corre una sola vez al bootstrap del PGDATA (R-new2): en cluster limpio alcanza, pero si el `Cluster` de B1 ya está bootstrapeado la base `keycloak` debe crearse out-of-band (psql/Job idempotente) o re-bootstrapear el PGDATA local (datos dev descartables). Documentado en `postgres-cluster.yaml`.
- (−) El `kid`/JWKS de Keycloak rota → el adapter debe manejar rotación (cubierto en el diseño §2.2: cache con refresh ante `kid` desconocido).
- (decisión) `accessTokenLifespan: 900` (15 min) — borde superior del rango razonable (5–15 min), declarado UNA sola vez a nivel realm (se eliminó el override duplicado `attributes.access.token.lifespan` del client para evitar drift de fuente-de-verdad). La ventana de exposición de un token robado es exactamente este lifespan, PERO la revocación efectiva (logout) NO depende de él: el `OIDCAuthAdapter` consulta la blacklist Valkey fail-closed en cada request (AD-002), así que un token revocado se rechaza al instante. Se mantiene 900 (no 300) porque el `ssoSessionIdleTimeout: 1800` cubre la UX de refresh y la blacklist ya cubre la revocación; es un trade-off consciente, no un descuido.

  > **2026-08-24 (ADR-038) — OJO, la justificación de arriba ya no se sostiene tal cual.**
  > El texto original se conserva a propósito (es el registro de por qué se eligió 900), pero
  > **la premisa que lo sostenía desapareció**: ya no hay blacklist Valkey ni consulta
  > fail-closed en cada request. `BlacklistPort`, `ValkeyBlacklistAdapter`,
  > `AuthPort.revoke(jti, exp)` y `POST /auth/logout` fueron **eliminados** del código.
  >
  > La garantía de revocación **no se perdió, cambió de mecanismo**, y sigue siendo efectiva
  > en el próximo request: `users.status` y `users.tokens_valid_from` se comparan en
  > `PostgresIdentityAdapter.resolve`
  > (`apps/backend/src/mobeats_kb/infrastructure/persistence/postgres/identity_adapter.py:248,270`),
  > que corre en cada request protegido con **cualquier** IdP — también con el Keycloak local.
  > El fail-closed también se conserva y cambia de sujeto: antes "si Valkey no responde, 401";
  > ahora "si Postgres no responde durante la resolución de identidad, 401".
  >
  > Consecuencia concreta para quien lea esta línea buscando el estado actual: `900` sigue
  > siendo el valor del realm local, y sigue siendo defendible — pero **por la revocación en
  > Postgres, no por una blacklist que ya no existe**. Lo que SÍ se perdió es la granularidad
  > "revocar exactamente este token": `tokens_valid_from` invalida todos los tokens emitidos
  > antes de ese instante. Y el logout del propio usuario dejó de tener efecto server-side
  > inmediato (es client-side only), así que en la ventana de estos 900 segundos un token
  > robado antes del logout sigue siendo válido salvo que un admin intervenga. Ver
  > §Consecuencias de ADR-038, que documenta ese tradeoff explícitamente.
  >
  > **2026-10-05 (`sesion-multipestana-y-proyectos-admin`):** el párrafo anterior quedó
  > desactualizado en lo que dice del logout. El logout del propio usuario vuelve a tener
  > efecto server-side: `DELETE /auth/session` sube su `tokens_valid_from`, así que un token
  > robado antes del logout deja de valer en cuanto el revoke llega al backend. Ver el
  > addendum D3 de ADR-038.

## Alternativas descartadas

### Chart de Bitnami para Keycloak

El path histórico "default" para Keycloak en Kubernetes. **Descartado por seguridad** — en 2025 Bitnami movió su catálogo gratuito al repositorio `bitnamilegacy` sin garantías de parches de seguridad (mismo motivo que ADR-011 y ADR-016). Construir el IdP — la pieza MÁS sensible de seguridad de la plataforma — sobre imágenes sin parches es inaceptable. Verificable: `grep -ri bitnami charts/` no declara ninguna dependencia, imagen ni repo de Bitnami (las menciones existentes son negaciones explícitas: "NOT Bitnami").

### Chart de codecentric (`keycloak` / `keycloakx`)

El chart comunitario más conocido tras la salida de Bitnami. El `keycloakx` moderno incluso usa por default la imagen oficial `quay.io/keycloak/keycloak` y soporta `--import-realm`. **Descartado** para no acoplar la pieza más sensible a un chart de un tercero cuyo mantenimiento y cadencia de releases no controlamos, y para mantener un único modelo de deploy coherente con B1 (template first-party sobre artefacto oficial). Queda como candidato de respaldo si en el futuro se prefiere delegar el deploy en un chart upstream: en ese caso se exigiría que use la imagen oficial `quay.io/keycloak/keycloak` y se re-evaluaría su estado de mantenimiento (el chart viejo `keycloak` basado en Wildfly SÍ está legacy; el `keycloakx` Quarkus está activo — no confundirlos).

### Keycloak Operator

Un Operator (CRDs + controller) se justifica para alta disponibilidad, clustering y gestión de ciclo de vida en producción. Para un single-node de desarrollo local es **over-engineering**: agrega CRDs y un controller sin beneficio real — el mismo criterio con el que ADR-016 descartó el Valkey-operator. Se reservaría para HA en EKS, pero en AWS usamos **Cognito** (G1), no Keycloak-en-EKS → el Operator queda fuera de scope.

### DB embebida H2 / `start-dev`

`start-dev` con H2 en memoria/fichero no persiste realm/sesiones entre reinicios del pod salvo un PVC dedicado, reintroduce el problema de "no reproducible" y no ejercita el path Postgres que sí usaríamos en cualquier entorno real. Descartado a favor de la base `keycloak` dedicada en el Postgres CNPG de B1.
