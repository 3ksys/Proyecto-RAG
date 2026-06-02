# Convenciones de Naming — Mobeats Knowledge Platform

| Campo | Valor |
|-------|-------|
| Versión | 1.0.0 |
| Fecha | 2026-06-01 |
| Estado | Activo |
| Scope | Todo el proyecto (K8s, CI/CD, docs) |

> Estas convenciones son vinculantes desde B0. Cualquier excepción debe justificarse en un ADR. Los templates de Helm y el `_helpers.tpl` las implementan automáticamente — no es posible crear un recurso con nombre incorrecto usando los helpers.

---

## 1. Servicios Kubernetes (workloads)

**Patrón:** `mobeats-kb-{rol}`

El prefijo `mobeats-kb-` es fijo y aplica a todos los recursos propios del proyecto (Deployments, Services, ConfigMaps, Secrets, ServiceAccounts). El sufijo `{rol}` identifica la función del componente.

| Componente | Nombre K8s | Notas |
|-----------|-----------|-------|
| API FastAPI | `mobeats-kb-api` | Deployment + Service |
| Workers Arq | `mobeats-kb-worker` | Deployment — misma imagen que la API, distinto `CMD` |
| RAG Engine | `mobeats-kb-rag` | Deployment |
| Frontend Next.js | `mobeats-kb-frontend` | Deployment + Service (B6) |

**Ejemplos de recursos derivados:**

```yaml
# Service
apiVersion: v1
kind: Service
metadata:
  name: mobeats-kb-api
  namespace: mobeats-kb-local

# ConfigMap
apiVersion: v1
kind: ConfigMap
metadata:
  name: mobeats-kb-api-config
```

Los recursos de terceros (CloudNativePG operator, OpenSearch, MinIO) mantienen sus nombres propios — el prefijo `mobeats-kb-` aplica solo a los recursos que el proyecto define directamente.

---

## 2. Namespaces

**Patrón:** `mobeats-kb-{entorno}`

| Namespace | Propósito |
|-----------|-----------|
| `mobeats-kb-local` | Workloads de la app + servicios de datos en desarrollo local |
| `mobeats-kb-infra` | Operators y componentes de plataforma (CloudNativePG operator, ingress-nginx) — compartido entre entornos |
| `mobeats-kb-staging` | Entorno de staging en AWS (B8) |
| `mobeats-kb-prod` | Entorno de producción en AWS (B8) |

**Regla:** los workloads de la aplicación y los operators de plataforma van en namespaces separados. El operator de CloudNativePG va en `mobeats-kb-infra`; el cluster de Postgres que gestiona ese operator va en `mobeats-kb-local` (o el namespace del entorno correspondiente).

---

## 3. Labels Kubernetes

Todos los recursos propios del proyecto incluyen los 5 labels estándar `app.kubernetes.io/*` más el label de entorno propio.

**Labels obligatorios:**

| Label | Valor ejemplo | Descripción |
|-------|--------------|-------------|
| `app.kubernetes.io/name` | `mobeats-kb-api` | Nombre del componente (coincide con el nombre del recurso K8s) |
| `app.kubernetes.io/part-of` | `mobeats-kb` | Sistema al que pertenece el componente (siempre `mobeats-kb`) |
| `app.kubernetes.io/version` | `0.2.0` | Versión de la aplicación (del `Chart.appVersion`) |
| `app.kubernetes.io/managed-by` | `Helm` | Herramienta que gestiona el recurso |
| `app.kubernetes.io/component` | `api` | Rol funcional: `api`, `worker`, `rag`, `frontend` |
| `mobeats.io/env` | `local` | Entorno: `local`, `staging`, `prod` |

**Ejemplo en un Deployment:**

```yaml
metadata:
  name: mobeats-kb-api
  namespace: mobeats-kb-local
  labels:
    app.kubernetes.io/name: mobeats-kb-api
    app.kubernetes.io/part-of: mobeats-kb
    app.kubernetes.io/version: "0.2.0"
    app.kubernetes.io/managed-by: Helm
    app.kubernetes.io/component: api
    mobeats.io/env: local
spec:
  selector:
    matchLabels:
      app.kubernetes.io/name: mobeats-kb-api
      app.kubernetes.io/component: api
```

El label `app.kubernetes.io/component` es el que usan las tareas de Taskfile para seleccionar pods:

```bash
task logs -- api
# → kubectl logs -l app.kubernetes.io/component=api
```

---

## 4. Tags de imagen de contenedor

**Registry:** `git.mobeats.com.ar:5050/mobeatsproducts/ai-knowledgebase`

**Patrón de tag en CI:**
```
{registry}/{project}/{service}:{semver}-{branch}-{shortSHA}
```

**Patrón de tag en releases (SemVer):**
```
{registry}/{project}/{service}:{major}.{minor}.{patch}
```

| Contexto | Ejemplo de tag | Descripción |
|----------|---------------|-------------|
| CI (rama feature) | `git.mobeats.com.ar:5050/.../api:0.2.0-feature-auth-9f8e7d6` | branch-shortSHA identifica el build |
| CI (rama main) | `git.mobeats.com.ar:5050/.../api:0.2.0-main-a1b2c3d` | Build de integración |
| Release | `git.mobeats.com.ar:5050/.../api:0.2.0` | SemVer limpio para deploy a prod |
| Dev local (manual) | `mobeats-kb-api:local` | Solo para builds locales manuales, nunca en charts |

**Reglas:**

- `:latest` está **PROHIBIDO** en los charts de Helm (en ningún `values*.yaml` ni en ningún template). `:latest` hace los deployments no reproducibles y rompe el rollback.
- El tag `IMAGE_TAG` en GitLab CI se construye como `${CI_COMMIT_REF_SLUG}-${CI_COMMIT_SHORT_SHA}`.
- `api` y `worker` comparten imagen — el mismo tag, distinto `command` en el Deployment.

---

## 5. ADRs (Architecture Decision Records)

**Patrón de nombre de archivo:** `ADR-{NNN}-{slug}.md`

| Campo | Regla |
|-------|-------|
| Prefijo | `ADR-` (mayúsculas) |
| Número | Tres dígitos con cero a la izquierda: `001`, `008`, `015` |
| Separador | Guión `-` |
| Slug | Kebab-case en minúsculas, descriptivo de la decisión |
| Extensión | `.md` |
| Ubicación | `docs/adr/` |

**Ejemplos:**

```
docs/adr/ADR-001-python-fastapi-backend.md
docs/adr/ADR-002-jwt-revocation-redis-blacklist.md
docs/adr/ADR-008-queue-arq.md
docs/adr/ADR-015-local-k8s-docker-desktop-lens.md
```

**Numeración:** los IDs del roadmap se conservan donde existen (AD-001 → ADR-001, AD-002 → ADR-002, etc.). Las decisiones de fundación que el roadmap no numeró usan IDs desde ADR-011 en adelante.

**Secciones obligatorias en cada ADR:**

1. `## Estado: Decidido` (o `Propuesto`, `Derogado`)
2. `## Contexto`
3. `## Decisión`
4. `## Consecuencias`
5. `## Alternativas descartadas`
