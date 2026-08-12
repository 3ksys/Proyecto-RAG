# Spec: repo-structure

> **Capability:** `repo-structure`
> **Origen:** `openspec/changes/bloque-0-fundacion/specs/repo-structure/spec.md` — única fuente
> que toca esta capability; su único bloque de operación es `## ADDED Requirements`.
> **Merge:** realizado al archivar `bloque-0-fundacion`. Copia literal de los requirements: no se
> reescribió, reordenó ni tradujo nada. El encabezado de operación delta
> `## ADDED Requirements` pasa a `## Requirements` porque este archivo ya no es un delta.
> **Secciones NO normativas de este archivo (son notas, NO requirements):** (ninguna)

## Requirements

### Requirement: monorepo-layout
El repositorio SHALL contener exactamente las siguientes carpetas de primer nivel: `apps/`, `charts/`, `infra/`, `docs/`, `.gitlab/`, `scripts/`, y el archivo `Taskfile.yml` en la raíz.

#### Scenario: carpetas de primer nivel presentes
- **GIVEN** un clon fresco del repositorio en la rama `main`
- **WHEN** se lista el contenido de la raíz
- **THEN** deben existir los directorios `apps/`, `charts/`, `infra/`, `docs/`, `.gitlab/`, `scripts/` y el archivo `Taskfile.yml`
- _Verificación:_ `ls` manual o test de fixture en CI que valide la existencia de cada path

---

### Requirement: apps-subdirectories
Dentro de `apps/` el repositorio SHALL contener `apps/backend/` y `apps/frontend/` como subdirectorios raíz de sus respectivas aplicaciones. No MUST haber otros subdirectorios en `apps/` en B0.

#### Scenario: backend y frontend placeholders presentes
- **GIVEN** el árbol de directorios bajo `apps/`
- **WHEN** se inspecciona `apps/`
- **THEN** existen `apps/backend/` y `apps/frontend/`; `apps/frontend/` puede ser un placeholder mínimo (un único `README.md`)
- _Verificación:_ `find apps/ -maxdepth 1 -type d` en CI (o equivalente en Windows: `Get-ChildItem apps\`)

---

### Requirement: infra-terraform-skeleton
El directorio `infra/terraform/` SHALL existir con la estructura mínima de módulos, aunque los módulos estén vacíos. Los módulos MUST tener al menos un archivo `README.md` indicando que serán completados en B8.

#### Scenario: estructura de módulos Terraform presente
- **GIVEN** el árbol bajo `infra/`
- **WHEN** se inspecciona `infra/terraform/`
- **THEN** existen subdirectorios `infra/terraform/modules/` e `infra/terraform/envs/`; cada uno contiene al menos un `README.md`
- _Verificación:_ `ls infra/terraform/modules/ infra/terraform/envs/` — ambos devuelven contenido

---

### Requirement: docs-adr-directory
El directorio `docs/adr/` SHALL existir y estar preparado para recibir archivos ADR con el formato `ADR-NNN-slug.md`.

#### Scenario: directorio ADR creado
- **GIVEN** el árbol bajo `docs/`
- **WHEN** se inspecciona `docs/adr/`
- **THEN** el directorio existe y contiene al menos un archivo ADR (el primero creado en B0)
- _Verificación:_ `ls docs/adr/*.md` devuelve al menos un resultado

---

### Requirement: gitignore-presente
El repositorio SHALL tener un `.gitignore` configurado para Python (`__pycache__`, `.venv`, `*.pyc`, `.mypy_cache`, `.ruff_cache`), Helm (`charts/*/charts/`, `charts/*/Chart.lock`), y herramientas generales (`.env`, `*.log`, `.DS_Store`).

#### Scenario: artefactos de build no trackeados
- **GIVEN** el `.gitignore` en la raíz
- **WHEN** se ejecuta `git status` con un `.venv/` presente localmente
- **THEN** el directorio `.venv/` aparece como `ignored`, no como `untracked`
- _Verificación:_ `git check-ignore -v .venv` retorna una regla activa

---

### Requirement: readme-raiz
El archivo `README.md` en la raíz SHALL documentar: el propósito del proyecto, cómo instalar las herramientas de desarrollo (`uv`, `task`, `kubectl`, `helm`, `docker`), cómo ejecutar `task up` para levantar el entorno local, y un link a `docs/adr/` para las decisiones de arquitectura.

#### Scenario: README describe el arranque del proyecto
- **GIVEN** el `README.md` en la raíz
- **WHEN** se lo abre
- **THEN** contiene secciones "Prerrequisitos", "Instalación", "Desarrollo local" y "ADRs"; cada sección tiene al menos un comando o link concreto
- _Verificación:_ revisión manual de la estructura del README
