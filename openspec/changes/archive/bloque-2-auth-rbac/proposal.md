# Proposal — Bloque 2: Auth & RBAC

| Campo | Valor |
|-------|-------|
| Change ID | `bloque-2-auth-rbac` |
| Estado | Draft (proposal) |
| Fase del roadmap | Bloque 2 de 9 (B0–B8) |
| Modo SDD | hybrid (openspec + engram) |
| Fecha | 2026-06-03 |
| Branch | `2_auth_rbac` |
| Depende de | **B1** (Valkey corriendo → blacklist JWT; Postgres+pgvector → tablas usuarios/roles/proyectos con RLS) |
| Habilita | **B3** (endpoints protegidos por middleware + RBAC), **B6** (login OIDC del frontend) |

---

## Why

El PRD define un sistema **multi-tenant con RBAC por proyecto**: un usuario pertenece a una organización (`org_id`) y tiene un rol distinto en cada proyecto (`org_admin`, `project_manager`, `analyst`, `qa`, `viewer`). Sin esta capa, **ningún endpoint de negocio de B3 puede protegerse** y el aislamiento entre organizaciones/proyectos no existe. B2 es por lo tanto bloqueante de B3 (endpoints reales) y B6 (login del frontend).

B1 dejó el sustrato listo, pero **inerte para auth**:
- **Valkey** corriendo (`mobeats-kb-valkey:6379`) → es la blacklist de JWT que exige AD-002, pero hoy nadie escribe ni consulta `jti` ahí.
- **Postgres+pgvector** corriendo (`mobeats-kb-postgres-rw:5432`, base `mobeats_kb`) → sustrato para las tablas de usuarios/roles/proyectos con Row-Level Security, pero esas tablas no existen aún.
- El chart umbrella tiene el patrón de dependencias gateadas (`condition: <dep>.enabled`) y el swap `values-{local,aws}`. **Keycloak no es dependencia todavía.**

En el código, B0 dejó los **contratos vacíos** que B2 implementa:
- `ports/auth_port.py` — `AuthPort` ABC con `verify_token()` y `revoke()`, y el dataclass `Claims` (`sub, org_id, project_ids[], roles{}, jti, exp`). **Sin adaptador.**
- `application/services/rbac.py` — `RbacService.authorize()` con la matriz de permisos ya escrita pero el método con `pass # Implementation in B2`.
- `domain/entities/user.py`, `project_role.py`, `value_objects/enums.py` (`Role` con los 5 roles + `NONE`). **Dominio listo, sin persistencia ni wiring.**

**B2 convierte estos contratos vacíos en una capa de autenticación y autorización funcional**: despliega el IdP OIDC (Keycloak local), implementa el adaptador que valida firma vía JWKS y consulta la blacklist, completa el `RbacService`, conecta todo en un middleware, y deja la revocación efectiva en menos de un request (AD-002).

A diferencia de B1 (infraestructura declarativa), **B2 es CÓDIGO de aplicación** y se desarrolla con **Strict TDD real** (ver sección dedicada).

---

## What Changes

B2 materializa las 7 tareas del roadmap §4 (B2.1–B2.7):

### 1. Helm: Keycloak + realm de bootstrap (B2.1)
Agregar Keycloak como **dependencia nueva del chart umbrella**, gateada por `keycloak.enabled` (false en `values-local-minimal.yaml` por RAM; true en `values-local.yaml`). Provisionar un **realm declarativo** (`mobeats`) con: los 5 roles del PRD (`org_admin`, `project_manager`, `analyst`, `qa`, `viewer`), un client confidencial para el backend y un client público para el frontend (B6), y mappers que proyecten `org_id`, `project_ids[]` y `roles{}` a los claims del JWT. El chart de Keycloak es una **decisión-gate** (ver ADR-018 abajo: chart oficial de Keycloak, NO Bitnami).

### 2. Resolver AD-002 y documentarlo como ADR (B2.2)
**Ya decidido** (ADR-002, en repo): tokens de vida corta (~15 min) + blacklist en Redis/Valkey indexada por `jti`, con TTL = tiempo restante hasta `exp`, política **fail-closed**. B2 lo **incorpora**, no lo re-litiga. Esta tarea queda satisfecha por el ADR existente; B2.6 lo implementa.

### 3. AuthPort + adaptador OIDC (B2.3)
Implementar el adaptador concreto de `AuthPort` (el ABC ya existe). `verify_token()`: descargar y cachear el **JWKS** del IdP, validar firma + `exp`/`iss`/`aud`, decodificar a `Claims`. Funciona idéntico contra Keycloak (local) y Cognito (AWS) — solo cambian issuer/JWKS URL vía values. El dominio no importa ningún SDK de IdP (regla de oro del roadmap §1.1).

### 4. Middleware de validación de JWT (B2.4)
Middleware (FastAPI dependency / ASGI) que en cada request protegido: extrae el bearer token → `AuthPort.verify_token()` → si firma/expiración inválida o `jti` en blacklist → **401**. Inyecta `Claims` en el contexto del request para el RBAC downstream.

### 5. RBAC service: chequeo por recurso (B2.5)
Completar `RbacService.authorize(claims, action, project_id)` (hoy `pass`): verificar que el usuario es **miembro del proyecto** (vía `project_ids[]` del claim) y que su `role` en ese proyecto habilita la `action` (matriz `_PERMISSIONS` ya definida). Sin permiso → **403**. Lógica pura, sin I/O, totalmente unit-testable.

### 6. Mecanismo de revocación según AD-002 (B2.6)
Adaptador de blacklist sobre Valkey: `AuthPort.revoke(jti, exp)` inserta `jti` con TTL = `exp - now`; `verify_token()` consulta su existencia. **Fail-closed**: si Valkey no responde, se rechaza el request. Modela el `BlacklistPort`/cliente Valkey detrás del puerto.

### 7. Tests (B2.7) — Strict TDD
- **Unit**: matriz RBAC (cada rol × acción), decodificación/validación de `Claims`, lógica de blacklist (TTL, presencia).
- **Integration** (pytest): token válido → pasa; token expirado → 401; token revocado (jti en blacklist) → 401; rol sin permiso en proyecto → 403; usuario sin membresía al proyecto → 403; Valkey caído → fail-closed (rechaza).

### Multi-tenancy y RLS (sustrato de persistencia)
Definir las tablas de usuarios/roles/proyectos en Postgres (mapeo de `User`, `ProjectRole`) con **Row-Level Security por `org_id`/`project_id`**, alineado al PRD. (Alcance exacto del schema RLS — ver decisión-gate de modelo de roles/RLS; el detalle fino de tablas de chunks es de B3.)

### Entregable
Un request con JWT válido pasa al handler; sin permiso de proyecto → **403**; token revocado → **401**. `AuthPort` queda agnóstico (Keycloak local / Cognito AWS sin cambiar código), con el slot externo en `values-aws.yaml`.

---

## Out of Scope

Para mantener B2 acotado y verificable, **NO** entra:

- **Lógica de ingesta / RAG / endpoints de negocio reales** (FastAPI handlers, parsers, query) → **B3+**. B2 entrega el middleware + RBAC que esos endpoints consumirán, no los endpoints.
- **UI de login** → **B6**. B2 deja el client OIDC y el realm listos para que B6 los consuma; la pantalla de login es B6.
- **Deploy AWS / Cognito real** → **B8**. B2 deja el `AuthPort` agnóstico y `values-aws.yaml` con el slot del IdP externo (issuer/JWKS de Cognito), sin desplegar nada en AWS.
- **Embeddings / Ollama** → **B4**. **Frontend** → **B6**. **Observabilidad / SigNoz** → **B7**.
- **External Secrets Operator → AWS Secrets Manager** → **B8**. En local, los secrets del realm/clients son K8s Secrets planos (patrón de B1).
- **Schema completo de chunks y RLS de datos de aplicación** → **B3**. B2 solo modela usuarios/roles/proyectos y su aislamiento por org/project.

---

## Módulos y servicios afectados

| Artefacto | Acción |
|-----------|--------|
| `charts/mobeats-kb/Chart.yaml` | Agregar dependencia de Keycloak (chart oficial, `condition: keycloak.enabled`) |
| `charts/mobeats-kb/values-local.yaml` | Sección keycloak (enabled: true), import del realm, clients, credenciales dev |
| `charts/mobeats-kb/values-local-minimal.yaml` | keycloak `enabled: false` (RAM Windows) |
| `charts/mobeats-kb/values-aws.yaml` | Slot del IdP externo (issuer/JWKS de Cognito), keycloak `enabled: false` |
| `charts/mobeats-kb/templates/` | Secret/ConfigMap del realm import + credenciales del client backend |
| `apps/backend/src/mobeats_kb/infrastructure/auth/` (nuevo) | Adaptador OIDC de `AuthPort` (JWKS) + adaptador de blacklist Valkey |
| `apps/backend/src/mobeats_kb/application/services/rbac.py` | Implementar `RbacService.authorize()` (hoy `pass`) |
| `apps/backend/src/mobeats_kb/infrastructure/http/` (nuevo) | Middleware de validación de JWT (inyecta `Claims`) |
| `apps/backend/src/mobeats_kb/infrastructure/persistence/` (nuevo) | Tablas + RLS usuarios/roles/proyectos (mapeo `User`/`ProjectRole`) |
| `apps/backend/tests/` | Unit + integration tests (B2.7) |
| `docs/adr/ADR-018-keycloak-official-chart.md` | ADR nuevo: chart de Keycloak (NO Bitnami) |

---

## Trazabilidad al PRD

B2 implementa el **modelo de seguridad** del PRD:

- **Roles del PRD** (`org_admin`, `project_manager`, `analyst`, `qa`, `viewer`) → ya modelados en `Role` (enums.py); B2 los proyecta a claims del JWT (realm Keycloak) y los hace efectivos en `RbacService`.
- **Multi-tenancy** → aislamiento por `org_id`/`project_id` vía RLS en Postgres + scoping de `project_ids[]` en los claims.
- **OIDC agnóstico** (roadmap §1.2: Keycloak local ↔ Cognito AWS, ambos OIDC) → el `AuthPort` abstrae el IdP; el código de app no cambia entre entornos.
- **AD-002** (revocación JWT) → blacklist en Valkey (entregado por B1), fail-closed, tokens de vida corta.
- **Habilita B3** (endpoints protegidos por el middleware + RBAC) y **B6** (login OIDC).

---

## Plan de rollback

B2 mezcla **infra declarativa (Keycloak)** y **código de aplicación**:

- **Keycloak (Helm)**: `keycloak.enabled: false` + `helm upgrade` lo desactiva sin tocar el resto del chart (patrón de dependencia gateada de B1). `helm rollback mobeats-kb <rev>` revierte si hace falta.
- **Código (adaptadores/middleware/RBAC)**: `git revert` de los commits del branch `2_auth_rbac`. Como B3 aún no existe, ningún endpoint de negocio depende todavía del middleware → revertir B2 no rompe funcionalidad de usuario.
- **Tablas/RLS**: las migraciones de usuarios/roles/proyectos son aditivas; rollback = down-migration. Sin datos de producción (entorno local/dev).
- **Aditivo respecto a B1**: si B2 falla, se vuelve al estado de B1 (infra de datos viva, sin auth) sin afectar nada.

---

## Strict TDD en B2 (CÓDIGO de aplicación — opuesto a B1)

**B1 era infraestructura declarativa** (Helm/K8s) y "testear" significaba `helm lint`/`template` + smoke de conectividad. **B2 es lo OPUESTO: es código de aplicación de Python** (adaptador OIDC, `RbacService`, middleware, blacklist). Por lo tanto **Strict TDD está ACTIVO en sentido pleno**:

1. **Unit tests primero (RED → GREEN → REFACTOR)** sobre la lógica pura: matriz RBAC (rol × acción × membresía), decodificación/validación de `Claims`, lógica de TTL/presencia en blacklist. Esta lógica es pura (sin I/O) y debe alcanzar cobertura alta.
2. **Integration tests** con pytest para el flujo end-to-end: válido→pasa, expirado→401, revocado→401, sin rol→403, sin membresía→403, Valkey caído→fail-closed. Usar fixtures de tokens firmados (clave de test) y un Valkey de test (o fake) según defina `sdd-design`.
3. El test runner del proyecto (pytest) corre en cada ciclo. `sdd-apply` **NO** debe caer a Standard Mode: escribe el test que falla, luego el código que lo hace pasar.

Esto debe quedar explícito en `design.md` y `tasks.md` para que `sdd-apply` aplique TDD estricto (a diferencia de B1).

---

## Riesgos

| # | Riesgo | Severidad | Mitigación |
|---|--------|-----------|------------|
| R1 | **Validación de firma JWT mal implementada** (no se valida `aud`/`iss`, se acepta `alg: none`, JWKS no cacheado/rotado) → bypass de auth | **Alta** | Validar firma + `exp` + `iss` + `aud` explícitamente; rechazar `alg` simétricos/none; cachear JWKS con refresh ante `kid` desconocido; cubrir con tests negativos (token con alg none, aud incorrecto) |
| R2 | **Fail-open accidental en la blacklist** (excepción al consultar Valkey se traga y se permite el request) → token revocado sigue válido | **Alta** | Implementar fail-closed explícito (AD-002): cualquier error de Valkey → 401; test dedicado "Valkey caído → rechaza" |
| R3 | **Realm de Keycloak no reproducible** (setup manual en la consola) → entorno no versionado, "funciona en mi máquina" | **Alta** | Import declarativo de realm JSON versionado en el repo (ver decisión-gate realm bootstrap); el realm se aplica en el arranque del pod |
| R4 | **Claims mal mapeados** (`org_id`/`project_ids[]`/`roles{}` no llegan al JWT desde Keycloak) → RBAC sin datos para autorizar | Media | Configurar protocol mappers del client en el realm import; integration test que verifica los claims presentes en el token emitido |
| R5 | **Keycloak pesado para Docker Desktop (Windows)** sumado a los 4 servicios de B1 | Media | `keycloak.enabled: false` en `values-local-minimal.yaml`; perfil full solo en `values-local.yaml`; resources acotados; documentar RAM mínima |
| R6 | **Acoplamiento al IdP** (código importa cliente específico de Keycloak fuera del adaptador) → rompe la agnosticidad Cognito | Media | Todo lo específico del IdP vive detrás del adaptador de `AuthPort`; el dominio/aplicación solo conoce `Claims`; revisar en `sdd-verify` |
| R7 | **RLS mal configurada** (políticas que no filtran por `org_id`/`project_id`, o `BYPASSRLS` del owner) → fuga entre tenants | **Alta** | Políticas RLS explícitas por `org_id`/`project_id`; conectar la app con un rol sin BYPASSRLS; test de aislamiento entre dos orgs |
| R8 | **Decisiones-gate sin resolver** (chart Keycloak, modelo roles/RLS, realm bootstrap) bloquean B2.1 | Media | Resolver las 4 decisiones-gate al inicio de B2 (ver sección abajo); recomendaciones provistas |

---

## Decisiones incorporadas y decisiones-gate a resolver

### Ya decidido (heredado)
| ADR | Decisión |
|-----|----------|
| ADR-002 | Revocación JWT: tokens de vida corta (~15 min) + blacklist en Redis/Valkey por `jti`, TTL hasta `exp`, **fail-closed**. B2 lo implementa, NO lo re-litiga. |
| ADR-016 | Valkey (Linux Foundation, protocolo Redis, NO Bitnami) como cache/cola/blacklist. La blacklist de B2 corre sobre este Valkey. |
| ADR-011 | Charts oficiales con security updates activos; **NO Bitnami**. Aplica al criterio del chart de Keycloak. |
| ADR-001 | Backend Python + FastAPI → el middleware/adaptadores son código Python. |

### Decisiones-gate que B2 DEBE resolver (input del equipo)

**G1 — Identidad: Keycloak (local) vs Cognito (AWS)**
- Ambos hablan **OIDC**; el `AuthPort` abstrae el IdP, el código de app no cambia entre entornos (regla de oro §1.1).
- **Recomendación: Keycloak para local/dev** (Helm in-cluster, controlado por nosotros, sin costo ni dependencia de AWS para desarrollar) y **Cognito para AWS** (B8, solo swap de values: issuer/JWKS URL). B2 implementa y prueba contra Keycloak; deja `values-aws.yaml` con el slot externo de Cognito. **Acción de gate**: confirmar que el equipo acepta Keycloak como IdP local y Cognito como target AWS (no Keycloak-en-EKS).

**G2 — Chart de Keycloak (será ADR-018)**
- Opciones: (A) **chart/imagen oficial de Keycloak** (`quay.io/keycloak/keycloak`, comunidad Keycloak/CNCF-adjacent); (B) **Keycloak Operator** oficial; (C) ~~Bitnami~~ / ~~codecentric (legacy)~~.
- **REGLA dura (ADR-011/ADR-016): NO Bitnami** ni charts sin security updates activos.
- **Recomendación: (A) imagen/chart oficial de Keycloak (`quay.io/keycloak`)**. Razones: (1) mantenido por el proyecto upstream con updates de seguridad activos (coherente con ADR-011/016); (2) más liviano que el Operator para un single-node local; (3) soporta import declarativo de realm out-of-the-box. El **Operator (B)** se reserva para AWS/EKS si hiciera falta HA (B8) — over-engineering para local. **Documentar como ADR-018.** **Acción de gate**: confirmar disponibilidad del chart oficial / fijar la imagen `quay.io/keycloak` y su versión al inicio de B2.

**G3 — Modelo de roles y multi-tenancy (claims ↔ RLS)**
- Los 5 roles del PRD ya están en `Role` (enums.py) y son **scoped a proyecto** (no globales), confirmado por la entidad `ProjectRole`.
- **Recomendación**:
  - **En el JWT**: `org_id` (claim único string), `project_ids[]` (lista de proyectos a los que el usuario tiene acceso) y `roles{}` (mapa `project_id → role`). Esto matchea exactamente el dataclass `Claims` ya existente.
  - **En Postgres**: tablas `users`, `projects`, `project_roles` con **RLS por `org_id` y `project_id`**; la app conecta con un rol **sin BYPASSRLS** y setea `SET app.current_org_id` / `app.current_project_ids` por sesión/transacción desde los claims del middleware.
  - **Autorización**: el `RbacService` usa los claims (membresía + rol) para el chequeo en aplicación; RLS es la **segunda línea de defensa** a nivel datos. Defensa en profundidad.
- **Acción de gate**: confirmar la forma exacta de `roles{}` (mapa por proyecto) y el mecanismo de propagación de `org_id`/`project_ids` a las políticas RLS (session GUC vs rol por tenant). El detalle se formaliza en `sdd-design`.

**G4 — Bootstrap del realm de Keycloak**
- Opciones: (A) **import declarativo de realm JSON** versionado en el repo (Keycloak lo importa al arrancar, `--import-realm`); (B) setup manual en la consola; (C) provisioning vía Terraform provider / scripts de admin API.
- **Recomendación: (A) realm JSON declarativo versionado**. Razones: (1) reproducible y revisable en code review (mitiga R3); (2) idéntico patrón "infra como código" del roadmap §1.1; (3) el realm (roles, clients, mappers) vive como artefacto en el repo y se aplica en el arranque del pod vía Secret/ConfigMap montado. El **setup manual (B)** queda descartado por no versionable. **Terraform (C)** se considera para AWS (B8) si el realm se gestiona fuera del chart. **Acción de gate**: confirmar el enfoque de import declarativo y dónde vive el realm JSON (`charts/.../realm/` montado por Secret/ConfigMap).

> G2 (chart Keycloak) debe quedar registrado como **ADR-018** una vez resuelto, antes de cerrar B2.

---

## Próximo paso

`/sdd-spec` y `/sdd-design` para `bloque-2-auth-rbac`:
- **Spec**: requisitos Given/When/Then (RFC 2119) — token válido→pasa, expirado→401, revocado→401, rol insuficiente→403, sin membresía de proyecto→403, fail-closed ante Valkey caído, aislamiento RLS entre orgs, claims (`org_id`/`project_ids[]`/`roles{}`) presentes y validados.
- **Design**: resolver formalmente G2 (ADR-018 chart Keycloak), G3 (modelo claims↔RLS) y G4 (realm bootstrap); definir la estructura del adaptador OIDC (JWKS cache/rotación), el adaptador de blacklist Valkey (fail-closed), el contrato del middleware, las tablas + políticas RLS, y la **estrategia de testing Strict TDD** (fixtures de tokens firmados, Valkey de test/fake). Dejar explícito que B2 usa TDD pleno (opuesto a B1).
- Luego `/sdd-tasks` para el checklist B2.1–B2.7.
