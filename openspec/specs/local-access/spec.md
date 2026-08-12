# Spec: local-access

> **Capability:** `local-access`
> **Origen:** `openspec/changes/bloque-1-infraestructura-k8s/specs/local-access/spec.md` — única fuente
> que toca esta capability; su único bloque de operación es `## ADDED Requirements`.
> **Merge:** realizado al archivar `bloque-1-infraestructura-k8s`. Copia literal de los requirements: no se
> reescribió, reordenó ni tradujo nada. El encabezado de operación delta
> `## ADDED Requirements` pasa a `## Requirements` porque este archivo ya no es un delta.
> **Secciones NO normativas de este archivo (son notas, NO requirements):** (ninguna)

| Campo | Valor |
|-------|-------|
| Capability | `local-access` |
| Change | `bloque-1-infraestructura-k8s` |
| Tarea roadmap | B1.8 |
| Trazabilidad proposal | §What Changes §8 — "Documentar acceso local + Lens" |
| Naturaleza | Documentación + tareas de Taskfile (no código de aplicación) |
| Habilita | Desarrollo y debugging del equipo sobre los 4 servicios de datos en local |

---

## Requirements

### Requirement: port-forwards-documentados-por-servicio

El archivo `docs/setup/local-k8s.md` MUST contener una sección con los port-forward commands para cada uno de los 4 servicios de datos, usando los puertos locales convencionales de cada servicio. Los comandos MUST ser copy-paste ready (sin placeholders sin resolver).

Puertos locales convencionales de referencia:

| Servicio | Puerto local | Puerto remoto | Comando kubectl |
|----------|-------------|---------------|-----------------|
| PostgreSQL (CNPG rw) | 5432 | 5432 | `kubectl port-forward svc/mobeats-kb-postgres-rw 5432:5432 -n mobeats-kb-local` |
| Valkey | 6379 | 6379 | `kubectl port-forward svc/mobeats-kb-valkey 6379:6379 -n mobeats-kb-local` |
| OpenSearch | 9200 | 9200 | `kubectl port-forward svc/mobeats-kb-opensearch 9200:9200 -n mobeats-kb-local` |
| MinIO API (S3) | 9000 | 9000 | `kubectl port-forward svc/mobeats-kb-minio 9000:9000 -n mobeats-kb-local` |
| MinIO Console | 9001 | 9001 | `kubectl port-forward svc/mobeats-kb-minio 9001:9001 -n mobeats-kb-local` |

#### Scenario: documentación de port-forwards presente en docs/setup/local-k8s.md

- **GIVEN** el archivo `docs/setup/local-k8s.md`
- **WHEN** se lista su contenido
- **THEN** contiene una sección `## Port-Forwards` (o equivalente) con los 5 comandos `kubectl port-forward` de la tabla anterior
- _Verificación:_ `grep "port-forward" docs/setup/local-k8s.md | wc -l` retorna >= 4

#### Scenario: comandos port-forward son funcionales tras el deploy

- **GIVEN** el cluster desplegado con los 4 servicios en `Running`
- **WHEN** se ejecuta el port-forward de PostgreSQL en background y se intenta conectar desde el host Windows
- **THEN** `psql postgresql://app:<password>@localhost:5432/mobeats_kb -c "SELECT 1;"` retorna `1` desde la terminal del host (fuera del cluster)
- _Verificación:_ verificación manual documentada como checklist en `docs/setup/local-k8s.md §Verificación post-deploy`

---

### Requirement: taskfile-port-forward-tasks

El `Taskfile.yml` SHOULD contener tareas de conveniencia para los port-forwards más usados durante el desarrollo. Las tareas SHOULD llamarse `pf:postgres`, `pf:valkey`, `pf:opensearch`, `pf:minio` (o equivalente con namespace `pf:`).

#### Scenario: tareas pf: disponibles en Taskfile

- **GIVEN** el `Taskfile.yml` actualizado con las tareas de port-forward
- **WHEN** se ejecuta `task --list`
- **THEN** la salida incluye al menos `pf:postgres`, `pf:opensearch`, `pf:minio`
- _Verificación:_ `task --list | grep "pf:" | wc -l` retorna >= 3

#### Scenario: task pf:postgres lanza el port-forward correcto

- **GIVEN** el cluster corriendo
- **WHEN** se ejecuta `task pf:postgres`
- **THEN** el proceso `kubectl port-forward svc/mobeats-kb-postgres-rw 5432:5432 -n mobeats-kb-local` inicia y permanece en primer plano (o background según convención del Taskfile)
- _Verificación:_ `task pf:postgres &` seguido de `sleep 3 && psql postgresql://app:<pass>@localhost:5432/mobeats_kb -c "SELECT 1;"` retorna `1` con código 0

---

### Requirement: guia-lens-visualizacion

El archivo `docs/setup/local-k8s.md` MUST contener una sección que describe cómo visualizar los recursos de B1 en **Lens** (Kubernetes IDE). La sección MUST cubrir al menos: cómo ver los pods del namespace `mobeats-kb-local`, cómo navegar a los PVCs, y cómo ver los CRDs de CloudNativePG (el recurso `Cluster`).

#### Scenario: sección Lens presente en la documentación

- **GIVEN** `docs/setup/local-k8s.md`
- **WHEN** se busca la sección de Lens
- **THEN** el archivo contiene una sección `## Lens` (o `## Visualización en Lens`) con instrucciones paso a paso para: (1) agregar el cluster local de Docker Desktop a Lens, (2) navegar al namespace `mobeats-kb-local`, (3) localizar los CRDs de CNPG bajo `Custom Resources > clusters.postgresql.cnpg.io`
- _Verificación:_ `grep -i "lens" docs/setup/local-k8s.md | wc -l` retorna >= 3

---

### Requirement: guia-credenciales-dev

El archivo `docs/setup/local-k8s.md` MUST contener una sección que documente cómo obtener las credenciales dev de cada servicio desde los Secrets de Kubernetes (para uso en port-forward local y herramientas de escritorio como DBeaver, RedisInsight, etc.).

#### Scenario: instrucciones para extraer credenciales de Secrets

- **GIVEN** `docs/setup/local-k8s.md`
- **WHEN** se busca la sección de credenciales
- **THEN** el archivo contiene comandos `kubectl get secret ... -o jsonpath='...' | base64 -d` para cada uno de los 4 Secrets de servicios, con ejemplos de uso de las credenciales en las herramientas locales correspondientes
- _Verificación:_ `grep "base64 -d" docs/setup/local-k8s.md | wc -l` retorna >= 4

---

### Requirement: doc-reset-limpio-pvcs

El archivo `docs/setup/local-k8s.md` MUST documentar el procedimiento de reset limpio para entornos locales, incluyendo la advertencia de que `helm uninstall` NO borra los PVCs ni el recurso `Cluster` de CNPG (comportamiento `resource-policy: keep`). Esta es una gotcha conocida de B0 (riesgo R5 del proposal).

#### Scenario: procedimiento de reset limpio documentado

- **GIVEN** `docs/setup/local-k8s.md`
- **WHEN** se busca la sección de reset
- **THEN** el archivo contiene una sección `## Reset limpio` (o `## Cleanup`) que incluye:
  - La advertencia sobre PVCs huérfanos tras `helm uninstall`
  - Los comandos para borrar los PVCs manualmente: `kubectl delete pvc --all -n mobeats-kb-local`
  - Los comandos para borrar el recurso `Cluster` de CNPG: `kubectl delete cluster mobeats-kb-postgres -n mobeats-kb-local`
  - El orden correcto de operaciones para evitar datos viejos en una reinstalación
- _Verificación:_ `grep "kubectl delete pvc" docs/setup/local-k8s.md | wc -l` retorna >= 1
