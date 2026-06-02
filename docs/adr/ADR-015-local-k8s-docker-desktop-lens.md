# ADR-015 — Kubernetes local: Docker Desktop K8s + Lens

| Campo | Valor |
|-------|-------|
| ID | ADR-015 |
| Fecha | 2026-06-01 |
| Autores | Equipo Mobeats |

## Estado: Decidido

## Contexto

Uno de los principios rectores del proyecto es la **paridad real entre entornos**: el mismo sistema de deploy (Kubernetes + Helm) debe correr en local, en staging y en producción. La única diferencia entre entornos es el archivo de values de Helm.

La arquitectura v0.1.0 §6.3 describía `docker compose up` como el mecanismo para el entorno local. Ese modelo fue derogado explícitamente durante el diseño de B0: `docker-compose` y Kubernetes son mecanismos de deploy fundamentalmente distintos — un sistema que funciona en compose puede fallar de formas inesperadas en Kubernetes (networking, health checks, resource limits, storage). La paridad real exige que local sea Kubernetes.

El equipo opera en **Windows 11 first**. La herramienta de K8s local debe funcionar sin fricción en Windows.

## Decisión

**Docker Desktop con Kubernetes habilitado** como cluster local + **Lens** como IDE de observación del cluster.

Docker Desktop ya está instalado en las máquinas del equipo para builds de imágenes. Habilitar Kubernetes es un checkbox en Settings → Kubernetes → Apply & Restart — sin instalar herramientas adicionales. El contexto `docker-desktop` queda disponible en `kubectl` automáticamente.

Lens proporciona visibilidad gráfica del cluster (pods, logs, recursos, eventos) sin necesidad de dominar `kubectl` desde el día uno. Es especialmente valioso durante el desarrollo de los primeros bloques donde el comportamiento de los pods y los logs de startup son lo que más se consulta.

`kind` (Kubernetes in Docker) queda documentado como alternativa equivalente para quien prefiera CLI o para pipelines de CI donde no hay Docker Desktop disponible.

## Consecuencias

- Paridad real local↔AWS: el mismo `helm upgrade --install` con distinto values file corre en Docker Desktop K8s y en EKS. Las diferencias de comportamiento que aparecen en staging se pueden reproducir localmente cambiando el values file.
- Cero instalación extra: Docker Desktop ya está; K8s es un checkbox. Lens es una descarga directa. El tiempo de setup para un nuevo miembro del equipo es de minutos, no de horas.
- El provisioner de storage por defecto de Docker Desktop K8s (`hostpath`) tiene gotchas documentados: los datos no persisten si se resetea el cluster K8s de Docker Desktop; solo soporta `ReadWriteOnce` (sin `ReadWriteMany`); el `storageClassName` por defecto es `hostpath`. Estos puntos están documentados en `docs/setup/local-k8s.md` para que el equipo no pierda tiempo descubriéndolos.
- El stack completo en Windows compite por RAM (riesgo R2): CloudNativePG + OpenSearch + MinIO + Keycloak + SigNoz + Ollama pueden saturar una máquina con 16 GB de RAM. Mitigación: `values-local-minimal.yaml` desactiva los componentes no esenciales para el desarrollo diario. Se recomienda asignar al menos 8 GB a Docker Desktop en Settings → Resources.

## Alternativas descartadas

### docker-compose (arquitectura v0.1.0)

`docker-compose` fue el mecanismo local descrito en la arquitectura v0.1.0. Descartado porque rompe el principio de paridad local↔prod: compose y Kubernetes son sistemas de orquestación distintos con modelos de networking, storage, health checks y resource management diferentes. Un chart de Helm que funciona en EKS puede comportarse diferente en compose. Mantener ambos introduce deuda de configuración doble. El principio es claro: Kubernetes en todos los entornos.

### kind (Kubernetes in Docker)

`kind` es una alternativa válida y técnicamente equivalente a Docker Desktop K8s: crea clusters K8s dentro de contenedores Docker, funciona en Windows/Mac/Linux, y es la herramienta estándar para CI de clusters K8s. No se elige como opción principal porque requiere un paso de instalación adicional (el binario `kind`) sobre Docker Desktop que ya está. Queda documentado como alternativa para quienes prefieran CLI pura o para pipelines de CI sin Docker Desktop.

### minikube

Similar a `kind` en propósito. Requiere instalación adicional y en Windows con Hyper-V puede tener fricciones de configuración. `kind` es más portable. Descartado en favor de Docker Desktop K8s (equipo) y `kind` (CI/CLI alternativa).
