# Spec: naming-conventions

> **Capability:** `naming-conventions`
> **Origen:** `openspec/changes/bloque-0-fundacion/specs/naming-conventions/spec.md` — única fuente
> que toca esta capability; su único bloque de operación es `## ADDED Requirements`.
> **Merge:** realizado al archivar `bloque-0-fundacion`. Copia literal de los requirements: no se
> reescribió, reordenó ni tradujo nada. El encabezado de operación delta
> `## ADDED Requirements` pasa a `## Requirements` porque este archivo ya no es un delta.
> **Secciones NO normativas de este archivo (son notas, NO requirements):** (ninguna)

## Requirements

### Requirement: convenciones-documentadas
El archivo `docs/conventions/naming.md` SHALL existir y documentar de forma exhaustiva las convenciones de naming del proyecto. MUST cubrir: prefijo de servicios, nombres de namespaces K8s, labels estándar, tags de imagen Docker, y formato de ADRs.

#### Scenario: documento de convenciones presente
- **GIVEN** el repositorio post-B0
- **WHEN** se accede a `docs/conventions/naming.md`
- **THEN** el archivo existe y contiene las secciones: (1) Servicios K8s, (2) Namespaces, (3) Labels K8s, (4) Tags de imagen, (5) ADRs
- _Verificación:_ revisión manual — 5 secciones presentes con ejemplos concretos

---

### Requirement: prefijo-servicios
Todos los recursos de Kubernetes (Service, Deployment, StatefulSet, Ingress, ConfigMap, Secret) del proyecto SHALL tener nombres con el prefijo `mobeats-kb-`. Los nombres de subchart generados por dependencias externas (CloudNativePG, OpenSearch, etc.) son excepción explícita: se documentan como "nombres de terceros, sin modificar".

#### Scenario: recursos del proyecto tienen prefijo correcto
- **GIVEN** cualquier template en `charts/mobeats-kb/templates/`
- **WHEN** se inspeccionan los metadatos de nombre
- **THEN** el valor de `metadata.name` en cada template propio del proyecto comienza con `mobeats-kb-`
- _Verificación:_ `helm template charts/mobeats-kb/ -f charts/mobeats-kb/values-local.yaml | grep "name:" | grep -v mobeats-kb-` devuelve solo recursos de subcharts externos (ninguno del proyecto propio); verificación manual

---

### Requirement: namespaces-por-entorno
Los namespaces de Kubernetes SHALL seguir el patrón `mobeats-kb-{entorno}` donde `{entorno}` es uno de: `local`, `staging`, `prod`, `infra`. No MUST usarse otros sufijos de entorno fuera de esta lista en los valores Helm.

#### Scenario: namespace local en values-local.yaml
- **GIVEN** el archivo `charts/mobeats-kb/values-local.yaml`
- **WHEN** se parsea la clave de namespace
- **THEN** su valor es exactamente `mobeats-kb-local`
- _Verificación:_ `yq '.global.namespace' charts/mobeats-kb/values-local.yaml` devuelve `mobeats-kb-local`

#### Scenario: namespace prod en values-aws.yaml
- **GIVEN** el archivo `charts/mobeats-kb/values-aws.yaml`
- **WHEN** se parsea la clave de namespace
- **THEN** su valor es exactamente `mobeats-kb-prod`
- _Verificación:_ `yq '.global.namespace' charts/mobeats-kb/values-aws.yaml` devuelve `mobeats-kb-prod`

---

### Requirement: labels-kubernetes-estandar
Todos los templates Helm propios del proyecto SHALL incluir los labels estándar de Kubernetes (`app.kubernetes.io/`) en `metadata.labels`:
- `app.kubernetes.io/name`: nombre del componente (sin prefijo; e.g. `api`, `worker`)
- `app.kubernetes.io/instance`: `{{ .Release.Name }}`
- `app.kubernetes.io/version`: `{{ .Chart.AppVersion }}`
- `app.kubernetes.io/managed-by`: `{{ .Release.Service }}`
- `app.kubernetes.io/part-of`: `mobeats-kb`

#### Scenario: labels estándar presentes en templates propios
- **GIVEN** cualquier template de Deployment/StatefulSet en `charts/mobeats-kb/templates/`
- **WHEN** se renderiza con `helm template`
- **THEN** los cinco labels `app.kubernetes.io/` están presentes bajo `metadata.labels`
- _Verificación:_ `helm template charts/mobeats-kb/ -f charts/mobeats-kb/values-local.yaml | grep "app.kubernetes.io/part-of"` retorna `mobeats-kb` al menos una vez; revisión manual para los cinco labels

---

### Requirement: tags-imagen-semver
Las imágenes Docker del proyecto SHALL seguir el patrón de tag: `{registry}/{project}/{service}:{semver}-{branch}-{shortSHA}` en entornos de CI, y `{service}:local` para builds locales de desarrollo. El tag `:latest` MUST NOT usarse en charts Helm (ni en `values-local.yaml` ni en `values-aws.yaml`).

#### Scenario: values-local no usa tag :latest
- **GIVEN** el archivo `charts/mobeats-kb/values-local.yaml`
- **WHEN** se parsea
- **THEN** ningún campo de imagen apunta al tag `latest`; se usa `local` o un semver placeholder como `0.1.0-main-0000000`
- _Verificación:_ `grep -r "tag: latest" charts/mobeats-kb/values*.yaml` devuelve vacío

---

### Requirement: formato-adrs
Los archivos ADR SHALL seguir el formato `ADR-{NNN}-{slug}.md` donde `{NNN}` es un número de tres dígitos con cero-padding (p.ej. `001`, `008`, `010`) y `{slug}` es un identificador kebab-case del tema. Los ADRs MUST almacenarse en `docs/adr/`.

#### Scenario: archivos ADR siguen el formato
- **GIVEN** todos los archivos `.md` dentro de `docs/adr/`
- **WHEN** se inspeccionan sus nombres
- **THEN** cada nombre cumple el patrón `ADR-[0-9]{3}-[a-z0-9-]+\.md`
- _Verificación:_ `ls docs/adr/ | grep -Pv "^ADR-[0-9]{3}-[a-z0-9-]+\.md$"` devuelve vacío (ningún archivo con formato incorrecto)

---

### Requirement: convenciones-aplicadas-en-scaffold
El scaffold de B0 (charts, backend, namespaces) SHALL demostrar las convenciones documentadas. No es suficiente documentarlas sin aplicarlas: el código scaffolded actúa como ejemplo de referencia.

#### Scenario: scaffold es consistente con el documento de convenciones
- **GIVEN** el namespace en `values-local.yaml` y los labels en los templates Helm
- **WHEN** se comparan contra las convenciones en `docs/conventions/naming.md`
- **THEN** no hay contradicciones: los namespaces usan el patrón correcto, los labels están presentes, los tags no usan `:latest`
- _Verificación:_ revisión cruzada manual entre `docs/conventions/naming.md` y los archivos de scaffold durante el proceso de revisión de B0
