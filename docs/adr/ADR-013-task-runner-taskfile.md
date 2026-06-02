# ADR-013 — Task runner: Taskfile (go-task)

| Campo | Valor |
|-------|-------|
| ID | ADR-013 |
| Fecha | 2026-06-01 |
| Autores | Equipo Mobeats |

## Estado: Decidido

## Contexto

El proyecto necesita un task runner que unifique los comandos de desarrollo local (levantar el cluster, hacer deploy del chart, correr lint/tests, ver logs) y que sea usable en Windows 11 — el sistema operativo principal del equipo.

Makefile es la herramienta histórica de facto en proyectos Unix, pero tiene varias fricciones en Windows: requiere instalar `make` por separado (no viene con Windows), la sintaxis de tabs es frágil, el manejo de variables con espacios es inconsistente, y los path separators son un problema constante en entornos mixtos.

## Decisión

**Taskfile** (go-task) como task runner único para dev local y como interfaz CI. Un `Taskfile.yml` raíz orquesta las tareas de nivel de proyecto (cluster K8s, Helm), e incluye los `Taskfile.yml` de cada app (`apps/backend/Taskfile.yml`) para tareas específicas.

Los comandos de CI (`task backend:lint`, `task backend:test`) son exactamente los mismos que los comandos del dev loop local. Esta paridad elimina la clase entera de bugs "funciona en mi máquina pero no en CI".

## Consecuencias

- Binario Go cross-platform: `task` funciona igual en Windows, macOS y Linux sin instalar toolchain adicional. En Windows se instala con winget/scoop/choco.
- YAML legible: la configuración de tareas es autodocumentada (`desc:`) y listable con `task --list`.
- Includes por subdirectorio: cada app tiene su `Taskfile.yml` incluido desde la raíz, con su propio scope de tareas. Permite evolucionar las tareas del backend sin tocar el Taskfile raíz.
- Dependencias entre tareas, variables nativas, y paso de argumentos con `-- <arg>` (para `task logs -- api`).
- Hay que instalar el binario `task` explícitamente — no viene preinstalado en Linux/Mac como `make`. Documentado en los prerrequisitos del README.

## Alternativas descartadas

### Makefile

Herramienta estándar en proyectos Linux/Mac. Descartado por el target Windows-first: `make` no viene instalado en Windows y su sintaxis (tabs obligatorios, path separators Unix, variables con comportamiento distinto en PowerShell) crea fricción constante. Un proyecto que "solo funciona bien en Mac/Linux" no es aceptable para el equipo actual.

### npm scripts / package.json

Solo aplicable si el proyecto ya tiene Node.js como dependencia de tooling. Agregar Node.js solo para el task runner es overhead innecesario cuando el stack es Python + Kubernetes. Descartado.

### just

`just` es una buena alternativa a Taskfile: binario Rust cross-platform, sintaxis simple, sin tabs. Su debilidad relativa frente a Taskfile es el soporte de includes por subdirectorio (en Taskfile es first-class; en `just` requiere workarounds). Para un monorepo con múltiples apps con sus propios Taskfiles, Taskfile es más natural. Descartado por ese motivo, aunque técnicamente válido.
