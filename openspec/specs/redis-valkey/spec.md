# Spec: redis-valkey

> **Capability:** `redis-valkey`
> **Origen:** `openspec/changes/bloque-1-infraestructura-k8s/specs/redis-valkey/spec.md` — única fuente
> que toca esta capability; su único bloque de operación es `## ADDED Requirements`.
> **Merge:** realizado al archivar `bloque-1-infraestructura-k8s`. Copia literal de los requirements: no se
> reescribió, reordenó ni tradujo nada. El encabezado de operación delta
> `## ADDED Requirements` pasa a `## Requirements` porque este archivo ya no es un delta.
> **Secciones NO normativas de este archivo (son notas, NO requirements):** (ninguna)

| Campo | Valor |
|-------|-------|
| Capability | `redis-valkey` |
| Change | `bloque-1-infraestructura-k8s` |
| Tarea roadmap | B1.2 |
| Trazabilidad proposal | §What Changes §2 — "Redis 7 (B1.2)" + §Decisiones-gate Q3 |
| Decisión gate resuelta | Q3 → **Valkey** (Linux Foundation fork, drop-in compatible protocolo Redis) |
| ADR relacionado | ADR-011 (sin Bitnami; fuentes con seguridad activa); ADR nuevo Q3 a registrar en B1 |
| Habilita | B2 (blacklist JWT vía Redis protocol), B3 (cola Arq AD-008) |

---

## Requirements

### Requirement: valkey-desplegado-standalone

Valkey MUST estar desplegado en modo **standalone** (un único pod) en el namespace `mobeats-kb-local`. El slot de Redis en `Chart.yaml` MUST ser activado/descomentado apuntando al chart de Valkey. El pod MUST estar en estado `Running` con `Ready = 1/1`.

#### Scenario: pod Valkey en Running

- **GIVEN** `charts/mobeats-kb/Chart.yaml` con la dependencia de Valkey activada
- **AND** `values-local.yaml` con `valkey.enabled: true` (o el alias configurado)
- **WHEN** se ejecuta `helm upgrade --install mobeats-kb ./charts/mobeats-kb -f values-local.yaml`
- **THEN** `kubectl get pod -n mobeats-kb-local -l app.kubernetes.io/name=valkey` muestra exactamente 1 pod en estado `Running` con `READY = 1/1`
- _Verificación:_ `kubectl get pod -n mobeats-kb-local -l app.kubernetes.io/name=valkey -o jsonpath='{.items[0].status.phase}'` retorna `Running`

#### Scenario: chart lintea con dependencia Valkey activada

- **GIVEN** `Chart.yaml` con la dependencia de Valkey y `values-local.yaml` con `valkey.enabled: true`
- **WHEN** se ejecuta `helm dependency update && helm lint charts/mobeats-kb/ -f values-local.yaml`
- **THEN** la salida no contiene `[ERROR]`; código de retorno 0
- _Verificación:_ `helm lint charts/mobeats-kb/ -f charts/mobeats-kb/values-local.yaml` — código 0

---

### Requirement: valkey-ping-responde

Valkey MUST responder al comando `PING` con `PONG`. Dado que Valkey es drop-in compatible con el protocolo Redis, el cliente `redis-cli` MUST funcionar sin modificaciones.

#### Scenario: PING retorna PONG

- **GIVEN** el pod Valkey en estado `Running`
- **WHEN** se ejecuta `redis-cli` apuntando al Service in-cluster con la password dev
- **THEN** `redis-cli -h mobeats-kb-valkey -p 6379 -a <redis-password> PING` retorna `PONG` con código 0
- _Verificación (smoke test B1.7):_ el script `scripts/smoke-test.sh` ejecuta este comando desde el pod de prueba y falla con código no-cero si no recibe `PONG`

#### Scenario: compatibilidad protocolo Redis verificada

- **GIVEN** Valkey corriendo con autenticación
- **WHEN** se ejecuta `redis-cli INFO server`
- **THEN** la salida contiene `redis_version:` (Valkey reporta compatibilidad de versión de protocolo Redis) con código 0
- _Verificación:_ `redis-cli -h mobeats-kb-valkey -p 6379 -a <redis-password> INFO server | grep redis_version` retorna una línea no vacía

---

### Requirement: valkey-auth-password-dev

Valkey MUST requerir autenticación mediante password. En entorno local, la password MUST estar almacenada en un Kubernetes Secret (ver spec `secrets-config`), no en texto plano en los values. El chart MUST referenciar el Secret en lugar de exponer la password en `values-local.yaml`.

#### Scenario: conexión sin password es rechazada

- **GIVEN** Valkey con autenticación habilitada
- **WHEN** se intenta conectar sin la flag `-a` o con password incorrecta
- **THEN** `redis-cli -h mobeats-kb-valkey -p 6379 PING` retorna `NOAUTH Authentication required` con código no-cero
- _Verificación:_ comprobación manual documentada en `docs/setup/local-k8s.md §Valkey auth`

#### Scenario: conexión con password del Secret es exitosa

- **GIVEN** el Secret `mobeats-kb-valkey-secret` con la clave `redis-password` creado en `mobeats-kb-local`
- **WHEN** se extrae la password del Secret y se usa en `redis-cli`
- **THEN** `redis-cli -h mobeats-kb-valkey -p 6379 -a $(kubectl get secret mobeats-kb-valkey-secret -n mobeats-kb-local -o jsonpath='{.data.redis-password}' | base64 -d) PING` retorna `PONG`
- _Verificación:_ incluido en el smoke test con extracción dinámica de credenciales

---

### Requirement: valkey-persistencia

Los datos almacenados en Valkey (incluidos los jobs encolados por arq) MUST persistir ante un
reinicio del pod. El chart MUST configurar persistencia habilitada (`persistence.enabled: true`)
con `storageClass: hostpath` y tamaño mínimo `1Gi`.

**(Previamente: el ejemplo citaba "la blacklist de JWT que B2 usará" — esa blacklist fue retirada
por identity-authz-and-areas §5; el único consumidor real de Valkey que queda es el pool arq.)**

#### Scenario: PVC creado y Bound

- **GIVEN** Valkey desplegado con persistencia configurada
- **WHEN** se listan los PVCs del namespace
- **THEN** `kubectl get pvc -n mobeats-kb-local -l app.kubernetes.io/name=valkey` muestra un PVC en estado `Bound` con `STORAGECLASS = hostpath`
- _Verificación:_ `kubectl get pvc -n mobeats-kb-local -l app.kubernetes.io/name=valkey -o jsonpath='{.items[0].status.phase}'` retorna `Bound`

#### Scenario: datos persisten tras reinicio del pod

- **GIVEN** una clave `test:smoke` seteada en Valkey (`SET test:smoke "ok"`)
- **WHEN** se elimina el pod (`kubectl delete pod`) y Valkey se reinicia
- **THEN** `redis-cli GET test:smoke` retorna `ok` tras la reconexión
- _Verificación:_ secuencia documentada en `docs/setup/local-k8s.md §Valkey persistencia`
