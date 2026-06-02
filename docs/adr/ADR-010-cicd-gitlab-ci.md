# ADR-010 — CI/CD: GitLab CI

| Campo | Valor |
|-------|-------|
| ID | ADR-010 |
| Fecha | 2026-06-01 |
| Autores | Equipo Mobeats |

## Estado: Decidido

## Contexto

El proyecto necesita un pipeline de integración y deployment continuo que valide cada cambio (lint, tests), construya las imágenes de contenedor y las publique al registry, y gestione los deployments a staging y producción.

La arquitectura v0.1.0 mencionaba GitLab CI, pero AD-010 del roadmap quedó marcado como pendiente de confirmación ("doc dice GitLab; repo es git"). Se confirmó el host: `git.mobeats.com.ar/mobeatsproducts/ai-knowledgebase`, con Container Registry integrado en `:5050`.

## Decisión

**GitLab CI** como plataforma de CI/CD. Pipeline de 6 stages:

```
lint → test → build → deploy-staging → qa-gate → deploy-prod
```

La configuración se modulariza: `.gitlab-ci.yml` en la raíz define stages, variables globales e includes; los jobs concretos viven en `.gitlab/ci/{lint,test,build,deploy}.yml`. Esto mantiene el archivo raíz delgado y permite evolucionar cada stage de forma independiente.

Las imágenes de contenedor se publican al Container Registry de GitLab en `git.mobeats.com.ar:5050/mobeatsproducts/ai-knowledgebase`. El tag sigue el patrón `{branch}-{shortSHA}` en CI y SemVer en releases.

Los runners se configuran con **Kubernetes executor** corriendo en el namespace `mobeats-kb-infra`. Cada job spawnea un pod efímero — coherente con el principio "Kubernetes en todos los entornos". Para builds de imágenes se usa Kaniko o BuildKit rootless (sin Docker daemon, requisito del K8s executor).

En B0, los jobs `lint:backend` y `test:backend` son funcionales. Los stages `build`, `deploy-staging`, `qa-gate` y `deploy-prod` son placeholders (`when: manual`) que se implementan en B3 y B8.

## Consecuencias

- El código, el registry de imágenes y el pipeline viven en el mismo sistema: un solo login, un solo sistema de permisos, trazabilidad directa entre commit y build.
- La directiva `include:` de GitLab CI permite modularizar el pipeline sin herramientas externas. Cada stage evoluciona en su propio archivo.
- K8s executor garantiza aislamiento entre jobs (pods efímeros) y escala automáticamente según la carga del pipeline.
- La misma tarea que corre en CI se puede correr localmente con `task lint` / `task test`: paridad entre dev loop y pipeline.
- El pipeline es self-hosted: depende de que existan runners activos en la instancia de GitLab. Si no hay runners configurados, el pipeline no ejecuta (riesgo R1). La primera tarea de la fase CI es verificar y, si es necesario, instalar el GitLab Runner con K8s executor.
- La plataforma está acoplada a GitLab; aceptable porque el repositorio ya vive ahí — no se introduce una dependencia nueva.

## Alternativas descartadas

### GitHub Actions

El repositorio no está en GitHub. Migrar a GitHub solo para el CI implicaría operar dos sistemas de control de versiones sin beneficio concreto. Descartado.

### Jenkins

Más pesado de operar que GitLab CI: requiere infraestructura dedicada, plugins para integrar con el registry de GitLab, configuración manual de pipelines. Sin ventajas concretas frente a GitLab CI nativo. Descartado.

### Drone CI / Woodpecker

Alternativas ligeras y open-source compatibles con GitLab. Válidas técnicamente, pero agregan un sistema adicional a operar cuando GitLab CI está disponible de forma nativa en el mismo host. Descartadas por simplicidad operativa.
