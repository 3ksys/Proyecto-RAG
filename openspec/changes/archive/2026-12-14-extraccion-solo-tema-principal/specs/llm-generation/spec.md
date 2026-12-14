# Delta de llm-generation

| Campo | Valor |
|---|---|
| Capability | `llm-generation` |
| Spec base | `openspec/specs/llm-generation/spec.md` |
| Cambio | `extraccion-solo-tema-principal` (carril Chico) |
| Origen | Con `stop_reason = max_tokens` el SDK de Anthropic descarta el JSON parcial de un bloque `tool_use` y entrega `input = {}`. `generate_tool` lo devolvía como si fuera un resultado válido y el caller lo reportaba como un payload mal formado, ocultando el truncamiento |

Barrido: `generate_tool` lo consumen `query_analyzer`, `validator`, el juez de `evaluate_answers` y la
extracción de clientes; todos capturan `LLMError`/`LLMResponseError` y ninguno depende de recibir un
dict parcial o vacío ante un truncamiento (ver el informe del cambio). El requirement ya prohibía
retornar un dict vacío cuando no hay `tool_use`; esta modificación extiende la misma garantía al
truncamiento.

## MODIFIED Requirements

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
