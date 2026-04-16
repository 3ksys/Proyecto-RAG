# Mobeats Knowledge Platform
## Documento de Requerimientos de Producto

| | |
|---|---|
| **Versión** | 1.0.0 |
| **Fecha** | Abril 2026 |
| **Estado** | Draft |
| **Cliente** | Mobeats Software Factory |
| **Clasificación** | Confidencial |

---

## Índice

1. [Visión General del Producto](#1-visión-general-del-producto)
2. [Arquitectura del Sistema](#2-arquitectura-del-sistema)
3. [Modelo RBAC](#3-modelo-rbac)
4. [Pipeline de Ingesta de Fuentes](#4-pipeline-de-ingesta-de-fuentes)
5. [Motor RAG y Query Engine](#5-motor-rag-y-query-engine)
6. [QA Automatizado](#6-qa-automatizado)
7. [Observabilidad](#7-observabilidad)
8. [Infraestructura como Código (Terraform)](#8-infraestructura-como-código-terraform)
9. [Pipeline CI/CD (GitLab)](#9-pipeline-cicd-gitlab)
10. [Roadmap de Implementación](#10-roadmap-de-implementación)
11. [Referencia de API (v1)](#11-referencia-de-api-v1)

---

## 1. Visión General del Producto

### 1.1 Contexto y Problema

Mobeats es una software factory con múltiples proyectos corriendo en paralelo, muchos de ellos con documentación legacy dispersa entre Google Drive, tickets de OpenProject, transcripts de videollamadas y grabaciones de reuniones. Esta fragmentación genera:

- Pérdida de tiempo significativa buscando información en múltiples sistemas
- Inconsistencias entre lo documentado en tickets y lo acordado en reuniones
- Dificultad para onboarding de nuevos miembros al proyecto
- QA sin visibilidad clara de las especificaciones funcionales de referencia
- PMs sin acceso consolidado al historial de decisiones del proyecto

### 1.2 Solución Propuesta

Construir una plataforma enterprise de gestión de conocimiento impulsada por AI que:

- Centralice e indexe todas las fuentes de información de cada proyecto
- Permita consultas en lenguaje natural por parte de cualquier rol
- Valide casos de prueba contra especificaciones documentadas
- Genere documentos estructurados a partir de la base de conocimiento
- Sea multi-tenant con control de acceso por rol y por proyecto

> **Requerimiento no negociable:** La plataforma debe pensarse como un producto enterprise independiente, no como una herramienta interna. Debe tener RBAC, observabilidad, arquitectura escalable en AWS, QA automatizado e infraestructura como código con Terraform.

### 1.3 Usuarios Objetivo

| Rol | Necesidad principal | Acciones clave |
|---|---|---|
| Project Manager | Visibilidad del historial de decisiones y estado de proyectos | Consultar, generar reportes de avance, exportar documentos |
| Analista Funcional | Acceso rápido a requerimientos y decisiones acordadas con el cliente | Consultar, validar, generar especificaciones funcionales |
| QA Analyst | Validar casos de prueba contra especificaciones documentadas | Consultar specs, validar casos de prueba, exportar evidencia |
| Org Admin | Administrar proyectos, fuentes, usuarios y permisos | CRUD de proyectos, gestión de usuarios, configuración de fuentes |
| Viewer | Consulta de solo lectura sin capacidad de generar documentos | Consultar únicamente |

---

## 2. Arquitectura del Sistema

### 2.1 Stack Tecnológico

| Capa | Tecnología | Justificación |
|---|---|---|
| Frontend | Next.js 14 + TailwindCSS | SSR, App Router, soporte multi-tenant por subdominio |
| Chat Bot | Mattermost Bot (Node.js) | Canal ya adoptado por el equipo, no requiere cambio de herramienta |
| Edge | CloudFront + WAF + ALB | CDN, protección DDoS, terminación TLS |
| Auth / RBAC | AWS Cognito + RBAC Service | User pools multi-tenant, federación IdP, JWT + policies |
| Orquestación | EKS (Kubernetes) + Helm | Auto-scaling, multi-AZ, node groups por tipo de carga |
| RAG / AI | LangGraph + Claude API / Bedrock | Agente de retrieval con grafo de estados, fallback a Bedrock |
| Embeddings | BGE-m3 vía Ollama | Multilingüe inglés + español, deployable en EKS |
| Queue | BullMQ + Redis (ElastiCache) | Ingesta async, retry automático, dead-letter queue |
| Vector DB | RDS PostgreSQL + pgvector | Embeddings + metadata en una sola DB, PITR, Multi-AZ |
| Full-text | OpenSearch | BM25 para retrieval híbrido sin saturar Postgres |
| Almacenamiento | S3 + versionado | Raw docs, audio, chunks procesados, versionado por fuente |
| Observabilidad | OpenTelemetry + SigNoz + CloudWatch | Trazas, métricas, logs, spans custom para operaciones LLM |
| IaC | Terraform (modular) + GitLab CI/CD | Módulos reutilizables, workspaces dev/staging/prod |

### 2.2 Principios de Arquitectura

- **Multi-tenant:** aislamiento por organización a nivel de namespace en Kubernetes y por row-level security en la base de datos
- **Stateless services:** toda la sesión se maneja vía JWT; los servicios no almacenan estado en memoria
- **Event-driven ingestion:** la ingesta de fuentes es siempre asincrónica vía BullMQ para no bloquear la API
- **Retrieval híbrido:** combinación de búsqueda semántica (pgvector) y léxica (OpenSearch BM25) para mayor precisión
- **Observabilidad first:** OpenTelemetry instrumentado desde el día 1, no como afterthought
- **Infrastructure as Code:** ningún recurso AWS se crea manualmente; todo pasa por Terraform

---

## 3. Modelo RBAC

### 3.1 Jerarquía de Roles

El sistema implementa RBAC en dos niveles: organización y proyecto. Un usuario puede tener roles distintos en distintos proyectos dentro de la misma organización.

| Permiso | Org Admin | Project Manager | Analista Funcional | QA Analyst | Viewer |
|---|:---:|:---:|:---:|:---:|:---:|
| Consultar conocimiento | ✓ | ✓ | ✓ | ✓ | ✓ |
| Validar casos de prueba | ✓ | ✓ | ✓ | ✓ | — |
| Generar documentos | ✓ | ✓ | ✓ | ✓ | — |
| Configurar fuentes de datos | ✓ | ✓ | — | — | — |
| Gestionar usuarios del proyecto | ✓ | ✓ | — | — | — |
| Crear / eliminar proyectos | ✓ | — | — | — | — |
| Administrar organización | ✓ | — | — | — | — |
| Ver métricas de uso | ✓ | ✓ | — | — | — |

### 3.2 Implementación Técnica

- **Identity Provider:** AWS Cognito con user pools separados por organización
- **Token:** JWT firmado con RS256, claims incluyen `org_id`, `project_ids[]`, `roles[]`
- **RBAC Service:** microservicio Node.js que valida permisos a nivel de recurso antes de cada operación
- **Row-level security:** en PostgreSQL, cada tabla con contenido de proyecto tiene `org_id` + `project_id` para garantizar aislamiento en queries
- **Secrets:** AWS Secrets Manager para rotation automática de API keys de integraciones

> **Requerimiento crítico:** el acceso a un proyecto por parte de un usuario debe ser revocable en tiempo real. El RBAC Service debe invalidar el JWT scope sin necesidad de que el usuario haga logout.

---

## 4. Pipeline de Ingesta de Fuentes

### 4.1 Fuentes Soportadas — v1

| Fuente | Método de ingesta | Desafío principal | Salida esperada |
|---|---|---|---|
| Google Drive | Drive API v3, webhook de cambios | Formatos mixtos (Docs, Sheets, PDFs, slides) | Chunks de texto con metadata (título, autor, fecha, tipo) |
| OpenProject | OpenProject REST API, polling cada 15 min | Relaciones entre tickets, estados, historial de cambios | Chunks por ticket con metadata de proyecto, sprint, status |
| Transcripts (texto) | Upload manual o API, procesamiento inmediato | Ruido, lenguaje coloquial, sin estructura definida | Transcript limpio + resumen por LLM + chunks semánticos |
| Videollamadas (audio/video) | Upload manual, pipeline Whisper → transcript | Requiere transcripción previa, puede durar horas | Mismo output que transcripts, procesado async |

### 4.2 Flujo de Procesamiento

1. El conector detecta nuevo contenido (webhook o polling) y crea un job en la cola BullMQ
2. El worker descarga el archivo original y lo almacena en S3 (raw)
3. El parser extrae texto plano según el tipo de archivo (pdf, docx, mp4, mp3...)
4. Para audio/video: se ejecuta Whisper STT y se genera el transcript
5. El texto pasa por un cleaner que normaliza encoding, elimina ruido y divide en chunks semánticos (512 tokens con overlap del 10%)
6. El Embedding Service (BGE-m3) genera los vectores para cada chunk
7. Se persisten los chunks + vectores en PostgreSQL/pgvector y el texto en OpenSearch para BM25
8. Se actualiza el índice de fuentes del proyecto y se notifica por Mattermost

### 4.3 Metadatos por Chunk

| Campo | Descripción |
|---|---|
| `project_id`, `org_id` | Para aislamiento y filtrado |
| `source_type` | `google_drive` \| `openproject` \| `transcript` \| `video` |
| `source_id` | ID del documento o ticket original |
| `source_url` | Enlace directo al origen |
| `created_at`, `updated_at` | Para filtrado temporal |
| `author` | Autor del documento o participante de la reunión |
| `chunk_index` | Posición del chunk en el documento original |
| `language` | Código ISO detectado automáticamente |

> **Regla de oro:** todos los documentos originales deben conservarse en S3 con versionado habilitado. El sistema nunca modifica las fuentes originales, solo las indexa. La reingesta debe ser posible en cualquier momento sin pérdida de datos.

---

## 5. Motor RAG y Query Engine

### 5.1 Retrieval Híbrido

El Query Engine combina dos estrategias de búsqueda antes de pasarle el contexto al LLM:

- **Búsqueda semántica:** embedding de la query con BGE-m3 → cosine similarity en pgvector → top-K chunks más relevantes por significado
- **Búsqueda léxica (BM25):** la misma query en texto plano contra OpenSearch → top-K chunks por coincidencia de términos exactos (útil para IDs de ticket, nombres propios, versiones)
- **Fusion:** los resultados se combinan con Reciprocal Rank Fusion (RRF) y se re-rankean antes de armar el contexto final

### 5.2 Orquestación con LangGraph

El agente de retrieval se implementa como un grafo de estados en LangGraph con los siguientes nodos:

| Nodo | Función |
|---|---|
| `query_analyzer` | Clasifica la intención de la query (consulta, validación, generación) y extrae filtros (proyecto, fecha, tipo de fuente) |
| `retriever` | Ejecuta el retrieval híbrido con los filtros extraídos |
| `reranker` | Re-ordena los chunks recuperados por relevancia final |
| `generator` | Llama al LLM (Claude API / Bedrock) con el contexto y genera la respuesta con citas de fuente |
| `validator` | Opcional: si la query es de validación de QA, compara el caso de prueba contra las specs recuperadas |

### 5.3 Generación de Documentos

Los tipos de documentos soportados en v1:

- Resumen funcional de un módulo o feature
- Especificación técnica a partir de tickets de OpenProject
- Acta de reunión estructurada a partir de un transcript
- Casos de prueba sugeridos basados en los requerimientos indexados

El output debe ser exportable en formato DOCX y PDF. La generación es asincrónica vía BullMQ para queries que requieren contexto extenso.

> **Regla de grounding:** el LLM nunca debe responder con información que no esté respaldada por los chunks recuperados. Toda respuesta debe incluir las fuentes citadas (`source_url` + fecha). Si no hay contexto suficiente, debe responder explícitamente que no encontró información.

---

## 6. QA Automatizado

### 6.1 RAGAS — Evaluación de Calidad del RAG

RAGAS evalúa la calidad del sistema RAG de forma continua en cada deploy a staging usando un golden dataset versionado en Git ubicado en `eval/datasets/{project_id}/golden.json`.

| Métrica | Qué mide | Threshold mínimo | Bloquea deploy |
|---|---|:---:|:---:|
| Faithfulness | La respuesta está soportada por el contexto recuperado | ≥ 0.85 | Sí |
| Answer Relevancy | La respuesta realmente responde la pregunta formulada | ≥ 0.80 | Sí |
| Context Precision | El contexto recuperado es pertinente para la pregunta | ≥ 0.75 | Sí |
| Context Recall | Se recuperó todo el contexto necesario para responder | ≥ 0.70 | Sí |

El golden dataset contiene pares de `pregunta → respuesta esperada + contexto correcto`. Los analistas funcionales son responsables de mantenerlo actualizado. Cada nueva regresión detectada en producción debe agregarse como caso al dataset.

#### Implementación

```python
# eval/ragas_eval.py
from ragas import evaluate
from ragas.metrics import faithfulness, answer_relevancy, context_precision, context_recall
from datasets import Dataset
import json, sys

def run_evaluation(project_id: str, rag_endpoint: str):
    with open(f"eval/datasets/{project_id}/golden.json") as f:
        samples = json.load(f)

    results = []
    for sample in samples:
        response = query_rag(rag_endpoint, sample["question"])
        results.append({
            "question":     sample["question"],
            "answer":       response["answer"],
            "contexts":     response["retrieved_chunks"],
            "ground_truth": sample["expected_answer"]
        })

    scores = evaluate(Dataset.from_list(results), metrics=[
        faithfulness, answer_relevancy, context_precision, context_recall
    ])

    thresholds = {
        "faithfulness": 0.85, "answer_relevancy": 0.80,
        "context_precision": 0.75, "context_recall": 0.70
    }

    failed = [m for m, t in thresholds.items() if scores[m] < t]
    if failed:
        print(f"RAGAS FAIL — métricas bajo threshold: {failed}")
        sys.exit(1)

    print(f"RAGAS PASS — {scores}")
```

### 6.2 Playwright — Tests E2E por Rol

Playwright corre en staging contra usuarios de test reales en Cognito (sin mocks de auth). Un fixture de autenticación por rol reutilizable:

```typescript
// tests/fixtures/auth.ts
import { test as base } from '@playwright/test';

type UserRole = 'pm' | 'qa_analyst' | 'functional_analyst' | 'viewer';

export const test = base.extend<{ role: UserRole }>({
  role: ['pm', { option: true }],
  page: async ({ browser, role }, use) => {
    const ctx = await browser.newContext({ storageState: `auth/${role}.json` });
    await use(await ctx.newPage());
  }
});
```

**Flujos críticos por rol:**

| Rol | Flujo cubierto |
|---|---|
| Analista Funcional | Consulta en lenguaje natural → respuesta con fuentes citadas → generación de documento DOCX |
| QA Analyst | Ingresa caso de prueba → sistema lo valida contra specs → retorna spec con ID de ticket |
| Project Manager | Consulta historial de decisiones de un proyecto → exporta resumen |
| Viewer | Confirma que el botón de generación de documentos NO es visible |
| RBAC | Intenta acceder a proyecto sin permisos → recibe 403 correctamente |

### 6.3 k6 — Load Testing

k6 corre en staging en el stage de QA del pipeline antes de cada deploy a producción.

**Thresholds configurados como gates:**

| Endpoint | P95 máximo | Error rate máximo | VUs concurrentes |
|---|:---:|:---:|:---:|
| `POST /api/v1/query` (RAG) | 2.000 ms | < 1% | 200 |
| `POST /api/v1/documents/generate` | 8.000 ms | < 1% | 30 |
| `POST /api/v1/ingest` (trigger) | 500 ms | < 0.5% | 20 |
| `GET /api/v1/projects/{id}/sources` | 300 ms | < 0.5% | 100 |

**Escenario de ramp-up (simula una mañana de trabajo):**

```javascript
// tests/load/knowledge_platform.js
export const options = {
  scenarios: {
    rag_queries: {
      executor: 'ramping-vus',
      stages: [
        { duration: '2m', target: 50 },   // ramp up
        { duration: '6m', target: 200 },  // carga sostenida
        { duration: '2m', target: 0 },    // ramp down
      ],
    },
    document_ingestion: {
      executor: 'constant-vus',
      vus: 20,
      duration: '10m',
    },
    doc_generation: {
      executor: 'ramping-vus',
      stages: [
        { duration: '1m', target: 30 },
        { duration: '3m', target: 30 },
        { duration: '1m', target: 0 },
      ],
      startTime: '3m',
    },
  },
  thresholds: {
    'http_req_duration{endpoint:rag_query}': ['p(95)<2000'],
    'http_req_duration{endpoint:doc_gen}':   ['p(95)<8000'],
    'http_req_duration{endpoint:ingestion}': ['p(95)<500'],
    'http_req_failed':                       ['rate<0.01'],
  },
};
```

### 6.4 Integración en GitLab CI

```yaml
# .gitlab-ci.yml (stage qa)
ragas-eval:
  stage: qa
  image: python:3.11
  script:
    - pip install ragas datasets
    - python eval/ragas_eval.py --project all --endpoint $STAGING_URL
  artifacts:
    reports: { junit: eval/ragas-report.xml }
    paths: [eval/ragas-scores.json]

playwright-e2e:
  stage: qa
  image: mcr.microsoft.com/playwright/python:v1.44.0
  script:
    - npx playwright test tests/e2e/
  artifacts:
    when: always
    paths: [playwright-report/]

k6-load:
  stage: qa
  image: grafana/k6:latest
  script:
    - k6 run tests/load/knowledge_platform.js
        --env STAGING_URL=$STAGING_URL
        --env K6_TEST_TOKEN=$K6_TOKEN
        --out influxdb=$INFLUXDB_URL
  allow_failure: false

deploy-prod:
  stage: deploy-prod
  needs: [ragas-eval, playwright-e2e, k6-load]  # los 3 deben pasar
  script:
    - helm upgrade knowledge-platform ./helm --values values.prod.yaml
  environment: production
```

---

## 7. Observabilidad

### 7.1 Stack de Observabilidad

- **OpenTelemetry SDK** instrumentado en todos los servicios (auto-instrumentación + spans custom)
- **SigNoz** como backend de APM (trazas, métricas, logs correlacionados)
- **CloudWatch** para métricas de infraestructura AWS (EKS, RDS, ElastiCache, S3)
- **Alerting:** PagerDuty para on-call + Mattermost para notificaciones de equipo

### 7.2 Spans Custom para Operaciones LLM

Cada llamada al LLM debe instrumentarse con los siguientes atributos en el span:

| Atributo | Descripción |
|---|---|
| `llm.model` | Modelo usado (`claude-sonnet-4-5`, `bedrock/anthropic.claude-v3`...) |
| `llm.input_tokens` | Tokens de entrada — para tracking de costos |
| `llm.output_tokens` | Tokens de salida — para tracking de costos |
| `llm.latency_ms` | Latencia de la respuesta |
| `rag.chunks_retrieved` | Cantidad de chunks usados como contexto |
| `rag.retrieval_latency_ms` | Tiempo del paso de retrieval |
| `rag.faithfulness_score` | Score de RAGAS si está disponible en runtime |
| `project.id`, `org.id` | Para segmentar métricas por cliente |

### 7.3 Alertas Críticas

| Alerta | Condición | Canal | Severidad |
|---|---|---|:---:|
| Latencia RAG alta | P95 > 3s en ventana de 5 min | PagerDuty + Mattermost | P1 |
| Error rate elevado | > 1% de requests con 5xx | PagerDuty + Mattermost | P1 |
| Cola de ingesta bloqueada | DLQ con más de 50 mensajes | Mattermost | P2 |
| Costo LLM anómalo | Gasto diario > 120% del promedio semanal | Mattermost | P2 |
| RAGAS score en caída | Faithfulness < 0.80 en run semanal | Mattermost | P3 |

---

## 8. Infraestructura como Código (Terraform)

### 8.1 Estructura del Repositorio

```
infra/
├── modules/
│   ├── vpc/          # VPC, subnets, NAT Gateway, Security Groups
│   ├── eks/          # Cluster EKS, node groups, IRSA
│   ├── rds/          # PostgreSQL Multi-AZ + pgvector, PITR
│   ├── elasticache/  # Redis cluster para BullMQ y caché
│   ├── opensearch/   # Dominio OpenSearch Multi-AZ para BM25
│   ├── cognito/      # User pools, app clients, identity pools
│   ├── s3/           # Buckets con versionado, lifecycle, encryption
│   ├── monitoring/   # SigNoz en EKS, CloudWatch dashboards, alertas
│   └── cdn/          # CloudFront, WAF rules, ACM certificates
├── environments/
│   ├── dev/
│   ├── staging/
│   └── prod/
└── .gitlab-ci.yml
```

### 8.2 Workspaces

| Workspace | Propósito | Escala | Auto-destroy |
|---|---|---|:---:|
| `dev` | Desarrollo, feature branches | Mínima: t3.medium, Single-AZ | Sí, fuera de horario |
| `staging` | QA automatizado, demos, load testing | Media: t3.large, Multi-AZ | No |
| `prod` | Producción, SLA 99.9% | Completa: m5.xlarge+, Multi-AZ, auto-scaling | No |

### 8.3 Remote State y Locking

- **Backend:** S3 bucket dedicado por entorno (`infra-state-dev`, `infra-state-staging`, `infra-state-prod`)
- **Locking:** DynamoDB table para prevenir applies concurrentes
- **Encryption:** SSE-S3 en el bucket de state
- **Versionado:** habilitado en el bucket de state para rollback del state file
- El pipeline de GitLab CI requiere **aprobación manual** para `terraform apply` en staging y prod

---

## 9. Pipeline CI/CD (GitLab)

### 9.1 Stages del Pipeline

| Stage | Jobs | Criterio de éxito | Bloquea siguiente |
|---|---|---|:---:|
| 1. Build | Build Docker image, lint | Imagen sin errores, lint sin warnings críticos | Sí |
| 2. Unit | pytest, Jest, coverage | Cobertura ≥ 80% en todos los servicios | Sí |
| 3. Integration | API contracts, connector tests | Todos los tests de integración pasan | Sí |
| 4. Deploy Staging | Helm upgrade en EKS staging | Smoke test: `/health` de todos los servicios responde 200 | Sí |
| 5. QA Gate | RAGAS + Playwright + k6 (paralelo) | Los 3 jobs deben pasar sus thresholds | Sí |
| 6. Deploy Prod | Helm upgrade blue-green en EKS prod | Health check post-deploy. Rollback automático si falla. | — |

### 9.2 Estrategia de Deploy en Producción

- **Blue-green deployment:** siempre hay dos versiones de cada servicio en EKS (blue = actual, green = nueva)
- El tráfico se migra gradualmente: **10% → 50% → 100%** en ventanas de 5 minutos
- Si el health check falla en cualquier porcentaje, **rollback automático** a blue sin intervención manual
- El rollback debe completarse en menos de **2 minutos**
- Notificación a Mattermost en cada deploy exitoso y en cada rollback

> **Regla de oro:** ningún deploy manual a producción. Todo debe pasar por el pipeline. Los accesos directos a producción están bloqueados por IAM policies salvo break-glass con aprobación de dos personas.

---

## 10. Roadmap de Implementación

| Fase | Duración | Entregables | Criterio de aceptación |
|---|---|---|---|
| **Fase 0 — Fundaciones** | 2 semanas | Terraform base (VPC, EKS, RDS, Redis), GitLab CI/CD esqueleto, Cognito básico, estructura de repositorios | Infra de dev deployada, pipeline corriendo, dev puede hacer un hello world en EKS |
| **Fase 1 — MVP** | 4 semanas | Conectores Drive + OpenProject, pipeline de ingesta async, RAG básico con pgvector, UI de chat mínima, RBAC operativo, un proyecto piloto funcional | El equipo puede hacer consultas en lenguaje natural sobre un proyecto real y obtener respuestas con fuentes citadas |
| **Fase 2 — Transcripts** | 3 semanas | Pipeline Whisper STT, conector de videollamadas y transcripts, retrieval híbrido con OpenSearch BM25, RAGAS QA gate | Se pueden consultar decisiones tomadas en reuniones grabadas. RAGAS pasa los thresholds en CI. |
| **Fase 3 — Generación** | 3 semanas | Generación de documentos (DOCX + PDF), Playwright E2E completo, k6 load testing, observabilidad completa con alertas | Un analista puede generar una especificación funcional completa desde la UI. QA Gate completo en CI. |
| **Fase 4 — Enterprise** | 4 semanas | Multi-organización, Terraform prod completo, deploy blue-green, SLA 99.9%, Mattermost Bot, onboarding de múltiples proyectos | El producto está listo para ser ofrecido a múltiples clientes. Prod deployado. Documentación de operaciones completa. |

### 10.1 Definición de Done (DoD)

Un requerimiento se considera completo cuando:

1. El código está en `main` con code review aprobado de al menos un par
2. Unit tests con cobertura ≥ 80% del nuevo código
3. Integration test cubriendo el happy path y al menos un caso de error
4. El pipeline de CI pasa completo (incluyendo QA Gate en staging)
5. OpenTelemetry instrumentado en el nuevo código con los spans requeridos
6. La documentación de la API está actualizada (OpenAPI spec)
7. El Terraform está actualizado si el cambio afecta infraestructura

---

## 11. Referencia de API (v1)

Todos los endpoints requieren `Authorization: Bearer {jwt}`. Las respuestas de error siguen el formato RFC 7807 (Problem Details).

### 11.1 Query

**`POST /api/v1/query`**

```json
// Request
{
  "question": "¿Cuál fue la decisión sobre el módulo de pagos en el Q3?",
  "project_id": "proj_abc123",
  "filters": {
    "source_type": ["openproject", "transcript"],
    "date_from": "2025-01-01",
    "date_to": "2025-12-31"
  }
}

// Response 200
{
  "answer": "En la reunión del 14 de octubre se decidió...",
  "sources": [
    {
      "id": "chunk_xyz",
      "url": "https://drive.google.com/...",
      "type": "transcript",
      "excerpt": "...decidimos postponer el módulo...",
      "date": "2025-10-14"
    }
  ],
  "confidence": 0.91
}
```

Roles: todos.

---

### 11.2 Generación de Documentos

**`POST /api/v1/documents/generate`**

```json
// Request
{
  "project_id": "proj_abc123",
  "type": "functional_spec",  // "functional_spec" | "meeting_summary" | "test_cases" | "module_overview"
  "context_query": "módulo de facturación recurrente",
  "format": "docx"  // "docx" | "pdf"
}

// Response 202 Accepted
{
  "job_id": "job_789",
  "status_url": "/api/v1/jobs/job_789"
}
```

Roles: PM, Analista Funcional, QA Analyst, Org Admin.

---

### 11.3 Ingesta de Fuentes

**`POST /api/v1/projects/{project_id}/sources`**

```json
// Request — Google Drive
{
  "type": "google_drive",
  "config": {
    "folder_id": "1aBcDeFgHiJkLmNoPqRsTuVwXyZ",
    "watch_changes": true
  }
}

// Request — OpenProject
{
  "type": "openproject",
  "config": {
    "base_url": "https://openproject.mobeats.internal",
    "api_key": "...",
    "project_identifier": "legacy-billing"
  }
}

// Response 202 Accepted
{
  "source_id": "src_456",
  "status": "queued"
}
```

Roles: PM, Org Admin.

---

### 11.4 Validación de Casos de Prueba

**`POST /api/v1/validate/test-case`**

```json
// Request
{
  "project_id": "proj_abc123",
  "test_case": "El sistema debe rechazar facturas con monto negativo"
}

// Response 200
{
  "validated": true,
  "related_specs": [
    {
      "ticket_id": "RQ-142",
      "url": "https://openproject.mobeats.internal/work_packages/142",
      "excerpt": "El sistema no debe permitir montos negativos en ninguna transacción..."
    }
  ],
  "gaps": []
}
```

Roles: QA Analyst, Analista Funcional, PM, Org Admin.

---

### 11.5 Status de Jobs Asincrónicos

**`GET /api/v1/jobs/{job_id}`**

```json
// Response 200 — en progreso
{
  "job_id": "job_789",
  "status": "processing",  // "queued" | "processing" | "done" | "failed"
  "progress": 65,
  "created_at": "2026-04-13T10:00:00Z"
}

// Response 200 — completado
{
  "job_id": "job_789",
  "status": "done",
  "result": {
    "download_url": "https://s3.amazonaws.com/...",
    "expires_at": "2026-04-14T10:00:00Z"
  }
}
```

Roles: todos.

---

*Documento generado para Mobeats Software Factory — v1.0.0 — Confidencial*
