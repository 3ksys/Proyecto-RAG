# Spec: secrets-config

> **Capability:** `secrets-config`
> **Origen:** `openspec/changes/bloque-1-infraestructura-k8s/specs/secrets-config/spec.md` — única fuente
> que toca esta capability; su único bloque de operación es `## ADDED Requirements`.
> **Merge:** realizado al archivar `bloque-1-infraestructura-k8s`. Copia literal de los requirements: no se
> reescribió, reordenó ni tradujo nada. El encabezado de operación delta
> `## ADDED Requirements` pasa a `## Requirements` porque este archivo ya no es un delta.
> **Secciones NO normativas de este archivo (son notas, NO requirements):** (ninguna)
>
> **Modificado por `usuarios-invitacion-y-borrado`** (carril Grande, UAT-54779 parte U-02b y P-11, archivado el 2026-10-23). **Agregó 1**: `la-configuracion-de-invitaciones-viaja-por-el-configmap-y-se-embarca-inerte`.
> Delta de origen: `openspec/changes/archive/2026-10-23-usuarios-invitacion-y-borrado/specs/secrets-config/spec.md`. Evidencia, review (4R, espejo `openspec/changes/archive/2026-10-23-usuarios-invitacion-y-borrado/reviews/ledger.md`, sin receipt nativo) y trabajo abierto en `sdd/usuarios-invitacion-y-borrado/archive-report` (Engram).
> Bloques copiados enteros del delta; sin ajustes de archivado (las marcas "a crear" se conservan como en el delta: los tests existen y el verify los corrió).
>
> **Modificado por `encender-invitaciones-dev`** (carril Chico, U-03, 2026-10-26; aplicado en la rama del cambio porque renombra un verificador citado). **Modificó 1**: `la-configuracion-de-invitaciones-viaja-por-el-configmap-y-se-embarca-inerte` (solo la base embarca apagado; dev lo enciende). Delta: `openspec/changes/archive/2026-10-27-encender-invitaciones-dev/specs/secrets-config/spec.md`.

| Campo | Valor |
|-------|-------|
| Capability | `secrets-config` |
| Change | `bloque-1-infraestructura-k8s` |
| Tarea roadmap | B1.5 |
| Trazabilidad proposal | §What Changes §5 — "Secrets y ConfigMaps por servicio" |
| Patrón de evolución | Local: K8s Secrets planos → B8: swap a External Secrets Operator → AWS Secrets Manager (sin tocar consumidores) |
| ADR relacionado | ADR-011 (patrón cloud-agnostic; swap via values en B8) |
| Habilita | Todos los servicios de B1 (consumen Secrets), B2 (Valkey auth), B3 (Postgres conn) |

---

## Requirements

### Requirement: secrets-por-servicio

MUST existir exactamente un Kubernetes Secret por cada uno de los 4 servicios de datos en el namespace `mobeats-kb-local`. Los nombres de los Secrets MUST seguir el patrón `mobeats-kb-<servicio>-secret`. Las credenciales dev NO MUST aparecer en texto plano en los values renderizados ni en `values-local.yaml` como strings directos (deben ir referenciados o generados por el chart).

Los Secrets requeridos son:

| Secret name | Servicio | Claves MUST contener |
|-------------|----------|----------------------|
| `mobeats-kb-postgres-secret` | PostgreSQL (CNPG) | `username`, `password` (o las claves que el Cluster CR espera) |
| `mobeats-kb-valkey-secret` | Valkey | `redis-password` |
| `mobeats-kb-opensearch-secret` | OpenSearch | `username`, `password` (o `OPENSEARCH_USERNAME`, `OPENSEARCH_INITIAL_ADMIN_PASSWORD`) |
| `mobeats-kb-minio-secret` | MinIO | `rootUser`, `rootPassword` |

#### Scenario: los 4 Secrets existen en el namespace

- **GIVEN** el chart desplegado con `helm upgrade --install`
- **WHEN** se listan los Secrets del namespace
- **THEN** `kubectl get secret -n mobeats-kb-local` muestra los 4 Secrets: `mobeats-kb-postgres-secret`, `mobeats-kb-valkey-secret`, `mobeats-kb-opensearch-secret`, `mobeats-kb-minio-secret`
- _Verificación:_ `for s in mobeats-kb-postgres-secret mobeats-kb-valkey-secret mobeats-kb-opensearch-secret mobeats-kb-minio-secret; do kubectl get secret $s -n mobeats-kb-local -o name; done` retorna los 4 nombres con código 0

#### Scenario: cada Secret tiene las claves mínimas requeridas

- **GIVEN** el Secret `mobeats-kb-valkey-secret` creado
- **WHEN** se inspecciona el Secret
- **THEN** `kubectl get secret mobeats-kb-valkey-secret -n mobeats-kb-local -o jsonpath='{.data.redis-password}'` retorna un valor base64 no vacío
- _Verificación:_ análogamente para cada Secret y sus claves; automatizable con `kubectl get secret <name> -n mobeats-kb-local -o json | python3 -c "import sys,json,base64; d=json.load(sys.stdin); assert all(k in d['data'] for k in <expected-keys>)"`

---

### Requirement: credenciales-no-en-texto-plano

Las passwords y credentials dev MUST NOT aparecer como strings planos en los manifiestos Helm renderizados (output de `helm template`). El chart MUST usar `secretKeyRef` o generación de secrets en templates para mantener los valores fuera del YAML renderizado del Deployment/StatefulSet.

#### Scenario: helm template no expone passwords en texto plano

- **GIVEN** el chart con credenciales referenciadas via `secretKeyRef`
- **WHEN** se ejecuta `helm template charts/mobeats-kb/ -f charts/mobeats-kb/values-local.yaml`
- **THEN** el output NO contiene las passwords dev conocidas (`minio-secret-dev`, `redis-dev-password`, u otras hardcodeadas en values)
- _Verificación:_ `helm template charts/mobeats-kb/ -f charts/mobeats-kb/values-local.yaml | grep -E "(minio-secret-dev|redis-dev-password|postgres-dev-password)" | wc -l` retorna `0`

---

### Requirement: configmaps-config-no-sensible

(Previously: la tabla de ConfigMaps requeridos cubría solo los 4 servicios de datos de B1
—postgres/valkey/opensearch/minio—; no existía ningún caso para metadata de un par de firma
criptográfico. `mobeats-kb-app-config` ya existe en el chart con config no listada acá —issuer,
audience, TTL de sesión—, brecha de documentación previa que este delta no corrige salvo por la
pieza que agrega.)

La configuración no sensible de cada servicio (URLs de conexión, nombres de base de datos, nombres de buckets, puertos) MUST estar en ConfigMaps, no mezclada con los Secrets. Los ConfigMaps MUST seguir el patrón `mobeats-kb-<servicio>-config`.

El identificador de clave (`kid`) del par de firma RS256 ACTUAL, y el `kid_previous` de la clave
anterior en solapamiento, MUST vivir en el ConfigMap `mobeats-kb-app-config`
(`configmaps.yaml:209-214`, junto a `SESSION_TOKEN_ISSUER`/`AUDIENCE`/`TTL_SECONDS`), NO en el
Secret. Un `kid` es una ETIQUETA que nombra un par de claves —no material criptográfico—, así que
la misma regla de "lo no sensible va en ConfigMap" aplica, aunque esté junto a config de firma. El
material de las claves (privada, pública actual, pública anterior) MUST seguir viviendo en el
Secret (`mobeats-kb-app-secret` / ExternalSecret), sin cambio de patrón: agregar un `kid` al lado
NO convierte esa clave en config.

Los ConfigMaps requeridos (SHOULD existir al menos para los servicios que el backend consuma directamente):

| ConfigMap name | Servicio | Claves de ejemplo |
|---------------|----------|-------------------|
| `mobeats-kb-postgres-config` | PostgreSQL | `host`, `port`, `database`, `schema` |
| `mobeats-kb-valkey-config` | Valkey | `host`, `port` |
| `mobeats-kb-opensearch-config` | OpenSearch | `host`, `port` |
| `mobeats-kb-minio-config` | MinIO | `endpoint`, `bucket` |

#### Scenario: ConfigMap de Postgres existe con claves de conexión

- **GIVEN** el chart desplegado
- **WHEN** se obtiene el ConfigMap de Postgres
- **THEN** `kubectl get configmap mobeats-kb-postgres-config -n mobeats-kb-local -o jsonpath='{.data.host}'` retorna `mobeats-kb-postgres-rw` (el Service name del CNPG cluster)
- _Verificación:_ `kubectl get configmap mobeats-kb-postgres-config -n mobeats-kb-local -o json | python3 -c "import sys,json; d=json.load(sys.stdin); assert 'host' in d['data'] and 'port' in d['data']"` ejecuta con código 0

#### Scenario: separación Secret vs ConfigMap verificable

- **GIVEN** todos los Secrets y ConfigMaps creados
- **WHEN** se inspeccionan los ConfigMaps
- **THEN** `kubectl get configmap -n mobeats-kb-local -o json | grep -i "password"` NO retorna resultados (las passwords no están en ConfigMaps)
- _Verificación:_ `kubectl get configmap -n mobeats-kb-local -o jsonpath='{.items[*].data}' | grep -i password | wc -l` retorna `0`

#### Scenario: kid y kid_previous están en el ConfigMap, no en el Secret

- **GIVEN** el chart renderizado con `auth.sessionTokenKid` / `auth.sessionTokenKidPrevious`
  seteados
- **WHEN** se renderiza `helm template charts/mobeats-kb/ -f charts/mobeats-kb/values-dev.yaml`
- **THEN** el bloque `kind: ConfigMap` con `name: mobeats-kb-app-config` contiene
  `SESSION_TOKEN_KID` y `SESSION_TOKEN_KID_PREVIOUS`
- **AND** el bloque `kind: Secret`/`ExternalSecret` con `name: mobeats-kb-app-secret` NO contiene
  esas dos claves — solo material PEM
- _Verificación:_ `helm template charts/mobeats-kb/ -f charts/mobeats-kb/values-dev.yaml | grep -c
  SESSION_TOKEN_KID` retorna `2` (kid + kid_previous), y ninguna coincidencia cae dentro del bloque
  `ExternalSecret`

---

### Requirement: patron-swap-external-secrets-b8

Los Secrets de B1 MUST estar estructurados para facilitar el swap a External Secrets Operator en B8 sin modificar los consumidores. Esto significa que los nombres de los Secrets y las claves dentro de ellos MUST ser estables (el patrón `mobeats-kb-<servicio>-secret` con claves fijas) — en B8 ESO se cumplirá creando los mismos Secrets con el mismo nombre pero generados por ExternalSecret CR en lugar de por el chart.

#### Scenario: nombres y claves de Secrets son estables y documentados

- **GIVEN** los 4 Secrets creados con el patrón de nombres acordado
- **WHEN** se documenta el patrón en `docs/setup/local-k8s.md` o en el `values-aws.yaml`
- **THEN** existe documentación que mapea cada Secret a su equivalente en AWS Secrets Manager (placeholder `REPLACE_ME` en `values-aws.yaml`); la estructura de claves dentro del Secret es idéntica entre local y AWS
- _Verificación:_ presencia de comentarios en `values-aws.yaml` con `externalSecretRef` y las claves esperadas por servicio

### Requirement: la-configuracion-de-invitaciones-viaja-por-el-configmap-y-se-embarca-inerte

Los cinco settings de invitación —`INVITATION_EMAIL_ENABLED`, `INVITATION_SENDER`,
`INVITATION_SENDER_NAME`, `SES_REGION`, `SES_CONFIGURATION_SET`— MUST llegar al backend por el
ConfigMap `mobeats-kb-app-config`, desde `appConfig.*`, y MUST NOT viajar por ningún Secret: ninguno es
sensible, y el acceso a SES es por identidad de la carga de trabajo (IRSA), sin credenciales.
`values.yaml` (la base) MUST embarcar `invitationEmailEnabled: false` y el resto vacío. Un archivo de
values de entorno MAY encender el envío; para `values-dev.yaml` la coherencia con el permiso IAM la fija
el requirement `el-permiso-ses-existe-solo-si-se-configura-y-solo-para-el-remitente` de
`user-invitations`.

(Previously: `values.yaml` y `values-dev.yaml` MUST embarcar `invitationEmailEnabled: false` y el resto
vacío; verificado por `test_invitation_settings_ship_disabled_in_values_and_values_dev`. Modificado por
`encender-invitaciones-dev`, delta `openspec/changes/archive/2026-10-27-encender-invitaciones-dev/specs/secrets-config/spec.md`.)

#### Scenario: las cinco claves están en el ConfigMap de la app

- **GIVEN** `charts/mobeats-kb/templates/configmaps.yaml`
- **WHEN** se buscan las cinco variables
- **THEN** cada una está cableada en `mobeats-kb-app-config`
- _Verificación pytest (unit):_ `test_invitation_settings_are_wired_in_the_app_configmap` (parametrizado por variable, molde `test_drive_chart_wiring.py`)

#### Scenario: ningún setting de invitación viaja por Secret

- **GIVEN** `charts/mobeats-kb/templates/secrets.yaml`
- **WHEN** se buscan las cinco variables
- **THEN** ninguna aparece
- _Verificación pytest (unit):_ `test_no_invitation_setting_travels_by_secret`

#### Scenario: todo setting de invitación de Settings está cableado

- **GIVEN** los settings de invitación declarados en `api/settings.py`
- **WHEN** se comparan contra el chart
- **THEN** no hay ninguno sin cablear
- _Verificación pytest (unit):_ `test_every_invitation_setting_of_settings_py_is_wired_in_the_chart`

#### Scenario: la base del chart se embarca con el envío apagado

- **GIVEN** `values.yaml`
- **WHEN** se leen las claves `appConfig` de invitación
- **THEN** `invitationEmailEnabled` es `false` y las otras cuatro son `""`
- _Verificación pytest (unit):_ `test_invitation_settings_ship_disabled_in_base_values` (`apps/backend/tests/unit/test_invitation_chart_wiring.py`) — (Previously: `test_invitation_settings_ship_disabled_in_values_and_values_dev`, que exigía lo mismo también de `values-dev.yaml`)
