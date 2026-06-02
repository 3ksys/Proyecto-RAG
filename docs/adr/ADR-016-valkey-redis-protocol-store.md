# ADR-016 — Redis-compatible store: Valkey (no Bitnami Redis)

| Campo | Valor |
|-------|-------|
| ID | ADR-016 |
| Fecha | 2026-06-02 |
| Autores | Equipo Mobeats |
| Relacionado con | ADR-011, ADR-002, ADR-008 |

## Estado: Decidido

## Contexto

La plataforma necesita un store compatible con el protocolo Redis para tres usos concretos que se activan en B2 y B3:

1. **Cache de sesión** — respuestas de la LLM y resultados de búsqueda frecuentes.
2. **Cola de tareas Arq** (ADR-008) — el worker de ingesta de documentos usa Arq, que habla Redis protocol para el backend de cola.
3. **Blacklist de JWT** (ADR-002) — tokens revocados se almacenan con TTL en Redis protocol.

En B0 se dejó un slot comentado en `Chart.yaml` con la nota explícita de que la elección del chart quedaba diferida a B1 (pregunta abierta Q3). El criterio de selección establecido en **ADR-011** es no-negociable: **los charts y las imágenes deben provenir de fuentes con actualizaciones de seguridad activas**. El chart histórico más usado para Redis en Kubernetes era el de Bitnami, que en 2025 movió su catálogo gratuito al repositorio `bitnamilegacy`, sin garantías de parches de seguridad — el mismo problema que llevó a adoptar CloudNativePG en ADR-011.

Redis Inc. cambió la licencia de Redis en 2024 (SSPL/RSALv2 para Redis ≥ 7.4), lo que generó el fork comunitario **Valkey**, liderado por la **Linux Foundation**, con las mismas características de Redis 7.2 bajo licencia BSD.

## Decisión

**Valkey** como store de protocolo Redis en local (`mobeats-kb-local`). Chart: **`valkey-io/valkey-helm`** (repositorio mantenido por el propio proyecto Valkey, bajo la Linux Foundation). Modo standalone (una sola instancia) en local. Persistencia habilitada en PVC `hostpath`.

La configuración concreta:

- Chart: `valkey-io/valkey-helm` v0.9.4 (Valkey 9.0.2), repo `https://valkey.io/valkey-helm/`
- Modo standalone: `replica.enabled: false` (Deployment único, no StatefulSet con sentinel)
- Auth: ACL-based vía `auth.usersExistingSecret` + `auth.aclUsers.default.passwordKey` (la clave del chart valkey-io es distinta a Bitnami — documentado en `values-local.yaml`)
- Persistencia: `dataStorage.enabled: true`, `className: hostpath`, `requestedSize: 1Gi`
- Secret: `mobeats-kb-valkey-secret`, clave `redis-password`

## Consecuencias

- (+) **Protocolo Redis idéntico** — el código de B2/B3 (`QueuePort`, cliente cache, blacklist JWT) usa `redis://` sin cambios. Valkey responde a `PING`, `SET`, `GET`, `BLPOP`, `EXPIRE` de forma indistinguible. La regla de oro se mantiene: el backend no sabe si habla a Valkey o a Redis.
- (+) **Gobernanza Linux Foundation + actualizaciones de seguridad activas** — cumple el criterio no-negociable de ADR-011. El equipo de seguridad de Valkey publica CVEs y parches.
- (+) **Swap transparente en AWS (B8)** — en producción se usará Amazon ElastiCache for Redis (compatible con Redis 7.x / Valkey). El swap es solo un cambio de host en el Secret `REDIS_URL`; cero cambios en el código del backend.
- (+) **Más liviano que un operator** para single-node local — el chart instala un Deployment simple, sin la complejidad de un operator con CRDs.
- (-) Valkey es un fork joven (post-2024). Mitigado por: respaldo de la Linux Foundation, compatibilidad de protocolo verificada por el smoke test (`PING → PONG`), y la irrelevancia del fork para el swap a ElastiCache en B8.

## Alternativas descartadas

### Charts de Bitnami para Redis

El chart más usado históricamente para Redis en Kubernetes. Descartado por el mismo motivo que en ADR-011: en 2025, Bitnami movió su catálogo al repositorio `bitnamilegacy` sin garantías de actualizaciones de seguridad. Construir sobre `bitnamilegacy` es incompatible con los criterios de la plataforma.

### Redis community chart (no Bitnami)

Existen charts de Redis no-Bitnami (ej. Groundhog Day charts, charts mantenidos por la comunidad). Sin embargo, con el cambio de licencia de Redis ≥ 7.4 a SSPL/RSALv2, la gobernanza de esos charts es incierta. Valkey ofrece el mismo protocolo con licencia BSD y respaldo institucional superior.

### Redis/Valkey operator (SAP valkey-operator, OT-Container-Kit)

Un operator se justifica para alta disponibilidad, sentinel, y clustering en producción. Para un single-node local con fines de desarrollo, es over-engineering: agrega CRDs, un controller y complejidad operativa sin beneficio real. En B8 (AWS) se usa ElastiCache directamente, no un operator. Descartado para B1.
