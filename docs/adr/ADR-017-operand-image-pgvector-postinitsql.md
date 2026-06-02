# ADR-017 — Imagen Postgres+pgvector: operand image community CNPG + postInitApplicationSQL

| Campo | Valor |
|-------|-------|
| ID | ADR-017 |
| Fecha | 2026-06-02 |
| Autores | Equipo Mobeats |
| Relacionado con | ADR-011 |

## Estado: Decidido

## Contexto

El recurso `Cluster` de CloudNativePG (B1) necesita una imagen de Postgres 16 que incluya la extensión `pgvector` para almacenar vectores de embedding (activada en B4). En B0 se dejó esta decisión diferida como pregunta abierta Q4: el slot `imageName` del `Cluster` CR quedó como placeholder.

CNPG soporta dos mecanismos para extensiones:

1. **Operand images community** — el proyecto CNPG publica imágenes en `ghcr.io/cloudnative-pg/postgresql` que incluyen las extensiones más usadas (incluyendo `pgvector`). La extensión se activa con una sentencia SQL en `bootstrap.initdb.postInitApplicationSQL`.
2. **Extension images** (`postgresql.extensions`) — mecanismo introducido en CNPG operator ≥ 1.29 que permite declarar extensiones directamente en el Cluster CR mediante una imagen separada de extensión (`ghcr.io/cloudnative-pg/pgvector:<tag>`). Más limpio, pero requiere una versión del operator que el chart de B0 (`~0.23.x`) no garantiza.

Durante el apply de B1, se encontró un bug crítico en la configuración inicial del Cluster CR: se usaba `bootstrap.initdb.postInitSQL` en lugar de `bootstrap.initdb.postInitApplicationSQL`. El campo `postInitSQL` ejecuta las sentencias SQL en la base `postgres` (la base de mantenimiento del superuser), no en la base de la aplicación `mobeats_kb`. Como resultado, `CREATE EXTENSION IF NOT EXISTS vector` creaba la extensión en la base equivocada, y `SELECT extversion FROM pg_extension WHERE extname='vector'` en `mobeats_kb` no retornaba ninguna fila. El bug se diagnosticó conectándose a ambas bases y verificando `pg_extension`.

## Decisión

**Operand image community de CNPG** `ghcr.io/cloudnative-pg/postgresql:16` + `CREATE EXTENSION IF NOT EXISTS vector` vía `bootstrap.initdb.postInitApplicationSQL` (no `postInitSQL`).

Configuración concreta en el Cluster CR:

```yaml
spec:
  imageName: "ghcr.io/cloudnative-pg/postgresql:16"
  bootstrap:
    initdb:
      database: mobeats_kb
      owner: mobeats_kb
      secret:
        name: mobeats-kb-postgres-secret
      postInitApplicationSQL:
        - "CREATE EXTENSION IF NOT EXISTS vector;"
```

La distinción crítica entre los dos campos:

| Campo | Contexto de ejecución | Resultado para pgvector |
|-------|-----------------------|-------------------------|
| `postInitSQL` | Base `postgres` (superuser maintenance DB) | Extensión creada en la base equivocada — **BUG** |
| `postInitApplicationSQL` | Base `mobeats_kb` (la base de la aplicación) | Extensión disponible donde el código la necesita — **CORRECTO** |

El smoke test verifica el resultado correcto: `SELECT extversion FROM pg_extension WHERE extname='vector'` en `mobeats_kb` debe retornar una fila.

## Consecuencias

- (+) **Cero superficie de build y mantenimiento** — no hay imagen Docker propia que construir, publicar, ni parchear. El equipo de CNPG provee updates de seguridad para la operand image community.
- (+) **Alineado con ADR-011** — usamos la imagen provista por el proyecto upstream (CloudNativePG), coherente con el criterio de fuentes con seguridad activa.
- (+) **Compatible con el operator `~0.23.x`** de B0 — `postInitApplicationSQL` está disponible desde las primeras versiones del operator. No se requiere upgrade del operator para B1.
- (+) **Idempotente** — `CREATE EXTENSION IF NOT EXISTS vector` puede ejecutarse múltiples veces sin error. Si el Cluster se recrea, la extensión se re-instala automáticamente en el bootstrap.
- (-) El tag flotante `:16` resuelve a la última minor de Postgres 16. Si se requiere reproducibilidad total, usar el tag `-system` versionado: `ghcr.io/cloudnative-pg/postgresql:16.x-system-trixie`. Documentado en `values-local.yaml` como comentario de fallback.
- (-) Si la operand image dejara de incluir el binario de pgvector, habría que caer al fallback (extension images o imagen custom). El smoke test actúa como detector: si la extensión no está presente, el smoke falla.

**Bug documentado (encontrado y corregido en B1):** el uso de `postInitSQL` en lugar de `postInitApplicationSQL` causó que `pgvector` se instalara en la base `postgres` y no en `mobeats_kb`. El error es silencioso: el Cluster queda en estado `healthy` y el pod está `Running`, pero las queries de vectores en la base de la app fallan. La corrección fue cambiar el campo en el Cluster CR y hacer `helm upgrade` para que CNPG re-ejecute el bootstrap (en un Cluster nuevo; en un Cluster existente con PGDATA ya inicializado, requiere borrar el PVC y recrear el Cluster).

## Alternativas descartadas

### Imagen custom (`infra/docker/postgres-pgvector/`)

Construir una imagen propia basada en la operand image de CNPG e instalar `pgvector` manualmente. Válido solo si la community no publica una imagen `:16` con pgvector ya incluido. Introduce un pipeline de build (CI/CD para la imagen), un registry propio, y la responsabilidad de aplicar parches de seguridad de Postgres. Descartado mientras la operand image community cubra el caso.

### Extension images (`postgresql.extensions`) — fallback documentado

El mecanismo `postgresql.extensions` con `ghcr.io/cloudnative-pg/pgvector:<tag>` es más limpio en diseño (cada extensión es un artefacto separado), pero requiere **operator ≥ 1.29**. El chart de CloudNativePG instalado en B0 es `~0.23.x`, que no garantiza soporte de extension images. Queda documentado como ruta de upgrade para cuando el operator se actualice en B5+.
