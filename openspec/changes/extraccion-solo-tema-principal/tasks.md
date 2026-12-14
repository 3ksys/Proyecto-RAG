# Tareas: extraccion-solo-tema-principal

Carril **Chico**: sin migración, sin capability nueva, sin auth/RLS. Strict TDD. Rutas relativas a
`apps/backend/`. Deltas: `specs/client-catalog-extraction/spec.md` y `specs/llm-generation/spec.md`.
`EXTRACTOR_VERSION` sigue en `v2`; no se toca backfill, inventario ni SQL; no se sube `max_tokens`.

## 1. Truncamiento explícito en los adaptadores

- [x] 1.1 RED: tests de Bedrock y Claude (`stop_reason="max_tokens"` con `input={}` lanza
  `LLMResponseError` que nombra el truncamiento; `tool_use` normal retorna el input) y de Ollama
  (`done_reason="length"`).
- [x] 1.2 GREEN: chequeo en `generate_tool` de `bedrock_adapter.py`, `claude_adapter.py` y
  `ollama_llm_adapter.py`, antes de retornar el `input`.

## 2. Prompt de solo temas principales

- [x] 2.1 RED: `test_the_prompt_asks_for_main_subjects_only_and_omits_mentions`; ajustar los fragmentos
  de `test_the_tool_schema_requires_a_main_subject_or_mention_role` a la nueva redacción.
- [x] 2.2 GREEN: `_SYSTEM_PROMPT` y descripción de `_RECORD_CLIENTS_TOOL` en
  `application/use_cases/extract_source_clients.py`; `role` queda requerido con su `enum`.

## 3. Gates

- [x] 3.1 Set dirigido (adaptadores, caso de uso, guards transversales que tocan los símbolos),
  mutaciones (quitar el chequeo de `stop_reason` en Bedrock; revertir la instrucción del prompt),
  `ruff check`, `ruff format --check`, `mypy`, `lint-imports`. Sin tests de integración: no hay cambio
  de SQL.
