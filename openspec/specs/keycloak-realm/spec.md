# Spec: keycloak-realm

> **Capability:** `keycloak-realm`
> **Origen:** `openspec/changes/bloque-2-auth-rbac/specs/keycloak-realm/spec.md` — única fuente
> que toca esta capability; su único bloque de operación es `## ADDED Requirements`.
> **Merge:** realizado al archivar `bloque-2-auth-rbac`. Copia literal de los requirements: no se
> reescribió, reordenó ni tradujo nada. El encabezado de operación delta
> `## ADDED Requirements` pasa a `## Requirements` porque este archivo ya no es un delta.
> **Secciones NO normativas de este archivo (son notas, NO requirements):** `Nota de testing` (antes de los requirements)

| Campo | Valor |
|-------|-------|
| Capability | `keycloak-realm` |
| Change | `bloque-2-auth-rbac` |
| Tarea roadmap | B2.1 |
| Trazabilidad proposal | §What Changes §1 — "Helm: Keycloak + realm de bootstrap" |
| Decisiones resueltas | G1 (Keycloak local / Cognito AWS); G2 (chart oficial `quay.io/keycloak` — ADR-018); G4 (import declarativo realm JSON) |
| ADR relacionados | ADR-011 (NO Bitnami), ADR-016 (Valkey), ADR-018 (chart Keycloak oficial) |
| Habilita | B2.3 (AuthPort/adaptador OIDC necesita issuer/JWKS de Keycloak), B2.4 (middleware), B6 (login frontend) |
| Modo testing | Infra declarativa — verificación vía `helm template` + `kubectl get` + pytest fixture (JWKS endpoint real) |

---

## Nota de testing

Esta capability es **infraestructura declarativa** (Helm/K8s). La verificación estática es `helm lint`/`helm template`. La verificación funcional es `kubectl get` contra el cluster local. Los escenarios de esta spec son verificables en CI/local via `kubectl`; NO requieren pytest. Los tests pytest de B2.7 consumen el realm pero no lo prueban directamente — verifican los tokens que emite.

---

## Requirements

### Requirement: keycloak-desplegado-y-gateado

Keycloak MUST desplegarse como template first-party del chart umbrella `charts/mobeats-kb` únicamente cuando `keycloak.enabled: true`. En `values-local-minimal.yaml` MUST configurarse `keycloak.enabled: false` para preservar recursos en entornos con RAM limitada (Windows/Docker Desktop). En `values-local.yaml` MUST configurarse `keycloak.enabled: true`. La imagen MUST ser `quay.io/keycloak/keycloak`, con la versión fijada en `values-local.yaml` bajo `keycloak.image.tag` (Keycloak NO es una dependencia de chart — ADR-018 confirmó que el proyecto no publica chart oficial; se despliega vía template propio sobre la imagen oficial), en cumplimiento de ADR-011 (NO Bitnami) y ADR-018.

#### Scenario: Keycloak habilitado levanta el pod

- **GIVEN** `helm upgrade --install mobeats-kb charts/mobeats-kb -f values-local.yaml` ejecutado con `keycloak.enabled: true`
- **WHEN** se espera a que el pod esté `Running`
- **THEN** `kubectl get pods -n mobeats-kb-local -l app.kubernetes.io/name=keycloak` muestra al menos 1 pod en estado `Running`
- _Verificación:_ `kubectl get pods -n mobeats-kb-local -l app.kubernetes.io/name=keycloak -o jsonpath='{.items[0].status.phase}'` retorna `Running`

#### Scenario: Keycloak deshabilitado no crea recursos

- **GIVEN** `helm upgrade --install mobeats-kb charts/mobeats-kb -f values-local-minimal.yaml` con `keycloak.enabled: false`
- **WHEN** se listan los pods del namespace
- **THEN** `kubectl get pods -n mobeats-kb-local -l app.kubernetes.io/name=keycloak` retorna `No resources found`
- _Verificación:_ `helm template mobeats-kb charts/mobeats-kb -f values-local-minimal.yaml | grep keycloak` NO produce recursos de tipo `Deployment`/`StatefulSet`

#### Scenario: imagen es la oficial quay.io/keycloak

- **GIVEN** el pod de Keycloak corriendo
- **WHEN** se inspecciona la spec del pod
- **THEN** `kubectl get pod -n mobeats-kb-local -l app.kubernetes.io/name=keycloak -o jsonpath='{.items[0].spec.containers[0].image}'` retorna una imagen con prefijo `quay.io/keycloak/keycloak:`
- _Verificación:_ el tag de versión coincide con el fijado en `values-local.yaml` bajo `keycloak.image.tag` (NO en `Chart.yaml` — Keycloak no es dependencia de chart, ADR-018)

---

### Requirement: realm-mobeats-importado-declarativamente

El realm `mobeats` MUST importarse en Keycloak mediante un archivo JSON declarativo versionado en el repositorio (patrón `--import-realm`, G4). El realm JSON MUST montarse via Secret o ConfigMap en el pod de Keycloak. El proceso de import MUST ser reproducible: ejecutar el chart en un cluster limpio MUST resultar en el mismo estado del realm sin intervención manual. El setup manual de la consola Keycloak MUST NOT ser el mecanismo de aprovisionamiento (R3 mitigado).

#### Scenario: realm mobeats existe en Keycloak tras el arranque

- **GIVEN** el pod de Keycloak en estado `Running` con el realm JSON montado
- **WHEN** se consulta la API de administración de Keycloak
- **THEN** `curl -sf http://keycloak:8080/realms/mobeats` retorna un JSON con `"realm": "mobeats"`
- _Verificación:_ `kubectl exec -n mobeats-kb-local <keycloak-pod> -- curl -sf http://localhost:8080/realms/mobeats | python3 -c "import sys,json; d=json.load(sys.stdin); assert d['realm']=='mobeats'"` retorna código 0

#### Scenario: realm JSON está versionado en el repositorio

- **GIVEN** el repositorio en el branch `2_auth_rbac`
- **WHEN** se busca el archivo de realm
- **THEN** existe un archivo `charts/mobeats-kb/realm/mobeats-realm.json` (o ruta equivalente bajo `charts/`) con contenido de realm Keycloak válido (contiene las claves `realm`, `clients`, `roles`)
- _Verificación:_ `python3 -c "import json; d=json.load(open('charts/mobeats-kb/realm/mobeats-realm.json')); assert all(k in d for k in ['realm','clients','roles'])"` retorna código 0

#### Scenario: helm template monta el realm JSON

- **GIVEN** `helm template mobeats-kb charts/mobeats-kb -f values-local.yaml` ejecutado
- **WHEN** se inspeccionan los recursos generados
- **THEN** existe un recurso de tipo `Secret` o `ConfigMap` con el realm JSON como dato; el `Deployment`/`StatefulSet` de Keycloak referencia ese recurso como volumen montado en la ruta de import (`/opt/keycloak/data/import/` o equivalente)
- _Verificación:_ `helm template ... | grep -A5 'import-realm'` muestra la referencia al volumen

---

### Requirement: cinco-roles-presentes-en-el-realm

El realm `mobeats` MUST declarar exactamente los 5 roles del PRD: `org_admin`, `project_manager`, `analyst`, `qa`, `viewer`. Estos roles MUST coincidir con los valores de `Role` en `domain/value_objects/enums.py`. No MUST existir roles con otros nombres que puedan confundir la matriz de permisos.

#### Scenario: los 5 roles del PRD están en el realm JSON

- **GIVEN** el archivo `charts/mobeats-kb/realm/mobeats-realm.json`
- **WHEN** se parsean los roles del realm
- **THEN** la lista de roles a nivel de realm incluye exactamente: `org_admin`, `project_manager`, `analyst`, `qa`, `viewer`
- _Verificación:_ `python3 -c "import json; d=json.load(open('charts/mobeats-kb/realm/mobeats-realm.json')); realm_roles={r['name'] for r in d.get('roles',{}).get('realm',[])}; expected={'org_admin','project_manager','analyst','qa','viewer'}; assert expected.issubset(realm_roles), f'Missing: {expected-realm_roles}'"` retorna código 0

#### Scenario: los nombres de rol coinciden con enums.py

- **GIVEN** el realm JSON y `apps/backend/src/mobeats_kb/domain/value_objects/enums.py`
- **WHEN** se comparan los roles del realm con los valores de `Role` (excluyendo `NONE`)
- **THEN** los 5 roles del realm (lowercase) coinciden exactamente con `[r.value for r in Role if r != Role.NONE]`
- _Verificación:_ test de consistencia incluido en `apps/backend/tests/unit/test_realm_roles_consistency.py` que carga el JSON del realm y compara con `Role`

---

### Requirement: clients-backend-y-frontend-configurados

El realm MUST incluir un **client confidencial** (`mobeats-backend`) para el backend y un **client público** (`mobeats-frontend`) para el frontend (B6). El client `mobeats-backend` MUST tener `serviceAccountsEnabled: true` y MUST tener autenticación de client habilitada — en el formato de import JSON el flag canónico es `publicClient: false` (la admin-console lo muestra como `clientAuthenticationEnabled: true`; ambos representan el mismo invariante: el client requiere secret). El client `mobeats-frontend` MUST tener `publicClient: true`. Los protocol mappers MUST proyectar `org_id`, `project_ids` y `roles` como claims del JWT (R4 mitigado).

#### Scenario: client confidencial mobeats-backend existe

- **GIVEN** el realm JSON en el repositorio
- **WHEN** se busca el client con `clientId: mobeats-backend`
- **THEN** el client existe con `"publicClient": false` y `"serviceAccountsEnabled": true`
- _Verificación:_ `python3 -c "import json; d=json.load(open('charts/mobeats-kb/realm/mobeats-realm.json')); client=[c for c in d['clients'] if c['clientId']=='mobeats-backend'][0]; assert not client['publicClient'] and client.get('serviceAccountsEnabled')"` retorna código 0

#### Scenario: client público mobeats-frontend existe

- **GIVEN** el realm JSON en el repositorio
- **WHEN** se busca el client con `clientId: mobeats-frontend`
- **THEN** el client existe con `"publicClient": true`
- _Verificación:_ `python3 -c "import json; d=json.load(open('charts/mobeats-kb/realm/mobeats-realm.json')); client=[c for c in d['clients'] if c['clientId']=='mobeats-frontend'][0]; assert client['publicClient']"` retorna código 0

#### Scenario: protocol mappers proyectan org_id, project_ids, roles al JWT

- **GIVEN** el realm JSON con el client `mobeats-backend` configurado
- **WHEN** se inspeccionan los `protocolMappers` del client
- **THEN** existen mappers para los tres claims custom: `org_id` (tipo `user-attribute`), `project_ids` (tipo `user-attribute`, multivaluado), `roles` (tipo mapper de roles del realm o claim custom)
- _Verificación:_ `python3 -c "import json; d=json.load(open(...)); client=[c for c in d['clients'] if c['clientId']=='mobeats-backend'][0]; mapper_claims={m.get('name') for m in client.get('protocolMappers',[])}; assert 'org_id' in mapper_claims and 'project_ids' in mapper_claims"` retorna código 0

---

### Requirement: slot-cognito-en-values-aws

`values-aws.yaml` MUST declarar `keycloak.enabled: false` y MUST incluir un slot comentado o con valores placeholder para el IdP externo (Cognito): `auth.issuer` y `auth.jwksUri`. El código de aplicación del adaptador OIDC MUST leer `issuer` y `jwksUri` exclusivamente de la configuración (valores inyectados por Helm), sin referenciar URLs de Keycloak directamente.

#### Scenario: values-aws tiene keycloak deshabilitado y slot de Cognito

- **GIVEN** `charts/mobeats-kb/values-aws.yaml`
- **WHEN** se parsea el YAML
- **THEN** `keycloak.enabled` es `false` y existe la clave `auth.issuer` con un valor de placeholder o comentario de Cognito (ej: `https://cognito-idp.<region>.amazonaws.com/<user-pool-id>`)
- _Verificación:_ `python3 -c "import yaml; d=yaml.safe_load(open('charts/mobeats-kb/values-aws.yaml')); assert not d.get('keycloak',{}).get('enabled',True) and 'issuer' in d.get('auth',{})"` retorna código 0
