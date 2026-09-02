# Delta for redis-valkey

> Trazabilidad: `design.md` §5. Ningún requirement de infraestructura cambia — Valkey sigue
> desplegado igual (standalone, PING, auth por password, persistencia). Solo se corrige el ejemplo
> ilustrativo de `valkey-persistencia`, que nombraba la blacklist de JWT como consumidor: esa
> blacklist fue retirada (`jwt-revocation`), y el único consumidor real de Valkey que queda es el
> pool de conexiones de arq (worker de cola de jobs). No se toca ningún archivo de `charts/` en
> este batch — esto es una corrección de texto, no un cambio de infraestructura.

## MODIFIED Requirements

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
