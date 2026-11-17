# Proposal: resiliencia-throttling-embeddings

> Carril **Medio**: varios módulos (adapter de embeddings, worker, observabilidad, chart, frontend) y
> una dependencia nueva; sin migración, sin auth/RLS nueva. El ciclo saltea `propose` y `design`: el
> diseño llegó **resuelto** en el brief del orquestador y este archivo lo **registra**, no lo rediseña.
>
> **Trazabilidad al PRD**: §7.1 "SigNoz como backend de APM (trazas, métricas, logs correlacionados)"
> (`docs/requirements/prd-knowledge-platform-v1.0.0.md:385`) y tabla de stack, fila Observabilidad
> (`:83`). La resiliencia de ingesta no tiene sección propia en el PRD: es requerimiento operativo
> del incidente.

## Intent

El 2026-11-12, en dev, 8 fuentes sincronizadas desde Drive fallaron. Las 8 trazas
`arq.job.ingest_source` murieron con `EmbeddingAdapterError: ... ThrottlingException (reached max
retries: 4): Too many tokens` y quedaron clasificadas `persistence_failed` por el `except Exception`
genérico de `infrastructure/workers/ingest.py`. El throttling viene de sub-lotes de 96 textos
consecutivos dentro de UN job (dev ya corre `max_jobs = 1` con 1 réplica), no de jobs paralelos. No
hay `arq.Retry` en ningún lado, el sync de Drive marca `ingested` al encolar (los fallos no se
auto-reparan) y el worker no manda logs a SigNoz (solo trazas), así que el diagnóstico costó leer
trazas una por una. Además, la tabla real de `/sources` no muestra el motivo de un fallo.

## Scope

1. **Backoff en el adapter** (`bedrock-embedding-adapter`): reintento explícito y cancelable ante
   throttling, con política **inyectada** por sitio (paciente en el worker, fail-fast en consultas);
   botocore acotado para no multiplicar capas; `EmbeddingThrottledError` al agotar.
2. **Reintento a nivel job** (`queue-arq`, `ingestion-pipeline`): solo para throttling de embeddings,
   con espera creciente y estado escrito en cada intento; el span del job registra el reintento sin
   marcarlo como error (`auto-instrumentation`).
3. **Código de fallo** `embedding_throttled` (`sources-management`), y la tabla real de `/sources`
   expone motivo y código de correlación de toda fila `failed`.
4. **Concurrencia**: `max_jobs = 1` fijado por test; worker de `values-aws.yaml` a 1 réplica
   (decisión del usuario: ingesta y consultas comparten una cuota de tokens de Bedrock; se acepta
   perder redundancia).
5. **Logs a SigNoz** (`otel-bootstrap`, `logging-bootstrap`, `signoz-helm-deploy`): `LoggerProvider`
   + exportador OTLP de logs en API y worker, con correlación de traza; pipeline de logs en el
   collector.
6. **Comando de operación** para re-encolar fuentes `failed` (`ingestion-pipeline`).

**Alternativa descartada**: modo `adaptive` de botocore. El adapter es compartido y frenaría las
consultas; su espera es un `sleep` de hilo no cancelable; y no permite un log por reintento.

## Non-goals

Botón «Reintentar» en la UI (siguiente cambio: toca permisos) · presupuesto proactivo de tokens por
minuto para la ingesta (se difiere hasta medirlo con los logs nuevos) · re-despacho automático desde
el sync de Drive · sacar el embedding de la transacción de base de datos · reintento de las demás
clases de fallo de ingesta.

## Rollback Plan

1. Revertir el commit: el adapter vuelve a fallar al primer throttling agotado y el job a un solo
   intento; no hay datos que migrar (las filas `embedding_throttled` caen al genérico en un frontend
   viejo, ver `sources-management`).
2. Réplicas: volver `worker.replicaCount` a 2 en `values-aws.yaml`.
3. Logs: `OTEL_ENABLED=false` apaga trazas y logs juntos sin redeploy de código; el handler de stdout
   no depende de OTel.
