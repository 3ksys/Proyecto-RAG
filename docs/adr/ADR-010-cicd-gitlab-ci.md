# ADR-010 — CI/CD: GitLab CI

| Campo | Valor |
|-------|-------|
| ID | ADR-010 |
| Fecha | 2026-06-01 |
| Autores | Equipo Mobeats |

## Estado: Decidido — con una parte NO implementada

> ⚠️ **IMPORTANTE — la decisión sobre el executor de los runners nunca se materializó.** Este ADR dice
> Kubernetes executor en el namespace `mobeats-kb-infra`; lo que corre de verdad es un
> runner **`docker+machine` externo y privilegiado**. Ver
> [Estado real del runner](#estado-real-del-runner-medido-2026-07-28) al final.
>
> El resto de la decisión (GitLab CI, los 6 stages, la modularización por `include:`,
> el registry) sí se implementó y sigue vigente.
>
> La sección **Decisión** se deja intacta a propósito: un ADR es el registro de lo que
> se decidió en su momento, no un documento de estado. Para saber qué corre hoy, la
> sección de estado real es la autoridad.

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

> ⚠️ **Este párrafo NO describe la realidad.** Nunca se implementó. Ver
> [Estado real del runner](#estado-real-del-runner-medido-2026-07-28).

En B0, los jobs `lint:backend` y `test:backend` son funcionales. Los stages `build`, `deploy-staging`, `qa-gate` y `deploy-prod` son placeholders (`when: manual`) que se implementan en B3 y B8.

## Consecuencias

- El código, el registry de imágenes y el pipeline viven en el mismo sistema: un solo login, un solo sistema de permisos, trazabilidad directa entre commit y build.
- La directiva `include:` de GitLab CI permite modularizar el pipeline sin herramientas externas. Cada stage evoluciona en su propio archivo.
- ~~K8s executor garantiza aislamiento entre jobs (pods efímeros) y escala automáticamente según la carga del pipeline.~~ **No aplica**: el executor real es `docker+machine`, que igualmente aísla (contenedor efímero por job) y autoescala (una máquina por job). Ver el estado real.
- La misma tarea que corre en CI se puede correr localmente con `task lint` / `task test`: paridad entre dev loop y pipeline.
- El pipeline es self-hosted: depende de que existan runners activos en la instancia de GitLab. Si no hay runners configurados, el pipeline no ejecuta (riesgo R1). ~~La primera tarea de la fase CI es verificar y, si es necesario, instalar el GitLab Runner con K8s executor.~~ **Resuelto de otra forma**: el runner ya existe y es externo al proyecto (cuenta Tekiio), así que no hubo que instalarlo ni depende del EKS de este stack.
- La plataforma está acoplada a GitLab; aceptable porque el repositorio ya vive ahí — no se introduce una dependencia nueva.

## Estado real del runner (medido 2026-07-28)

Medido ejecutando jobs de diagnóstico en el runner real (pipeline #7640), no inferido de
la configuración. Se documenta acá porque durante el cableado de `services:` en
`test:backend` este ADR se leyó como estado actual y llevó a **tres conclusiones
equivocadas en cadena**: que el executor era Kubernetes, que por eso el runner no era
privilegiado, y que por eso `docker:dind` estaba descartado.

| Qué | Valor medido |
|-----|--------------|
| Executor | **`docker+machine`** (no Kubernetes) |
| Runner | `AWS Autoscaling ARM Runner`, tags `arm64`/`arm`, gitlab-runner 18.1.1 |
| Ubicación | **Externo al proyecto** (cuenta Tekiio). NO vive en el EKS de este stack |
| Privilegios | **Privilegiado.** `CapEff = 000001ffffffffff` (mask lleno; el default no privilegiado es `00000000a80425fb`), bounding set con `cap_sys_admin`, `cap_sys_module`, `cap_sys_rawio` |
| Red | **`network_mode = "host"`** (ver nota de evidencia abajo) |
| Docker socket | No montado (`/var/run/docker.sock` ausente) |
| Memoria | Sin límite de cgroup (`memory.max = max`); nodo de ~8 GB |
| CPU | 2 vCPU, sin quota (`cpu.max = max 100000`) |
| `KUBERNETES_SERVICE_HOST` | Ausente — confirma que no es Kubernetes executor |

**Evidencia del host networking** (medido por comportamiento; no se leyó el `config.toml`
del runner, que es externo): el health check de services de GitLab falla con
`conflicting options: host type networking can't be used with links`, y MinIO como service
reporta bindear la IP privada del EC2 (`172.31.x.x`), que un contenedor en bridge no vería.

### Consecuencias prácticas

- **Los `services:` se alcanzan por `localhost`, nunca por su `alias`.** Los links están
  inutilizables con host networking.
- **El health check de services de GitLab no funciona.** Los avisos
  `*** WARNING: Service ... probably didn't start properly` son ruido esperado, no falla.
  Quien garantiza readiness son las fixtures (`apps/backend/tests/support/readiness.py`).
- **Los services bindean puertos del host** (5432/6379/9000/9200): dos jobs concurrentes en
  la misma máquina chocarían. Tenerlo presente antes de subir la concurrencia.
- **BuildKit rootless sigue siendo la elección correcta, pero ya no por necesidad.** El ADR
  lo justificaba como "requisito del K8s executor"; siendo el runner privilegiado, es una
  elección deliberada: no depende de privilegios (revocables) y evita Docker anidado.
- **Las variables de job se exportan con bash**, así que sus nombres deben ser
  identificadores válidos. Un nombre con punto (p. ej. `discovery.type`) rompe el job; va
  como variable del service. Cubierto por `task ci:validate`.

## Alternativas descartadas

### GitHub Actions

El repositorio no está en GitHub. Migrar a GitHub solo para el CI implicaría operar dos sistemas de control de versiones sin beneficio concreto. Descartado.

### Jenkins

Más pesado de operar que GitLab CI: requiere infraestructura dedicada, plugins para integrar con el registry de GitLab, configuración manual de pipelines. Sin ventajas concretas frente a GitLab CI nativo. Descartado.

### Drone CI / Woodpecker

Alternativas ligeras y open-source compatibles con GitLab. Válidas técnicamente, pero agregan un sistema adicional a operar cuando GitLab CI está disponible de forma nativa en el mismo host. Descartadas por simplicidad operativa.
