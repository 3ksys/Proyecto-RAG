# ADR-014 — Topología del repositorio: Monorepo

| Campo | Valor |
|-------|-------|
| ID | ADR-014 |
| Fecha | 2026-06-01 |
| Autores | Equipo Mobeats |

## Estado: Decidido

## Contexto

El proyecto tiene varios componentes que deben versionarse y desplegarse en conjunto: el backend Python/FastAPI, el frontend Next.js (B6), los charts de Helm, la infraestructura Terraform (B8) y la documentación. La pregunta es si estos componentes viven en un único repositorio Git (monorepo) o en repositorios separados (multi-repo / polyrepo).

Los componentes están acoplados por contrato: un cambio en un endpoint del backend requiere actualizar el template Helm correspondiente y potencialmente el cliente del frontend. En multi-repo, ese cambio cross-cutting requiere tres PRs coordinados en tres repositorios distintos. En monorepo, es un único PR atómico.

El equipo es pequeño (greenfield) y todos los componentes están en desarrollo activo simultáneo durante los primeros bloques.

## Decisión

**Monorepo** en `git.mobeats.com.ar/mobeatsproducts/ai-knowledgebase`. Un solo repositorio Git contiene backend, frontend, charts, infra y docs.

La estructura de primer nivel:
- `apps/` — deployables (backend, frontend)
- `charts/` — chart umbrella Helm (transversal a los apps)
- `infra/` — Terraform (B8)
- `docs/` — ADRs, arquitectura, convenciones, setup
- `.gitlab/ci/` — pipeline modularizado

El pipeline es selectivo por defecto: los jobs de backend solo corren cuando cambia `apps/backend/**` (regla `rules:changes` de GitLab CI). Esto mitiga el problema de "todo el pipeline corre en cada commit" a medida que el repo crece.

## Consecuencias

- Cambios cross-cutting (endpoint + template Helm + cliente frontend) son atómicos en un solo PR. Trazabilidad completa: un commit = un estado coherente del sistema completo.
- Una sola fuente de verdad para versiones, ADRs y convenciones. No hay que coordinar entre repositorios para saber qué versión del chart despliega qué versión del backend.
- Refactors globales (renombrar un servicio, cambiar un contrato) no requieren coordinar PRs en N repositorios.
- El repositorio crece con el tiempo. La mitigación es el pipeline selectivo (`rules:changes`) y el sistema de namespaces por app dentro del monorepo.
- Los permisos granulares por componente son más complejos en monorepo que con repos separados. En la práctica, con un equipo chico y componentes íntimamente relacionados, esto no es una limitación real.

## Alternativas descartadas

### Multi-repo (un repo por servicio/componente)

Aísla los componentes y permite permisos más granulares. El costo es la coordinación: un cambio cross-cutting requiere PRs coordinados en N repositorios, historial de versiones fragmentado, y la necesidad de un mecanismo para mantener en sync las versiones del chart con las versiones del backend. Para un equipo chico en greenfield con componentes fuertemente acoplados, es sobra-ingeniería que agrega fricción sin beneficio real en esta etapa. Descartado.
