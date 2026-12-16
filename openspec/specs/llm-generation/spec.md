# Spec: llm-generation

> **Capability:** `llm-generation`
> **Origen:** `openspec/changes/bloque-5-rag-engine/specs/llm-generation/spec.md` — única fuente
> que toca esta capability; su único bloque de operación es `## ADDED Requirements`.
> **Merge:** realizado al archivar `bloque-5-rag-engine`. Copia literal de los requirements: no se
> reescribió, reordenó ni tradujo nada. El encabezado de operación delta
> `## ADDED Requirements` pasa a `## Requirements` porque este archivo ya no es un delta.
> **Secciones NO normativas de este archivo (son notas, NO requirements):** `Nota de testing (Strict TDD)` (antes de los requirements)
>
> **Modificado por `streaming-e-hilo-de-conversacion`** (carril Grande, archivado el 2026-10-10). **Modificó 1**: `claude-adapter-implementa-llm-port`. **Agregó 1**: `stream-with-usage-entrega-texto-incremental-y-usage-al-final`.
> Delta de origen: `openspec/changes/archive/2026-10-10-streaming-e-hilo-de-conversacion/specs/llm-generation/spec.md`. Evidencia, espejo del ledger de review
> (`openspec/changes/archive/2026-10-10-streaming-e-hilo-de-conversacion/reviews/ledger.md`, no es un receipt) y trabajo abierto en `sdd/streaming-e-hilo-de-conversacion/archive-report` (Engram).
> Se quitó la marca "a crear" de los verificadores fusionados: los tests existen.

| Campo | Valor |
|-------|-------|
| Capability | `llm-generation` |
| Change | `bloque-5-rag-engine` |
| Tarea roadmap | B5.1 |
| Trazabilidad proposal | §What Changes §1 "LLMPort → ClaudeAdapter + settings"; §Riesgos R1 (import-linter anthropic confinado), R3 (SLA P95 2000ms — prompt caching), R7 (pin anthropic sin version) |
| Decisiones resueltas | D-llm (ClaudeAdapter en `infrastructure/adapters/llm/`, default `claude-sonnet-4-6`, swappable a Bedrock, pin `anthropic`); AD-005 (confidence de retrieval en runtime, faithfulness offline, juzgada por LLM en `mobeats_kb.infrastructure.ops.evaluate_answers` — `ClaudeAdapter` NO computa faithfulness) |
| ADR relacionados | ADR-026 (LLMPort/Claude — se escribe en el apply) |
| Archivos afectados | `apps/backend/src/mobeats_kb/infrastructure/adapters/llm/claude_adapter.py` (nuevo); `apps/backend/src/mobeats_kb/infrastructure/adapters/llm/errors.py` (nuevo); `apps/backend/src/mobeats_kb/infrastructure/adapters/llm/__init__.py` (nuevo); `apps/backend/src/mobeats_kb/api/settings.py` (agregar `anthropic_api_key`, `llm_model`, `llm_max_tokens`); `apps/backend/tests/unit/adapters/test_claude_adapter.py` (nuevo) |
| Depende de | `LLMPort` ABC existente (`ports/llm_port.py`, stubs `generate`/`stream`); `api/settings.py` (ya existe — se extiende); `pyproject.toml` (pin `anthropic`) |
| Habilita | B5.2 (nodo `query_analyzer` usa `llm.generate_tool`); B5.5 (nodo `generator` usa `llm.generate`); B5.6 (nodo `validator` usa `llm.generate_tool`); B5.8 (composition root inyecta `ClaudeAdapter` como `LLMPort`) |
| Modo testing | **Strict TDD — pytest** — `uv run pytest apps/backend/tests/unit/adapters/test_claude_adapter.py -v --tb=short` con mock del SDK `anthropic` (AsyncMock de `AsyncAnthropic.messages.create`) — sin llamadas reales a la API de Anthropic |

---

## Nota de testing (Strict TDD)

Esta capability es un adaptador de infra puro. Los tests DEBEN:
- Usar `AsyncMock` (o `unittest.mock.patch`) para mockear `anthropic.AsyncAnthropic.messages.create`
  — NO realizar llamadas reales a la API de Claude ni requerir `ANTHROPIC_API_KEY` valida.
- Construir respuestas fake con la estructura real del SDK: objetos con `.content` como lista
  de bloques (`type="text"` con `.text: str`; `type="tool_use"` con `.input: dict`).
- Existir y fallar (RED) antes de que `ClaudeAdapter` exista; la implementacion los hace pasar (GREEN).
- NO importar `anthropic` fuera de `infrastructure/adapters/llm/` —
  `import-linter` (`forbidden_modules`) lo verifica. Este es el contrato de confinamiento central de B5.
- Cubrir los tres contratos del port: `generate` (texto), `generate_tool` (structured output),
  y el mapeo de errores del SDK a la jerarquia `LLMError`.

El test de RED canonico es `test_generate_returns_concatenated_text_blocks`: falla
porque el archivo del adaptador no existe todavia.

Runner: `uv run pytest apps/backend/tests/unit/adapters/test_claude_adapter.py -v --tb=short`

---

## Requirements

### Requirement: claude-adapter-implementa-llm-port

`ClaudeAdapter` MUST implementar el ABC `LLMPort` (metodos `generate`, `generate_with_usage`,
`generate_tool` y `stream_with_usage`). El adaptador MUST vivir exclusivamente en
`infrastructure/adapters/llm/` y
MUST NOT ser importado por ningun modulo fuera de esa capa (dominio, aplicacion,
puertos, `rag/`). El package `anthropic` MUST importarse solo dentro de
`infrastructure/adapters/llm/`; su presencia en cualquier otra capa MUST ser
detectada y rechazada por `uv run lint-imports` (gate de CI de B5).

`LLMPort` MUST NOT declarar `stream()` y ningún adaptador MUST implementarlo: lo reemplaza
`stream_with_usage` (`§stream-with-usage-entrega-texto-incremental-y-usage-al-final`).

El constructor MUST aceptar `api_key: str`, `model: str` (default `"claude-sonnet-4-6"`)
y `max_tokens: int` (default `2048`) como parametros, tomados de `settings.anthropic_api_key`,
`settings.llm_model` y `settings.llm_max_tokens` en el composition root. El adaptador
MUST instanciar `anthropic.AsyncAnthropic(api_key=api_key)` internamente — el client
NO se inyecta desde fuera (barrera de infra).
(Previously: el puerto declaraba `generate` y `stream`, y el requirement exigía "`generate` y
`stream` al menos"; `stream()` no devolvía `usage` ni tenía callers.)

#### Scenario: ClaudeAdapter satisface el contrato del puerto

- **GIVEN** una clase `ClaudeAdapter` definida en `infrastructure/adapters/llm/claude_adapter.py`
- **WHEN** se evalua `issubclass(ClaudeAdapter, LLMPort)`
- **THEN** retorna `True` sin lanzar excepcion
- _Verificacion pytest:_ `test_claude_adapter_is_subclass_of_llm_port`

#### Scenario: anthropic no se importa fuera del package de infra

- **GIVEN** el codebase con `import-linter` configurado y `anthropic` en `forbidden_modules`
- **WHEN** se ejecuta `uv run lint-imports`
- **THEN** exit code 0 (ningun modulo fuera de `infrastructure/adapters/llm/` importa `anthropic`)
- _Verificacion:_ **no es un pytest — lo verifica el gate de CI.** `uv run lint-imports` (job de `.gitlab/ci/lint.yml` y `task backend:lint`), contrato
  *Domain/application/ports/rag are pure (no external SDKs)* (`apps/backend/pyproject.toml`, `[tool.importlinter]`), que lista `anthropic` en `forbidden_modules`.
  El contrato cubre `domain`, `application`, `ports` y `rag`; `api/` no está en sus
  `source_modules`, así que lo que el THEN afirma de "ningún módulo fuera de infra" fuera de esas
  cuatro capas se cumple hoy por inspección (grep), no por el gate. Antes citaba `test_lint_imports_forbids_anthropic_outside_llm_adapter`, que nunca existió (auditoría de citas 2026-12-15).

#### Scenario: stream() ya no existe en el puerto ni en ningún adaptador

- **GIVEN** `LLMPort` y los cuatro adaptadores (Bedrock, Claude, Ollama, Vertex)
- **WHEN** se inspeccionan sus atributos
- **THEN** ninguno define `stream`, y los cuatro definen `stream_with_usage`
- _Verificacion pytest (unit):_ `test_llm_port_and_adapters_retire_stream_and_expose_stream_with_usage`

---

### Requirement: generate-retorna-texto-concatenado-de-bloques

`generate(system: str, messages: list[dict], max_tokens: int | None = None, temperature: float = 0.0) -> str`
MUST llamar `await self._client.messages.create(model=self._model, system=system,
messages=messages, max_tokens=max_tokens or self._max_tokens, temperature=temperature)`.
La respuesta del SDK contiene `.content: list` de bloques; `generate` MUST retornar
la concatenacion de `.text` de todos los bloques con `type == "text"` en el orden
en que aparecen. Si ningun bloque es de tipo `"text"`, MUST retornar `""` (string vacio)
sin lanzar excepcion. MUST NOT retornar bloques `tool_use` como texto.

El `system` MUST pasarse con `cache_control: {"type": "ephemeral"}` (prompt caching
ephemeral de Anthropic) para reducir latencia y costo en requests repetidos con el mismo
system prompt (PRD §6.3, R3).

#### Scenario: generate retorna el texto concatenado de multiples bloques text

- **GIVEN** un mock de `AsyncAnthropic.messages.create` que retorna un objeto con
  `.content = [Block(type="text", text="Hola "), Block(type="text", text="mundo")]`
- **AND** `ClaudeAdapter(api_key="sk-test", model="claude-sonnet-4-6", max_tokens=512)`
- **WHEN** `await adapter.generate(system="system prompt", messages=[{"role": "user", "content": "pregunta"}])`
- **THEN** retorna `"Hola mundo"` (concatenacion de los dos bloques)
- **AND** el mock fue llamado con `model="claude-sonnet-4-6"`, `temperature=0.0`, `max_tokens=512`
- _Verificacion pytest:_ `test_generate_returns_concatenated_text_blocks`

#### Scenario: generate con un solo bloque text retorna el texto directamente

- **GIVEN** un mock que retorna `.content = [Block(type="text", text="Respuesta completa")]`
- **WHEN** `await adapter.generate(system="sys", messages=[{"role": "user", "content": "q"}])`
- **THEN** retorna `"Respuesta completa"`
- _Verificacion pytest:_ `test_generate_single_text_block`

#### Scenario: generate ignora bloques que no son text

- **GIVEN** un mock que retorna `.content = [Block(type="tool_use", id="x", name="t", input={}), Block(type="text", text="texto util")]`
- **WHEN** `await adapter.generate(system="sys", messages=[{"role": "user", "content": "q"}])`
- **THEN** retorna `"texto util"` (solo el bloque text, ignorando el tool_use)
- _Verificacion pytest:_ `test_generate_ignores_non_text_blocks`

#### Scenario: generate sin bloques text retorna string vacio

- **GIVEN** un mock que retorna `.content = [Block(type="tool_use", id="x", name="t", input={"key": "val"})]`
- **WHEN** `await adapter.generate(system="sys", messages=[{"role": "user", "content": "q"}])`
- **THEN** retorna `""` sin lanzar excepcion
- _Verificacion pytest:_ `test_generate_returns_empty_string_when_no_text_blocks`

#### Scenario: generate respeta el max_tokens del argumento sobre el default del adapter

- **GIVEN** `ClaudeAdapter(api_key="sk-test", model="claude-sonnet-4-6", max_tokens=1024)`
- **AND** un mock de `messages.create`
- **WHEN** `await adapter.generate(system="sys", messages=[], max_tokens=256)`
- **THEN** el mock fue llamado con `max_tokens=256` (el argumento sobreescribe el default `1024`)
- _Verificacion pytest:_ `test_generate_overrides_max_tokens_from_argument`

#### Scenario: generate pasa el system con cache_control ephemeral

- **GIVEN** `ClaudeAdapter(api_key="sk-test", model="claude-sonnet-4-6")`
- **AND** un mock de `messages.create` que captura los kwargs
- **WHEN** `await adapter.generate(system="instrucciones largas de grounding", messages=[])`
- **THEN** el mock fue llamado con `system` como lista de bloques que incluye
  `{"type": "text", "text": "instrucciones largas de grounding", "cache_control": {"type": "ephemeral"}}`
- _Verificacion pytest:_ `test_generate_passes_system_with_ephemeral_cache_control`

---

### Requirement: generate-tool-retorna-dict-del-tool-use-input

`generate_tool(system: str, messages: list[dict], tools: list[dict], tool_choice: dict) -> dict`
MUST llamar `await self._client.messages.create(...)` con los parametros `tools=tools`
y `tool_choice=tool_choice` adicionales. La respuesta del SDK contendra un bloque
con `type == "tool_use"`; el metodo MUST retornar `bloque.input` (el dict del
resultado estructurado) del PRIMER bloque `tool_use` encontrado en `.content`.
Si no hay ningun bloque `tool_use` en la respuesta, MUST lanzar `LLMResponseError`
(no retornar `None` ni un dict vacio — el caller espera structured output garantizado).

Si la respuesta termino por truncamiento (`stop_reason == "max_tokens"` en `ClaudeAdapter` y
`BedrockAdapter`; `done_reason == "length"` en `OllamaLLMAdapter`), el metodo MUST lanzar
`LLMResponseError` con un mensaje que nombre el truncamiento **antes** de retornar el `input` de
cualquier bloque `tool_use`: el SDK descarta el JSON parcial y entrega `{}`, que un caller no puede
distinguir de un resultado vacio valido.

Este metodo es el contrato para `query_analyzer` (clasifica intencion + filtros) y
`validator` (retorna `{"is_valid": bool, "issues": list[str]}`). Ambos nodos dependen
de este comportamiento.

#### Scenario: generate_tool retorna el input del bloque tool_use

- **GIVEN** un mock de `messages.create` que retorna
  `.content = [Block(type="tool_use", id="call_1", name="analyze_query", input={"intent": "query", "filters": {}})]`
- **AND** `ClaudeAdapter(api_key="sk-test", model="claude-sonnet-4-6")`
- **WHEN** `await adapter.generate_tool(system="sys", messages=[...], tools=[...], tool_choice={"type": "tool", "name": "analyze_query"})`
- **THEN** retorna `{"intent": "query", "filters": {}}`
- **AND** el mock fue llamado con los parametros `tools` y `tool_choice` recibidos
- _Verificacion pytest:_ `test_generate_tool_returns_tool_use_input_dict`

#### Scenario: generate_tool toma el primer bloque tool_use si hay multiples

- **GIVEN** un mock que retorna `.content = [Block(type="tool_use", id="c1", name="t1", input={"resultado": "primero"}), Block(type="tool_use", id="c2", name="t2", input={"resultado": "segundo"})]`
- **WHEN** `await adapter.generate_tool(system="sys", messages=[], tools=[], tool_choice={})`
- **THEN** retorna `{"resultado": "primero"}` (el primer bloque tool_use)
- _Verificacion pytest:_ `test_generate_tool_returns_first_tool_use_block`

#### Scenario: generate_tool sin bloque tool_use lanza LLMResponseError

- **GIVEN** un mock que retorna `.content = [Block(type="text", text="respuesta inesperada en texto")]`
- **WHEN** `await adapter.generate_tool(system="sys", messages=[], tools=[], tool_choice={})`
- **THEN** lanza `LLMResponseError`
- **AND** NOT retorna `None` ni `{}`
- _Verificacion pytest:_ `test_generate_tool_raises_on_missing_tool_use_block`

#### Scenario: generate_tool pasa tools y tool_choice al SDK

- **GIVEN** un mock de `messages.create` con un bloque `tool_use` valido en la respuesta
- **AND** `tools = [{"name": "analyze_query", "description": "...", "input_schema": {...}}]`
- **AND** `tool_choice = {"type": "tool", "name": "analyze_query"}`
- **WHEN** `await adapter.generate_tool(system="sys", messages=[], tools=tools, tool_choice=tool_choice)`
- **THEN** el mock fue llamado con `tools=tools` y `tool_choice=tool_choice` exactamente
- _Verificacion pytest:_ `test_generate_tool_passes_tools_and_tool_choice_to_sdk`

#### Scenario: generate_tool con respuesta truncada por max_tokens lanza LLMResponseError

- **GIVEN** un mock que retorna `stop_reason = "max_tokens"` y `.content = [Block(type="tool_use", id="c1", name="t", input={})]`
- **WHEN** `await adapter.generate_tool(system="sys", messages=[], tools=[], tool_choice={})` en `ClaudeAdapter` o en `BedrockAdapter`
- **THEN** lanza `LLMResponseError` cuyo mensaje nombra el truncamiento a `max_tokens`
- **AND** NOT retorna el `input` vacio
- _Verificacion pytest (unit, mutacion: quitar el chequeo de `stop_reason` en `BedrockAdapter`):_ `test_generate_tool_raises_when_the_output_is_truncated_at_max_tokens` (en `test_bedrock_adapter.py` y en `test_claude_adapter.py`)

#### Scenario: una respuesta de tool_use completa no se confunde con truncamiento

- **GIVEN** un mock que retorna `stop_reason = "tool_use"` y un bloque `tool_use` con `input = {"clients": []}`
- **WHEN** `await adapter.generate_tool(...)`
- **THEN** retorna `{"clients": []}`
- _Verificacion pytest (unit):_ `test_generate_tool_returns_the_input_when_the_stop_reason_is_tool_use` (en `test_bedrock_adapter.py` y en `test_claude_adapter.py`)

#### Scenario: Ollama con done_reason length lanza LLMResponseError

- **GIVEN** una respuesta de `/api/chat` con `done_reason = "length"` y un contenido JSON cortado o valido
- **WHEN** `await adapter.generate_tool(...)` en `OllamaLLMAdapter`
- **THEN** lanza `LLMResponseError` cuyo mensaje nombra el truncamiento
- _Verificacion pytest (unit):_ `test_generate_tool_raises_when_the_output_is_truncated`

---

### Requirement: errores-del-sdk-mapeados-a-jerarquia-llm-error

Cuando el SDK de Anthropic lanza `anthropic.RateLimitError`, `anthropic.APITimeoutError`
o `anthropic.APIError` (o cualquier subclase de `anthropic.APIError`), el adaptador
MUST capturarlos y relanzarlos como instancias de la jerarquia `LLMError`:
- `anthropic.RateLimitError` → `LLMUnavailableError`
- `anthropic.APITimeoutError` → `LLMUnavailableError`
- Cualquier otro `anthropic.APIError` → `LLMResponseError`

El adaptador MUST NOT dejar que las excepciones del SDK propaguen al caller (los
nodos del grafo capturan `LLMError`, no `anthropic.*`). MUST NOT implementar
fail-open: si la llamada al LLM falla, la excepcion MUST propagarse (falla explicita).
Esta jerarquia aplica tanto a `generate` como a `generate_tool`.

#### Scenario: RateLimitError del SDK se mapea a LLMUnavailableError

- **GIVEN** un mock de `messages.create` configurado para lanzar `anthropic.RateLimitError`
- **WHEN** `await adapter.generate(system="sys", messages=[])`
- **THEN** lanza `LLMUnavailableError`
- **AND** NOT lanza `anthropic.RateLimitError` crudo al caller
- _Verificacion pytest:_ `test_generate_maps_rate_limit_error_to_llm_unavailable`

#### Scenario: APITimeoutError del SDK se mapea a LLMUnavailableError

- **GIVEN** un mock de `messages.create` configurado para lanzar `anthropic.APITimeoutError`
- **WHEN** `await adapter.generate(system="sys", messages=[])`
- **THEN** lanza `LLMUnavailableError`
- **AND** NOT lanza `anthropic.APITimeoutError` crudo
- _Verificacion pytest:_ `test_generate_maps_timeout_error_to_llm_unavailable`

#### Scenario: APIError generico del SDK se mapea a LLMResponseError

- **GIVEN** un mock de `messages.create` configurado para lanzar `anthropic.APIError("fallo inesperado")`
- **WHEN** `await adapter.generate(system="sys", messages=[])`
- **THEN** lanza `LLMResponseError`
- **AND** NOT lanza `anthropic.APIError` crudo
- _Verificacion pytest:_ `test_generate_maps_api_error_to_llm_response_error`

#### Scenario: errores del SDK tambien se mapean en generate_tool

- **GIVEN** un mock de `messages.create` configurado para lanzar `anthropic.RateLimitError`
- **WHEN** `await adapter.generate_tool(system="sys", messages=[], tools=[], tool_choice={})`
- **THEN** lanza `LLMUnavailableError` (mismo comportamiento que en `generate`)
- _Verificacion pytest:_ `test_generate_tool_maps_rate_limit_error_to_llm_unavailable`

---

### Requirement: jerarquia-de-errores-del-adaptador-llm

El adaptador MUST exponer una jerarquia de excepciones publica en su package
(`infrastructure/adapters/llm/errors.py` o equivalente):

```
LLMError(Exception)                    # base — importable desde ports o application
  LLMUnavailableError(LLMError)        # servicio no disponible (rate limit, timeout, red)
  LLMResponseError(LLMError)           # respuesta invalida o inesperada del LLM
```

`LLMError` MUST ser la base que los nodos del grafo y use cases capturan.
`LLMUnavailableError` y `LLMResponseError` MUST ser subclases de `LLMError`.
Las tres clases MUST ser importables desde el package `infrastructure/adapters/llm/`.
La jerarquia MUST ser independiente de `anthropic.*` — `issubclass(LLMError, Exception)`
MUST ser `True` y `issubclass(LLMError, anthropic.APIError)` MUST ser `False`.

#### Scenario: LLMUnavailableError y LLMResponseError son subclases de LLMError

- **GIVEN** las clases `LLMError`, `LLMUnavailableError`, `LLMResponseError`
- **WHEN** se evalua `issubclass(LLMUnavailableError, LLMError)` e `issubclass(LLMResponseError, LLMError)`
- **THEN** ambas retornan `True`
- _Verificacion pytest:_ `test_llm_error_hierarchy`

#### Scenario: LLMError no hereda de excepciones del SDK de Anthropic

- **GIVEN** la jerarquia de errores del adaptador
- **WHEN** se evalua `issubclass(LLMError, anthropic.APIError)` (importando anthropic solo en el test)
- **THEN** retorna `False` (la jerarquia es independiente del vendor)
- _Verificacion pytest:_ `test_llm_error_is_independent_of_anthropic_sdk`

---

### Requirement: settings-de-llm-en-api-settings

`api/settings.py` MUST extenderse con tres campos nuevos:
- `anthropic_api_key: SecretStr` — clave de API de Anthropic (Secret K8s en produccion).
  MUST NOT tener valor por defecto (forzar configuracion explicita).
- `llm_model: str` — nombre del modelo a usar; default `"claude-sonnet-4-6"`.
- `llm_max_tokens: int` — maximo de tokens en la respuesta; default `2048`.

Estos valores MUST ser leidos por el composition root (`api/routers/query.py`) al
construir `ClaudeAdapter`. `anthropic_api_key` MUST usarse como `str` al construir
el client (`settings.anthropic_api_key.get_secret_value()`).

#### Scenario: settings expone anthropic_api_key como SecretStr

- **GIVEN** `Settings(anthropic_api_key="sk-real", llm_model="claude-sonnet-4-6", llm_max_tokens=2048, ...)`
- **WHEN** se accede a `settings.anthropic_api_key`
- **THEN** el tipo es `SecretStr` y `settings.anthropic_api_key.get_secret_value() == "sk-real"`
- **AND** `str(settings.anthropic_api_key)` NO expone el valor en texto plano (p.ej. retorna `"**********"`)
- _Verificacion pytest:_ `test_settings_anthropic_api_key_is_secret_str`

#### Scenario: settings usa defaults correctos para llm_model y llm_max_tokens

- **GIVEN** `Settings(anthropic_api_key="sk-test", ...)` (sin especificar `llm_model` ni `llm_max_tokens`)
- **WHEN** se accede a `settings.llm_model` y `settings.llm_max_tokens`
- **THEN** `settings.llm_model == "claude-sonnet-4-6"` y `settings.llm_max_tokens == 2048`
- _Verificacion pytest:_ `test_settings_llm_defaults`

#### Scenario: la clave de Anthropic se exige al construir el adaptador, no al construir Settings

- **GIVEN** un entorno sin la variable `ANTHROPIC_API_KEY`
- **WHEN** se resuelve el adaptador de LLM con `provider=claude`
- **THEN** lanza `ValueError` en la construccion del adaptador
- **AND** `Settings(...)` SI se construye: `anthropic_api_key` es opcional y su default es `None`
- _Verificacion pytest:_ `test_get_llm_adapter_claude_requires_key`
  — reescrito desde `test_settings_raises_if_anthropic_api_key_missing`, que exigia el fallo una
  capa antes

> **Por que se movio la validacion (switch de proveedor).** El scenario anterior exigia que
> `Settings(...)` lanzara `ValidationError` sin la clave. Eso dejo de ser correcto cuando el LLM
> paso a ser configurable: con `LLM_PROVIDER=ollama` la app **debe** poder arrancar sin una cuenta
> de Anthropic. La clave sigue siendo obligatoria, pero para el proveedor que la usa, y el fallo
> ocurre donde se elige ese proveedor. El contrato no se aflojo: se movio de capa.

---

### Requirement: stream-with-usage-entrega-texto-incremental-y-usage-al-final

`LLMPort.stream_with_usage(system, messages, max_tokens=None, temperature=0.0)` MUST ser un
iterador asíncrono que produce cero o más `LLMDelta(text)` y, como **último** ítem y siempre,
exactamente un `LLMResult` con el texto completo y el `usage` (modelo, tokens de entrada y de salida,
y tokens de caché leídos si el proveedor los reporta), con la misma forma que `generate_with_usage`.
La concatenación de los `text` de los deltas MUST ser igual al texto del `LLMResult`. `max_tokens` y
`temperature` MUST respetarse igual que en `generate_with_usage`.

El puerto MUST proveer una implementación por defecto que llama `generate_with_usage` y produce un
único `LLMDelta` con todo el texto seguido del `LLMResult`. `BedrockAdapter` y `ClaudeAdapter` MUST
implementarlo con el streaming nativo del SDK, tomando el `usage` del mensaje final del stream.
`OllamaLLMAdapter` y `VertexGeminiAdapter` MAY usar el default.

Los errores del proveedor MUST mapearse a la misma jerarquía `LLMError` que `generate`
(`§errores-del-sdk-mapeados-a-jerarquia-llm-error`), tanto si ocurren al abrir el stream como a
mitad: un error a mitad MUST propagarse como `LLMUnavailableError`/`LLMResponseError` y MUST NOT
producirse un `LLMResult` después. Si el consumidor abandona la iteración, el adaptador MUST cerrar
el stream del SDK.

#### Scenario: Claude entrega deltas en orden y el usage al final

- **GIVEN** un stream falso del SDK con dos fragmentos de texto y un mensaje final con `usage = {input_tokens: 120, output_tokens: 8}`
- **WHEN** se consume `adapter.stream_with_usage(system="s", messages=[...])`
- **THEN** los ítems son `LLMDelta, LLMDelta, LLMResult`, la concatenación de deltas es el texto del resultado y el resultado trae 120/8
- _Verificacion pytest (unit):_ `test_claude_stream_with_usage_yields_deltas_then_result_with_usage`

#### Scenario: Bedrock entrega deltas en orden y el usage al final

- **GIVEN** el mismo stream falso sobre el cliente de Bedrock
- **WHEN** se consume `stream_with_usage`
- **THEN** misma secuencia y mismo `usage`
- _Verificacion pytest (unit):_ `test_bedrock_stream_with_usage_yields_deltas_then_result_with_usage`

#### Scenario: el default emite un único delta y el resultado

- **GIVEN** un adaptador que sólo implementa `generate_with_usage` y devuelve `"hola"` con su `usage`
- **WHEN** se consume `stream_with_usage`
- **THEN** los ítems son exactamente `LLMDelta("hola"), LLMResult(text="hola", usage=…)`
- _Verificacion pytest (unit):_ `test_default_stream_with_usage_emits_a_single_delta_then_the_result`

#### Scenario: un error a mitad se mapea y no produce resultado

- **GIVEN** un stream falso del SDK que entrega un fragmento y luego lanza un error de sobrecarga del proveedor
- **WHEN** se consume `stream_with_usage` (Claude y Bedrock, parametrizado)
- **THEN** se recibe un `LLMDelta` y luego se propaga `LLMUnavailableError`; no hay `LLMResult`
- _Verificacion pytest (unit):_ `test_stream_with_usage_maps_a_mid_stream_provider_error`

#### Scenario: abandonar la iteración cierra el stream del SDK

- **GIVEN** un stream falso del SDK que registra su cierre
- **WHEN** el consumidor toma un delta y cierra el iterador
- **THEN** el stream del SDK quedó cerrado
- _Verificacion pytest (unit):_ `test_abandoning_stream_with_usage_closes_the_sdk_stream`

---

> **Nota de reconciliacion design-vs-proposal:** no hay conflictos entre design.md y
> proposal.md en el alcance de esta capability. El design.md (AUTORITATIVO) confirma y
> detalla lo propuesto: mismo modelo default (`claude-sonnet-4-6`), mismos settings
> (`anthropic_api_key`/`llm_model`/`llm_max_tokens`), misma firma de `generate` y
> `generate_tool`, misma jerarquia de errores (`LLMUnavailableError`/`LLMResponseError`),
> mismo confinamiento `anthropic` en `infrastructure/adapters/llm/`, y prompt caching
> ephemeral del system. El design especifica adicionalmente que el system se pasa como
> lista de bloques con `cache_control` (no como string plano) — eso esta reflejado en el
> Scenario `test_generate_passes_system_with_ephemeral_cache_control`, que es mas
> especifico que lo que menciona el proposal. Gana el design.
