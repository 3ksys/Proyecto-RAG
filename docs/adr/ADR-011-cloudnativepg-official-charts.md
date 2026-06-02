# ADR-011 — Postgres+pgvector con CloudNativePG y charts oficiales

| Campo | Valor |
|-------|-------|
| ID | ADR-011 |
| Fecha | 2026-06-01 |
| Autores | Equipo Mobeats |

## Estado: Decidido

## Contexto

La plataforma requiere Postgres con la extensión pgvector para almacenar vectores de embedding, OpenSearch para búsqueda BM25, MinIO para object storage compatible con S3, y Redis para cola y cache. Todos estos servicios necesitan correr en Kubernetes — tanto en local (Docker Desktop K8s) como en AWS (EKS) — con el menor delta posible entre entornos.

El criterio de selección de charts tiene una restricción no negociable: **los charts deben provenir de fuentes con actualizaciones de seguridad activas**. En 2025, **Bitnami** —el proveedor de charts más usado históricamente para bases de datos en Kubernetes— movió su catálogo gratuito al repositorio `bitnamilegacy`, sin garantías de actualizaciones de seguridad. Construir la fundación de una plataforma enterprise sobre imágenes sin parches de seguridad es inaceptable.

## Decisión

**Operator CloudNativePG** (CNCF) para Postgres+pgvector. Charts oficiales de los proyectos upstream para OpenSearch, MinIO. Redis pendiente de resolución en B1 (ver Preguntas abiertas Q3 en el design).

### CloudNativePG para Postgres

El chart de CloudNativePG instala el operator (CRDs + controller) en el namespace de infraestructura. El recurso `Cluster` de Postgres — incluyendo la imagen con pgvector y la configuración del primario y réplicas — se declara como manifiesto propio en `templates/postgres-cluster.yaml`. Este modelo es distinto del chart "una dependencia = una instancia de DB": el operator gestiona el ciclo de vida completo del cluster de Postgres de forma declarativa.

En AWS, `values-aws.yaml` desactiva el operator y configura el backend para apuntar a RDS con pgvector — el código del backend no cambia porque habla el protocolo Postgres-wire independientemente del proveedor.

### Charts oficiales para OpenSearch y MinIO

- **OpenSearch**: chart oficial del proyecto `opensearch-project`. Single-node en local con recursos reducidos (perfil `values-local-minimal.yaml`), escalable en AWS o reemplazable por AWS OpenSearch Service vía values.
- **MinIO**: chart oficial de `charts.min.io`. Habla S3 API — el `StoragePort` del backend es idéntico contra MinIO local o S3 AWS. En local se configura en modo standalone para reducir el consumo de recursos.

### Redis — decisión diferida a B1

El chart de Redis tiene una pregunta abierta (Q3): el chart más usado históricamente en Kubernetes es el de Bitnami, con los problemas de mantenimiento de seguridad descritos en el Contexto. Las alternativas concretas (chart comunitario de Redis, Valkey como fork open-source, operator de Redis) se evalúan en B1. B0 declara el slot en `Chart.yaml` con un comentario explícito de deferral.

## Consecuencias

- Las imágenes de Postgres, OpenSearch y MinIO tienen soporte de seguridad activo de sus respectivos proyectos upstream.
- CloudNativePG es un operator CNCF maduro: gestiona failover automático, réplicas, backups a S3/MinIO (vía S3 API — encaja con el `StoragePort`), y point-in-time recovery, todo declarativo. En B0 esto es infraestructura futura; en B1 el operator ya está instalado y listo para usarse.
- El modelo operator + CRD requiere entender que "instalar el chart" instala el controller, no la base de datos. El recurso `Cluster` es un objeto de Kubernetes separado. Esto se documenta explícitamente para evitar confusión en B1.
- El namespace `mobeats-kb-infra` aloja el operator de CloudNativePG como componente de plataforma, separado de los workloads de la aplicación en `mobeats-kb-local`.

## Alternativas descartadas

### Charts de Bitnami

El camino histórico "default" para bases de datos en Kubernetes. Descartado porque en 2025 Bitnami discontinuó las actualizaciones de seguridad en su catálogo gratuito, moviendo los charts al repositorio `bitnamilegacy`. Una plataforma enterprise no puede construir su fundación sobre imágenes sin parches de seguridad activos. Esta es la razón por la que el chart umbrella NO declara ninguna dependencia de Bitnami (verificable con `grep -ri bitnami charts/` → vacío).

### StatefulSet manual de Postgres

Más simple de entender en un primer momento: un StatefulSet con la imagen de Postgres, un PVC, un Service. Sin embargo, no gestiona failover, réplicas, backups ni PITR. Cualquier fallo del pod pierde el primario hasta intervención manual. Reinventa lo que CloudNativePG ya resuelve con mayor robustez. Descartado.

### Zalando postgres-operator / Crunchy PGO

Alternativas válidas al operator de CloudNativePG: ambas son maduras, tienen soporte de pgvector y están activamente mantenidas. CloudNativePG elegido por ser CNCF (governance abierto), por su diseño de backups S3-native (alineado con el `StoragePort`), y por la simplicidad de su API de configuración. Si aparece fricción con CloudNativePG en B1, estas alternativas son candidatas directas.
