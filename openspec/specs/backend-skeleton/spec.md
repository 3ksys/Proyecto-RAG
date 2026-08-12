# Spec: backend-skeleton

> **Capability:** `backend-skeleton`
> **Origen:** `openspec/changes/bloque-0-fundacion/specs/backend-skeleton/spec.md` — única fuente
> que toca esta capability; su único bloque de operación es `## ADDED Requirements`.
> **Merge:** realizado al archivar `bloque-0-fundacion`. Copia literal de los requirements: no se
> reescribió, reordenó ni tradujo nada. El encabezado de operación delta
> `## ADDED Requirements` pasa a `## Requirements` porque este archivo ya no es un delta.
> **Secciones NO normativas de este archivo (son notas, NO requirements):** (ninguna)

## Requirements

### Requirement: hexagonal-layer-structure
El directorio `apps/backend/src/mobeats_kb/` SHALL existir y contener exactamente las capas: `domain/`, `ports/`, `application/`, `infrastructure/adapters/`, `api/`, y `rag/`. Cada capa MUST tener al menos un `__init__.py` para ser un paquete Python válido.

#### Scenario: capas hexagonales presentes
- **GIVEN** el árbol de directorios bajo `apps/backend/src/mobeats_kb/`
- **WHEN** se lista el contenido
- **THEN** existen los seis subdirectorios (`domain/`, `ports/`, `application/`, `infrastructure/adapters/`, `api/`, `rag/`) y cada uno tiene su `__init__.py`
- _Verificación:_ `python -c "import mobeats_kb.domain, mobeats_kb.ports, mobeats_kb.application, mobeats_kb.api, mobeats_kb.rag"` ejecuta sin `ImportError`

---

### Requirement: seis-puertos-abc
El módulo `ports/` SHALL contener seis interfaces abstractas (ABC) con los nombres exactos: `StoragePort`, `AuthPort`, `LLMPort`, `QueuePort`, `SearchPort`, `EmbeddingPort`. Cada puerto MUST tener al menos un método abstracto con firma tipada.

#### Scenario: puertos importables y verificables con mypy
- **GIVEN** el archivo `apps/backend/src/mobeats_kb/ports/__init__.py` (o archivos individuales dentro del directorio)
- **WHEN** se importa cada puerto
- **THEN** cada clase hereda de `abc.ABC` y tiene al menos un método decorado con `@abc.abstractmethod`
- _Verificación:_ `mypy apps/backend/src/mobeats_kb/ports/` no reporta errores; `python -c "from mobeats_kb.ports import StoragePort, AuthPort, LLMPort, QueuePort, SearchPort, EmbeddingPort"` ejecuta sin error

---

### Requirement: dependency-rule-domain
El paquete `domain/` MUST tener cero importaciones de librerías externas (third-party). Solo puede importar de la biblioteca estándar de Python o de otros módulos dentro de `domain/` mismo. Esta regla es la ley fundamental de la arquitectura hexagonal: el dominio es puro.

#### Scenario: dominio sin dependencias externas — verificado con import-linter
- **GIVEN** el paquete `apps/backend/src/mobeats_kb/domain/`
- **WHEN** se ejecuta `lint-imports` (import-linter) con la regla `domain_independence`
- **THEN** no se reportan violaciones; si hay alguna dependencia externa en `domain/`, el check falla con salida no-cero
- _Verificación:_ `lint-imports` (configurado en `pyproject.toml` o `.importlinter`) — el job CI falla si hay violación

#### Scenario: dominio sin importaciones a capas superiores
- **GIVEN** cualquier archivo `.py` dentro de `mobeats_kb/domain/`
- **WHEN** se analiza con import-linter
- **THEN** no importa desde `mobeats_kb.api`, `mobeats_kb.application`, `mobeats_kb.infrastructure`, ni `mobeats_kb.rag`
- _Verificación:_ regla de import-linter tipo `forbidden` apuntando a esas capas desde `domain`

---

### Requirement: uv-pyproject
El archivo `apps/backend/pyproject.toml` SHALL existir y configurar `uv` como gestor de dependencias. MUST declarar: `[project]` con `name = "mobeats-kb"` y `requires-python = ">=3.12"`, sección `[tool.uv]` con `dev-dependencies` que incluya al menos `ruff`, `mypy`, `pytest`, y `import-linter`.

#### Scenario: entorno instalable con uv
- **GIVEN** el archivo `apps/backend/pyproject.toml`
- **WHEN** se ejecuta `uv sync` en `apps/backend/`
- **THEN** la instalación termina con código 0 y existe un virtualenv `.venv/` funcional
- _Verificación:_ `uv sync && uv run python -c "import fastapi"` retorna código 0 en el job CI

---

### Requirement: ruff-configurado
El archivo `apps/backend/pyproject.toml` SHALL contener una sección `[tool.ruff]` con al menos `line-length = 120`, `target-version = "py312"`, y los selectores `["E", "W", "F", "I", "UP"]` activados.

#### Scenario: ruff no reporta errores en el skeleton
- **GIVEN** el código scaffolded en `apps/backend/src/`
- **WHEN** se ejecuta `ruff check apps/backend/src/`
- **THEN** la salida es vacía y el código de retorno es 0
- _Verificación:_ `ruff check apps/backend/src/` en CI — falla si hay violaciones

---

### Requirement: mypy-configurado
El archivo `apps/backend/pyproject.toml` SHALL contener una sección `[tool.mypy]` con al menos `strict = true`, `python_version = "3.12"` y `exclude` apuntando a `.venv`. El código scaffolded MUST pasar la verificación de tipos.

#### Scenario: mypy en modo strict pasa sobre el skeleton
- **GIVEN** el código de los seis puertos y las capas vacías
- **WHEN** se ejecuta `mypy apps/backend/src/mobeats_kb/`
- **THEN** no reporta errores (`Success: no issues found`); si hay errores de tipos en el scaffold, el build falla
- _Verificación:_ `mypy apps/backend/src/mobeats_kb/` en CI — código de retorno 0

---

### Requirement: pytest-configurado
El archivo `apps/backend/pyproject.toml` SHALL contener una sección `[tool.pytest.ini_options]` con `testpaths = ["tests"]` y `pythonpath = ["src"]`. MUST existir el directorio `apps/backend/tests/` con al menos un test de smoke (por ejemplo, que verifica que los seis puertos son importables).

#### Scenario: suite de tests inicial pasa
- **GIVEN** el directorio `apps/backend/tests/` con el test de smoke
- **WHEN** se ejecuta `pytest apps/backend/`
- **THEN** todos los tests pasan y el código de retorno es 0; si no hay ningún test, pytest retorna código de error (no se acepta suite vacía)
- _Verificación:_ `pytest apps/backend/ -v` en CI

---

### Requirement: fastapi-app-base
El módulo `apps/backend/src/mobeats_kb/api/` SHALL contener un archivo `main.py` con una instancia de `FastAPI` que exponga al menos el endpoint `GET /health` retornando `{"status": "ok"}`. La app MUST arrancar sin errores con `uvicorn mobeats_kb.api.main:app`.

#### Scenario: endpoint /health responde 200
- **GIVEN** la app FastAPI scaffolded
- **WHEN** se ejecuta `uvicorn mobeats_kb.api.main:app --port 8000` y se hace `GET /health`
- **THEN** la respuesta tiene status HTTP 200 y body `{"status": "ok"}`
- _Verificación:_ test de integración en `apps/backend/tests/test_health.py` con `TestClient(app)` de FastAPI — corre en CI con `pytest`
