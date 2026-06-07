# ADR-026 — `LLMPort` + `ClaudeAdapter` en infraestructura

| Campo | Valor |
|-------|-------|
| ID | ADR-026 |
| Fecha | 2026-06-07 |
| Autores | Equipo Mobeats |

## Estado: Decidido

## Contexto

El proyecto ya contaba con un `LLMPort` ABC de B0 con los métodos `generate` y `stream`. Para B5 (RAG Engine), los nodos del grafo LangGraph necesitan generación de texto y **structured output** (para `query_analyzer` y `validator`). El nodo vive en `rag/`, que está bajo la frontera hexagonal — `rag/` NO puede importar el SDK `anthropic` ni ningún adapter de infraestructura. La capa de composición de adapters concretos ocurre en `api/routers/query.py` (composition root).

Además, la latencia de las llamadas al LLM es el mayor driver de costo y tiempo del hot path de `/query`. El SLA P95 es de 2000ms.

## Decisión

- **Extender `LLMPort` ABC** (`ports/llm_port.py`) con el método abstracto `generate_tool(system, messages, tools, tool_choice) -> dict`. Este método es necesario para que los nodos de `rag/` invoquen structured output de forma type-safe a través del puerto, sin conocer el adaptador concreto. Solo `ClaudeAdapter` lo implementa en B5 (única implementación de `LLMPort`).
- **`ClaudeAdapter`** en `infrastructure/adapters/llm/claude_adapter.py`, implementa los tres métodos del `LLMPort` extendido usando `AsyncAnthropic`. `generate_tool` devuelve el `input` dict del bloque `tool_use`; si la respuesta no trae `tool_use` → `LLMResponseError`.
- **Prompt caching efímero**: SOLO el parámetro `system` (instrucciones de grounding — el prefijo **estable** entre requests) se envía con `cache_control: {"type": "ephemeral"}` (`ClaudeAdapter._system_with_cache`). El contexto de chunks NO se cachea: viaja en `messages` (user content) verbatim, porque **varía por query** → cachearlo daría cache-miss garantizado y no aportaría. El único prefijo cacheable con valor es el system prompt.
- **Mapeo de errores**: `anthropic.RateLimitError` / `APITimeoutError` → `LLMUnavailableError`; `APIError` → `LLMResponseError`. Las excepciones `LLMError`, `LLMUnavailableError` y `LLMResponseError` viven en `ports/llm_port.py` — son el contrato del puerto, no del adaptador.
- **Modelo default**: `claude-sonnet-4-6` (configurable vía `Settings.llm_model`). El adapter está diseñado para swapear a Bedrock vía `AnthropicBedrock` client por config, sin cambiar el puerto.
- `anthropic` **solo** en `infrastructure/adapters/llm/` — el contrato `import-linter` lo confina y lo verifica en cada push.

## Consecuencias

- Los nodos `query_analyzer`, `generator` y `validator` en `rag/` dependen exclusivamente del `LLMPort` inyectado; el SDK `anthropic` es invisible para ellos.
- El prompt caching del system prompt (estable) reduce latencia/costo en requests sucesivos que comparten esas instrucciones de grounding, contribuyendo al SLA P95 2000ms. (El contexto de chunks, variable por query, no es cacheable — por eso no se cachea.)
- El `generate_tool` en el ABC obliga a todas las implementaciones futuras de `LLMPort` a soportar structured output (o lanzar `NotImplementedError`).
- Las excepciones de LLM en `ports/llm_port.py` permiten que los nodos manejen errores sin importar `infrastructure`.

## Alternativas descartadas

- **`langchain_anthropic`**: adaptador más pesado que añadiría dependencia de LangChain a la capa de puertos; el SDK nativo de Anthropic es más liviano y directo.
- **Bedrock-only**: limitaría el dev local (requiere AWS credentials); el adapter abstrae el cliente, así que el swap a Bedrock queda como cambio de config sin tocar el port.
- **`generate_tool` solo en `ClaudeAdapter` (sin ABC)**: los nodos en `rag/` no podrían invocarlo de forma type-safe sin importar `infrastructure` — rompe la frontera hexagonal.
