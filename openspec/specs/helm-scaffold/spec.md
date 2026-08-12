# Spec: helm-scaffold

> **Capability:** `helm-scaffold`
> **Origen:** `openspec/changes/bloque-0-fundacion/specs/helm-scaffold/spec.md` — única fuente
> que toca esta capability; su único bloque de operación es `## ADDED Requirements`.
> **Merge:** realizado al archivar `bloque-0-fundacion`. Copia literal de los requirements: no se
> reescribió, reordenó ni tradujo nada. El encabezado de operación delta
> `## ADDED Requirements` pasa a `## Requirements` porque este archivo ya no es un delta.
> **Secciones NO normativas de este archivo (son notas, NO requirements):** (ninguna)

## Requirements

### Requirement: umbrella-chart-estructura
El directorio `charts/mobeats-kb/` SHALL contener un chart umbrella de Helm con la siguiente estructura mínima: `Chart.yaml`, `values.yaml`, `values-local.yaml`, `values-aws.yaml`, y el directorio `templates/`. El chart MUST ser un umbrella (tipo no especificado en `Chart.yaml`, o `type: application`).

#### Scenario: estructura del chart presente
- **GIVEN** el directorio `charts/mobeats-kb/`
- **WHEN** se lista su contenido
- **THEN** existen `Chart.yaml`, `values.yaml`, `values-local.yaml`, `values-aws.yaml` y el directorio `templates/`
- _Verificación:_ `ls charts/mobeats-kb/` manual o test de fixture en CI

---

### Requirement: chart-yaml-dependencias
El archivo `charts/mobeats-kb/Chart.yaml` SHALL declarar en la sección `dependencies` exactamente los siguientes charts, todos desde repositorios oficiales (sin Bitnami):

| Alias | Chart | Repositorio |
|-------|-------|-------------|
| `postgresql` | `cloudnative-pg/cluster` (o el operator chart) | `https://cloudnative-pg.github.io/charts` |
| `opensearch` | `opensearch/opensearch` | `https://opensearch-project.github.io/helm-charts` |
| `redis` | `bitnami/redis` PROHIBIDO; usar `redis/redis` | repo oficial de Redis |
| `minio` | `minio/minio` | `https://charts.min.io/` |

> Nota: para CloudNativePG, B0 declara la dependencia del operator (`cloudnative-pg`); el `Cluster` CRD se creará en B1. Ambos (operator + CR de cluster) vienen del chart oficial, no de Bitnami.

#### Scenario: dependencias sin Bitnami
- **GIVEN** el archivo `charts/mobeats-kb/Chart.yaml`
- **WHEN** se parsea la sección `dependencies`
- **THEN** ninguna entrada tiene `repository` apuntando a un dominio Bitnami (`https://charts.bitnami.com` o similar)
- _Verificación:_ `grep -ri bitnami charts/mobeats-kb/Chart.yaml` devuelve vacío (cero matches)

#### Scenario: chart lintea sin errores
- **GIVEN** el chart umbrella con sus dependencias declaradas
- **WHEN** se ejecuta `helm dependency update charts/mobeats-kb/ && helm lint charts/mobeats-kb/`
- **THEN** la salida no contiene `[ERROR]` ni `[WARNING]` que bloqueen el deploy; el código de retorno es 0
- _Verificación:_ `helm lint charts/mobeats-kb/` en el job CI de lint

---

### Requirement: values-swap-pattern
Los archivos `values-local.yaml` y `values-aws.yaml` SHALL implementar el patrón "enabled/external swap": en `values-local.yaml` los servicios de datos tienen `enabled: true` (se despliegan in-cluster); en `values-aws.yaml` tienen `enabled: false` y en su lugar se definen claves `external*` (p. ej. `externalHost`, `externalPort`, `externalSecretRef`) que apuntan al servicio gestionado de AWS.

#### Scenario: values-local activa despliegue in-cluster
- **GIVEN** `values-local.yaml`
- **WHEN** se parsea
- **THEN** cada servicio de datos (postgresql, redis, opensearch, minio) tiene `enabled: true`; no existen claves `external*` activas para esos servicios
- _Verificación:_ `helm template charts/mobeats-kb/ -f charts/mobeats-kb/values-local.yaml | grep "kind: StatefulSet"` retorna al menos un StatefulSet (una vez que los charts estén populados en B1); en B0 se verifica que el YAML parseado contiene `enabled: true` para cada subchart

#### Scenario: values-aws desactiva in-cluster y define externos
- **GIVEN** `values-aws.yaml`
- **WHEN** se parsea
- **THEN** cada servicio de datos tiene `enabled: false` y posee las claves `externalHost`, `externalPort` (y `externalSecretRef` cuando aplique) con valores placeholder (`"REPLACE_ME"`)
- _Verificación:_ `helm template charts/mobeats-kb/ -f charts/mobeats-kb/values-aws.yaml | grep "kind: StatefulSet"` devuelve vacío; el YAML tiene `enabled: false` para cada subchart

---

### Requirement: namespace-default-local
El archivo `values-local.yaml` SHALL definir el namespace de deploy como `mobeats-kb-local` en alguna clave de convención (p.ej. `global.namespace: mobeats-kb-local`).

#### Scenario: namespace local configurado
- **GIVEN** `values-local.yaml`
- **WHEN** se parsea la clave `global.namespace` (o equivalente acordado)
- **THEN** su valor es `mobeats-kb-local`
- _Verificación:_ `helm show values charts/mobeats-kb/ | grep namespace` muestra `mobeats-kb-local`; o verificación de `yq` sobre el archivo

---

### Requirement: chart-yaml-metadata
El `Chart.yaml` SHALL contener los campos mínimos: `apiVersion: v2`, `name: mobeats-kb`, `version` (SemVer válido, comenzando en `0.1.0`), y `description`. SHOULD contener `appVersion` apuntando a la versión de la app (`0.1.0`).

#### Scenario: metadata del chart válida
- **GIVEN** `charts/mobeats-kb/Chart.yaml`
- **WHEN** se valida con `helm lint`
- **THEN** no reporta error de metadata; `helm show chart charts/mobeats-kb/` muestra los campos `name`, `version` y `description`
- _Verificación:_ `helm lint charts/mobeats-kb/` — código 0
