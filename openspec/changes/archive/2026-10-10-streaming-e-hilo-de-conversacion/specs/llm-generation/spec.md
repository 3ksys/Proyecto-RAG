# Delta for llm-generation

Base: `openspec/specs/llm-generation/spec.md`. Fuente: `design.md` D2. El `stream()` existente no
reporta `usage`, ignora `temperature`, tiene su propio `max_tokens` y **no tiene ningún caller**
(Engram #3134): se retira del puerto y de los cuatro adaptadores, y lo reemplaza un método con
`usage` al final. Bedrock y Claude lo implementan con streaming nativo; Ollama y Vertex cumplen el
contrato con un único fragmento (no mejoran TTFT, pero dev/local no se rompe con el stream activo).

## MODIFIED Requirements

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
- _Verificacion pytest:_ `test_lint_imports_forbids_anthropic_outside_llm_adapter`

#### Scenario: stream() ya no existe en el puerto ni en ningún adaptador

- **GIVEN** `LLMPort` y los cuatro adaptadores (Bedrock, Claude, Ollama, Vertex)
- **WHEN** se inspeccionan sus atributos
- **THEN** ninguno define `stream`, y los cuatro definen `stream_with_usage`
- _Verificacion pytest (unit):_ `test_llm_port_and_adapters_retire_stream_and_expose_stream_with_usage` — **a crear**

## ADDED Requirements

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
- _Verificacion pytest (unit):_ `test_claude_stream_with_usage_yields_deltas_then_result_with_usage` — **a crear**

#### Scenario: Bedrock entrega deltas en orden y el usage al final

- **GIVEN** el mismo stream falso sobre el cliente de Bedrock
- **WHEN** se consume `stream_with_usage`
- **THEN** misma secuencia y mismo `usage`
- _Verificacion pytest (unit):_ `test_bedrock_stream_with_usage_yields_deltas_then_result_with_usage` — **a crear**

#### Scenario: el default emite un único delta y el resultado

- **GIVEN** un adaptador que sólo implementa `generate_with_usage` y devuelve `"hola"` con su `usage`
- **WHEN** se consume `stream_with_usage`
- **THEN** los ítems son exactamente `LLMDelta("hola"), LLMResult(text="hola", usage=…)`
- _Verificacion pytest (unit):_ `test_default_stream_with_usage_emits_a_single_delta_then_the_result` — **a crear**

#### Scenario: un error a mitad se mapea y no produce resultado

- **GIVEN** un stream falso del SDK que entrega un fragmento y luego lanza un error de sobrecarga del proveedor
- **WHEN** se consume `stream_with_usage` (Claude y Bedrock, parametrizado)
- **THEN** se recibe un `LLMDelta` y luego se propaga `LLMUnavailableError`; no hay `LLMResult`
- _Verificacion pytest (unit):_ `test_stream_with_usage_maps_a_mid_stream_provider_error` — **a crear**

#### Scenario: abandonar la iteración cierra el stream del SDK

- **GIVEN** un stream falso del SDK que registra su cierre
- **WHEN** el consumidor toma un delta y cierra el iterador
- **THEN** el stream del SDK quedó cerrado
- _Verificacion pytest (unit):_ `test_abandoning_stream_with_usage_closes_the_sdk_stream` — **a crear**
