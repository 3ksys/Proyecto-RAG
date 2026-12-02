# Tasks: followup-cited-sources

Carril: Chico (sin migración, sin auth, sin capability nueva). Origen: OpenProject #55742.

## Unidades

- [x] 1. `rag/history.py`: `build_history` extrae `cited_sources` de la respuesta persistida sin truncar (grupos con nombre en `_CITATION_MARKER`; stripping idéntico), con strip, descarte de vacíos, deduplicación en orden y topes `CITED_SOURCES_MAX_PER_TURN = 10` / `CITED_SOURCE_MAX_CHARS = 200`.
- [x] 2. `rag/state.py`: `HistoryTurn.cited_sources: tuple[str, ...]` con su docstring; fixtures de tests que construyen turnos actualizados.
- [x] 3. `history_block` serializa `cited_sources` por turno; `history_messages` no los incluye; `history_chars` sin cambios.
- [x] 4. `_FOLLOWUP_SYSTEM_PROMPT` del `query_analyzer`: cada turno puede listar `cited_sources` y `standalone_question` MUST nombrar los documentos pertinentes; se conservan las reglas de historial como dato y de pregunta autocontenida intacta.
- [x] 5. Deltas de spec: `rag-graph` (forma de `HistoryTurn`, prompt de repregunta) y `query-answering` (`el-historial-del-hilo-respeta-d8-y-saltea-turnos-fallidos`).
- [x] 6. Mutación (frontera de datos): nombres agregados a `history_messages`, deduplicación eliminada, y `cited_sources` vaciado en `history_block`; las tres mueren.
