# Spec: dev-tooling

> **Capability:** `dev-tooling`
> **Origen:** `openspec/changes/bloque-0-fundacion/specs/dev-tooling/spec.md` — única fuente
> que toca esta capability; su único bloque de operación es `## ADDED Requirements`.
> **Merge:** realizado al archivar `bloque-0-fundacion`. Copia literal de los requirements: no se
> reescribió, reordenó ni tradujo nada. El encabezado de operación delta
> `## ADDED Requirements` pasa a `## Requirements` porque este archivo ya no es un delta.
> **Secciones NO normativas de este archivo (son notas, NO requirements):** (ninguna)

## Requirements

### Requirement: taskfile-raiz-presente
El archivo `Taskfile.yml` SHALL existir en la raíz del repositorio y ser un Taskfile válido para `go-task` v3+. MUST declarar `version: "3"` en la primera línea y SHOULD usar `includes` para delegar tareas a subdirectorios.

#### Scenario: Taskfile parseado correctamente por task
- **GIVEN** el archivo `Taskfile.yml` en la raíz
- **WHEN** se ejecuta `task --list`
- **THEN** la salida lista las tareas sin errores de parsing; el código de retorno es 0
- _Verificación:_ `task --list` — código 0 y al menos 6 tareas listadas

---

### Requirement: tarea-up
El `Taskfile.yml` SHALL contener la tarea `up` que aplique el chart Helm al cluster local con `helm upgrade --install mobeats-kb charts/mobeats-kb/ -f charts/mobeats-kb/values-local.yaml -n mobeats-kb-local`. La tarea MUST crear el namespace si no existe antes de instalar el chart.

#### Scenario: task up ejecuta sin error en cluster vacío
- **GIVEN** un cluster Docker Desktop K8s corriendo y el namespace `mobeats-kb-local` creado
- **WHEN** se ejecuta `task up`
- **THEN** Helm instala o upgradea el release `mobeats-kb` sin errores; el código de retorno es 0
- _Verificación:_ `task up` seguido de `helm list -n mobeats-kb-local` muestra el release con `STATUS: deployed`; en CI se verifica con `task --list | grep -E "^\* up"` que la tarea existe

---

### Requirement: tarea-down
El `Taskfile.yml` SHALL contener la tarea `down` que desinstale el release Helm con `helm uninstall mobeats-kb -n mobeats-kb-local`. La tarea SHOULD no fallar si el release no existe (usar `--ignore-not-found` o lógica equivalente).

#### Scenario: task down limpia el release
- **GIVEN** el release `mobeats-kb` instalado en `mobeats-kb-local`
- **WHEN** se ejecuta `task down`
- **THEN** el release es removido; `helm list -n mobeats-kb-local` devuelve lista vacía
- _Verificación:_ `task --list | grep down` verifica que la tarea existe; ejecución manual en el cluster local

---

### Requirement: tarea-lint
El `Taskfile.yml` SHALL contener la tarea `lint` que ejecute en secuencia: `ruff check apps/backend/src/` y `helm lint charts/mobeats-kb/`. MUST reportar error si alguno de los dos falla (no silenciar errores con `||`).

#### Scenario: task lint detecta violaciones de ruff
- **GIVEN** un archivo Python con un import no usado en `apps/backend/src/`
- **WHEN** se ejecuta `task lint`
- **THEN** la tarea falla con código de retorno no-cero y muestra el error de `ruff`
- _Verificación:_ `task lint` en CI — falla si hay violaciones; corre en el job de lint del pipeline

---

### Requirement: tarea-test
El `Taskfile.yml` SHALL contener la tarea `test` que ejecute `pytest apps/backend/ -v` dentro del virtualenv de `uv`. MUST ejecutar los tests y propagar el código de retorno de pytest.

#### Scenario: task test corre la suite y reporta resultado
- **GIVEN** el directorio `apps/backend/tests/` con al menos el smoke test
- **WHEN** se ejecuta `task test`
- **THEN** pytest corre, imprime el resultado por pantalla, y el código de retorno refleja pass (0) o fail (no-cero)
- _Verificación:_ `task test` en CI — el job falla si pytest falla

---

### Requirement: tarea-logs
El `Taskfile.yml` SHALL contener la tarea `logs` que ejecute `kubectl logs -n mobeats-kb-local -l app.kubernetes.io/name=mobeats-kb --tail=100 --follow=false`. Si no hay pods corriendo, la tarea SHOULD terminar con un mensaje descriptivo en lugar de colgar.

#### Scenario: task logs lista logs del namespace sin colgar
- **GIVEN** el namespace `mobeats-kb-local` con pods corriendo (B1+); en B0 el namespace está vacío
- **WHEN** se ejecuta `task logs`
- **THEN** en B0 retorna sin error (posiblemente con "no resources found"); no cuelga el terminal
- _Verificación:_ `task --list | grep logs` — la tarea existe; ejecución manual post-B1

---

### Requirement: cross-platform-windows
El `Taskfile.yml` SHALL ser compatible con Windows 11 (PowerShell / cmd). Las tareas MUST evitar comandos Unix-only (`rm -rf`, `cp`, paths con `/`). SHOULD usar la variable `{{OS}}` de go-task para bifurcar comandos cuando sea necesario, o usar comandos cross-platform (`uv run`, `helm`, `kubectl`, `task`) que ya son cross-platform.

#### Scenario: task --list ejecuta en PowerShell de Windows
- **GIVEN** un entorno Windows 11 con `go-task`, `uv`, `helm`, `kubectl` instalados
- **WHEN** se ejecuta `task --list` en PowerShell
- **THEN** lista todas las tareas sin errores de sintaxis ni comandos no encontrados
- _Verificación:_ `task --list` en PowerShell — código 0 (verificación en la máquina de desarrollo Windows)

---

### Requirement: taskfile-includes
El `Taskfile.yml` raíz SHOULD usar `includes` para cargar un `Taskfile.yml` específico de backend desde `apps/backend/Taskfile.yml`. El Taskfile del backend MUST contener al menos las tareas `lint`, `test`, y `format` (esta última ejecutando `ruff format apps/backend/src/`).

#### Scenario: tareas del backend accesibles desde la raíz
- **GIVEN** el Taskfile raíz con `includes: backend: ./apps/backend/Taskfile.yml`
- **WHEN** se ejecuta `task backend:lint`
- **THEN** ejecuta `ruff check` en el backend y retorna código 0 si no hay violaciones
- _Verificación:_ `task --list | grep backend:` muestra las tareas del backend; `task backend:lint` ejecuta sin error en el skeleton inicial
