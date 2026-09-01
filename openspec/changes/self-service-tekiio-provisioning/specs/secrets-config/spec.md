# Delta for secrets-config

> Trazabilidad: `proposal.md` Modified Capabilities, Approach (pieza 3), Affected Areas
> (`infra/secrets/40-external-secret-app.yaml`, `charts/.../configmaps.yaml`).
>
> A diferencia de las otras dos capabilities de este cambio, `secrets-config` YA está archivada
> (`openspec/specs/secrets-config/spec.md`) — este delta modifica esa capa merged, no un delta
> pendiente.

## MODIFIED Requirements

### Requirement: configmaps-config-no-sensible

(Previously: la tabla de ConfigMaps requeridos cubría solo los 4 servicios de datos de B1
—postgres/valkey/opensearch/minio—; no existía ningún caso para metadata de un par de firma
criptográfico. `mobeats-kb-app-config` ya existe en el chart con config no listada acá —issuer,
audience, TTL de sesión—, brecha de documentación previa que este delta no corrige salvo por la
pieza que agrega.)

La configuración no sensible de cada servicio (URLs de conexión, nombres de base de datos, nombres
de buckets, puertos) MUST estar en ConfigMaps, no mezclada con los Secrets. Los ConfigMaps MUST
seguir el patrón `mobeats-kb-<servicio>-config`.

El identificador de clave (`kid`) del par de firma RS256 ACTUAL, y el `kid_previous` de la clave
anterior en solapamiento, MUST vivir en el ConfigMap `mobeats-kb-app-config`
(`configmaps.yaml:209-214`, junto a `SESSION_TOKEN_ISSUER`/`AUDIENCE`/`TTL_SECONDS`), NO en el
Secret. Un `kid` es una ETIQUETA que nombra un par de claves —no material criptográfico—, así que
la misma regla de "lo no sensible va en ConfigMap" aplica, aunque esté junto a config de firma. El
material de las claves (privada, pública actual, pública anterior) MUST seguir viviendo en el
Secret (`mobeats-kb-app-secret` / ExternalSecret), sin cambio de patrón: agregar un `kid` al lado
NO convierte esa clave en config.

#### Scenario: ConfigMap de Postgres existe con claves de conexión

- **GIVEN** el chart desplegado
- **WHEN** se obtiene el ConfigMap de Postgres
- **THEN** `kubectl get configmap mobeats-kb-postgres-config -n mobeats-kb-local -o
  jsonpath='{.data.host}'` retorna `mobeats-kb-postgres-rw`
- _Verificación:_ `kubectl get configmap mobeats-kb-postgres-config -n mobeats-kb-local -o json |
  python3 -c "import sys,json; d=json.load(sys.stdin); assert 'host' in d['data'] and 'port' in
  d['data']"` ejecuta con código 0

#### Scenario: separación Secret vs ConfigMap verificable

- **GIVEN** todos los Secrets y ConfigMaps creados
- **WHEN** se inspeccionan los ConfigMaps
- **THEN** `kubectl get configmap -n mobeats-kb-local -o json | grep -i "password"` NO retorna
  resultados
- _Verificación:_ `kubectl get configmap -n mobeats-kb-local -o jsonpath='{.items[*].data}' | grep
  -i password | wc -l` retorna `0`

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
