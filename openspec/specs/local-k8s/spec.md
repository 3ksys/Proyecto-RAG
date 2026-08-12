# Spec: local-k8s

> **Capability:** `local-k8s`
> **Origen:** `openspec/changes/bloque-0-fundacion/specs/local-k8s/spec.md` — única fuente
> que toca esta capability; su único bloque de operación es `## ADDED Requirements`.
> **Merge:** realizado al archivar `bloque-0-fundacion`. Copia literal de los requirements: no se
> reescribió, reordenó ni tradujo nada. El encabezado de operación delta
> `## ADDED Requirements` pasa a `## Requirements` porque este archivo ya no es un delta.
> **Secciones NO normativas de este archivo (son notas, NO requirements):** (ninguna)

## Requirements

### Requirement: setup-documentado
El directorio `docs/` SHALL contener el archivo `docs/setup/local-k8s.md` que documente paso a paso cómo preparar el entorno local de Kubernetes. La guía MUST cubrir: activar Kubernetes en Docker Desktop, instalar Lens, verificar que `kubectl` apunta al contexto local, crear el namespace `mobeats-kb-local`, e instalar `ingress-nginx`.

#### Scenario: guía existe y cubre los pasos mínimos
- **GIVEN** el archivo `docs/setup/local-k8s.md`
- **WHEN** se lo revisa
- **THEN** contiene secciones sobre: (1) activar K8s en Docker Desktop, (2) verificar `kubectl config current-context`, (3) instalar Lens, (4) crear namespace `mobeats-kb-local`, (5) instalar `ingress-nginx` vía Helm, (6) gotcha de PVC `hostpath`
- _Verificación:_ revisión manual — checklist de 6 ítems presentes en el documento

---

### Requirement: namespace-creado-reproducible
La guía SHALL incluir el comando exacto para crear el namespace `mobeats-kb-local`, y el namespace MUST poder crearse de forma idempotente (sin error si ya existe). El comando recomendado es `kubectl create namespace mobeats-kb-local --dry-run=client -o yaml | kubectl apply -f -` o un manifest YAML en `infra/k8s/namespace.yaml`.

#### Scenario: namespace creatable con un solo comando
- **GIVEN** la guía de setup o el manifest en `infra/k8s/namespace.yaml`
- **WHEN** se ejecuta el comando indicado dos veces seguidas en un cluster vacío
- **THEN** la segunda ejecución no falla con `AlreadyExists`; el namespace `mobeats-kb-local` existe y tiene `STATUS: Active`
- _Verificación:_ `kubectl get namespace mobeats-kb-local` muestra `Active`; el comando se puede ejecutar dos veces sin error (idempotencia manual)

---

### Requirement: ingress-nginx-documentado
La guía SHALL documentar la instalación de `ingress-nginx` usando el chart oficial (`https://kubernetes.github.io/ingress-nginx`) con el comando `helm upgrade --install ingress-nginx ingress-nginx/ingress-nginx -n ingress-nginx --create-namespace`. SHOULD indicar el comando de verificación: `kubectl get pods -n ingress-nginx`.

#### Scenario: ingress-nginx instalable según la guía
- **GIVEN** la guía `docs/setup/local-k8s.md`
- **WHEN** se siguen los pasos en un Docker Desktop K8s fresco
- **THEN** `kubectl get pods -n ingress-nginx` muestra al menos un pod con `STATUS: Running`
- _Verificación:_ manual — seguir la guía y verificar el pod (no se puede automatizar en CI sin un cluster live)

---

### Requirement: gotcha-pvc-hostpath-documentado
La guía SHALL documentar el gotcha de PVC con `hostpath` en Docker Desktop: que los PersistentVolumeClaims de tipo `hostpath` se montan en el filesystem de la VM de Docker, no del host Windows/Mac, y que hay que usar la `StorageClass` `hostpath` (que Docker Desktop provee automáticamente). MUST incluir el comando para verificar la `StorageClass` disponible: `kubectl get storageclass`.

#### Scenario: gotcha documentado y verificable
- **GIVEN** el apartado "Gotchas" en `docs/setup/local-k8s.md`
- **WHEN** se lo lee
- **THEN** menciona explícitamente: (1) que los PVCs en Docker Desktop usan `hostpath` y el filesystem está en la VM, (2) el comando `kubectl get storageclass` para verificar la `StorageClass` disponible, (3) que no se requiere instalar un provisioner adicional
- _Verificación:_ revisión manual del apartado

---

### Requirement: lens-configuracion-documentada
La guía SHALL documentar cómo conectar Lens al contexto de Docker Desktop K8s: que Lens lee automáticamente `~/.kube/config` y que el contexto a seleccionar es `docker-desktop`. SHOULD incluir un screenshot o descripción de la pantalla de Lens donde se ve el namespace `mobeats-kb-local`.

#### Scenario: instrucciones de Lens presentes
- **GIVEN** la sección de Lens en `docs/setup/local-k8s.md`
- **WHEN** se la lee
- **THEN** indica que Lens detecta automáticamente el contexto `docker-desktop` desde `~/.kube/config` y cómo navegar hasta el namespace `mobeats-kb-local`
- _Verificación:_ revisión manual de la sección

---

### Requirement: task-context-muestra-namespace
El `Taskfile.yml` SHALL contener una tarea `context` que ejecute `kubectl config current-context` y `kubectl get namespaces` para dar visibilidad rápida del estado del cluster. Su output SHOULD ser visible en la terminal sin flags adicionales.

#### Scenario: task context ejecuta sin error
- **GIVEN** un cluster Docker Desktop K8s corriendo y el namespace `mobeats-kb-local` creado
- **WHEN** se ejecuta `task context`
- **THEN** la salida muestra el contexto activo (`docker-desktop`) y lista los namespaces incluyendo `mobeats-kb-local`; el código de retorno es 0
- _Verificación:_ `task context` en la terminal del desarrollador — salida observable manualmente; en CI se verifica que la tarea existe con `task --list | grep context`
